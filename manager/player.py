"""The music player that is running (streaming or not) as a source: takes its sound instead of the speakers and hands it on.

The player is paused and started again so that a small stock is always ready: the game's music can begin without a gap, and
nothing of a song is lost when the game cuts it. The sound is only passed on, never stored."""
import array, math, operator, sys, threading, time
from sources import FRAME, PEAK, RATE

BLOCK = RATE // 50                  # 20 ms
IDLE_STOCK = int(1.5 * RATE)        # enough in stock while the game plays no music: pause the player
BUSY_STOCK = 6 * RATE               # the game takes less than the player gives (it stands still): pause as well
RESUME = 2 * RATE
READY = RATE
GAP = RATE // 2                     # longer silence between two songs is left out
COMING = 3.0                        # seconds a song of the game waits in silence for the player's next one
TAIL = .2                           # seconds the old song may be heard after the player named the new one (measured: 0.06)
SETTLE = .3                         # seconds after the change of the song until the seam is looked for
SKIP_WAIT = 6.0                     # seconds until a player that does not change its song is taken as it is
LISTEN = 5 * RATE // 2               # the loudness of a new song is taken from so much of it
SEARCH = 25 * RATE                  # so far into a new song its music may begin; what is before that is left out
QUIET = 9                           # dB below the usual loudness: still the quiet beginning
RMS = -11.8                         # dB, the same loudness that files are set to


def power(data):
    """Loudness of a piece of sound as mean square, from every ninth value."""
    part = array.array("h", data)[::9]
    return sum(map(operator.mul, part, part)) / (len(part) or 1) / 2 ** 30


def db(mean):
    return 10 * math.log10(max(mean, 1e-10))


def backend():
    if sys.platform.startswith("linux"):
        import player_linux
        return player_linux
    if sys.platform == "win32":
        import player_windows
        return player_windows
    return None


class Leveller:
    """Brings the player to the game's loudness: slow gain from the last 20 seconds, and a limiter that looks one block ahead."""

    def __init__(self):
        self.gain, self.energy, self.weight, self.heard = 4.0, 0.0, 0.0, 0.0
        self.held, self.held_limit, self.now = None, 1.0, 1.0

    def cut(self):
        """Another song comes: drop the block that is still held back."""
        self.held, self.held_limit = None, 1.0

    def settle(self, blocks):
        """The first seconds of a new song: go to its loudness at once, instead of slowly leaving that of the last song."""
        loud = [e for e in map(power, blocks) if e > 1e-5]
        loud = [e for e in loud if e > sum(loud) / len(loud) / 10]          # without the quiet parts
        if loud:
            mean, sec = sum(loud) / len(loud), len(loud) * BLOCK / RATE
            self.energy, self.weight, self.heard = mean * sec, sec, max(self.heard, 2.0)
            self.gain = max(-12.0, min(9.0, RMS - 10 * math.log10(mean)))      # not all of it: a quiet beginning
            self.now = 10 ** (self.gain / 20)

    def __call__(self, data):
        a = array.array("h", data)
        part = a[::9]
        e = sum(map(operator.mul, part, part)) / (len(part) or 1) / 2 ** 30
        sec = len(a) / 2 / RATE
        if e > 1e-5:
            keep = math.exp(-sec / 20)
            self.energy, self.weight, self.heard = self.energy * keep + e * sec, self.weight * keep + sec, self.heard + sec
            want = max(-12.0, min(12.0, RMS - 10 * math.log10(self.energy / self.weight)))
            up, down = (12.0, 12.0) if self.heard < 2 else (1.0, 3.0)       # dB per second
            self.gain += max(-down * sec, min(up * sec, want - self.gain))
        limit = PEAK * 32767 / max(1, max(a), -min(a))
        out, a, self.held = self.held, None, a
        last, self.held_limit = self.held_limit, limit
        if out is None:
            return b""
        end = min(10 ** (self.gain / 20), last, limit)
        end = min(end, self.now * 1.02) if end > self.now else end
        begin, self.now = min(self.now, last), end
        if abs(end - begin) < 1e-4:
            return array.array("h", [int(v * end) for v in out]).tobytes()
        n, parts = len(out), array.array("h")
        for i in range(16):
            g = begin + (end - begin) * (i + 1) / 16
            parts.extend([int(v * g) for v in out[n * i // 32 * 2:n * (i + 1) // 32 * 2]])
        return parts.tobytes()


class PlayerSource:
    live = True

    def __init__(self, choice, on_change):
        self.choice, self.on_change = choice, on_change     # "auto" or the id of a player
        self.lock = threading.RLock()
        self.level = Leveller()
        self.stock, self.quiet, self.after_pause = bytearray(), bytearray(), False
        self.busy = False           # the game plays from this source now
        self.wants = True           # the player should run now
        self.skip = None            # a new song was asked for: (track before, time, time of the change)
        self.trial = None           # the beginning of a new song, until its music and its loudness are known
        self.power, self.usual = [], None       # loudness of the blocks in trial; that of the songs before, in dB
        self.held = False           # the person paused the player: the game's own music plays
        self.state = {}             # what the player says: id, name, title, status
        self.capture = None
        self.last_block, self.after = 0.0, []   # after: sound since the next song was asked for (time, sound, gap)
        self.stop_event, self.wake = threading.Event(), threading.Event()
        self.threads = []

    # --- for the manager

    def open(self):
        self.capture = backend().Capture()
        self.threads = [threading.Thread(target=f, daemon=True) for f in (self._read, self._control)]
        for t in self.threads:
            t.start()

    def close(self):
        self.stop_event.set(); self.wake.set()
        for t in self.threads:
            t.join(5)

    @property
    def name(self):
        return self.state.get("title") or self.state.get("name") or "player"

    @property
    def text(self):
        """Title and artist for the game's pop-up."""
        return self.state.get("song") or "", self.state.get("artist") or ""

    def coming(self):
        """The next song was asked for and should be here in a moment."""
        skip = self.skip
        if self.trial is not None:
            return True
        return skip is not None and (skip[1] is None or time.monotonic() - skip[1] < COMING)

    def ready(self):
        """Enough for a start."""
        trial = self.trial
        return self.skip is None and (len(trial) * BLOCK >= READY if trial is not None else len(self.stock) >= READY * FRAME)

    def settled(self):
        """Enough for a start, and nothing is gained by waiting."""
        return self.trial is None and self.ready()

    def alive(self):
        return bool(self.state) and not self.held

    def read(self, frames):
        with self.lock:
            if self.trial is not None:
                if not self.ready():
                    return b""
                self._settle()
            data = bytes(self.stock[:frames * FRAME])
            del self.stock[:frames * FRAME]
        self.wake.set()
        return data

    def give_back(self, data):
        with self.lock:
            self.stock[:0] = data

    def set_busy(self, busy):
        self.busy = busy
        self.wake.set()

    def next_track(self):
        """The next song from its beginning. A player that cannot do that goes on with its song."""
        if self.state.get("next") and not self.held and self.skip is None:
            with self.lock:
                self.skip = (self.state.get("track"), None, None)
                if self.usual is None and self.level.weight:
                    self.usual = db(self.level.energy / self.level.weight)
                self.stock.clear(); self.quiet.clear(); self.trial = None
            self.wake.set()

    def _skipping(self, data, silent):
        """The sound while a new song was asked for. Returns what belongs to the new song, None as long as that is not clear.
        The player may name the new song a little before the old one has run out, or after. So the seam is looked for a moment
        later: behind the last gap near the change of the name, or else shortly after that change."""
        _, asked, changed = self.skip
        now = time.monotonic()
        if asked is None:
            self.after.clear()
            return None
        self.after.append((now, data, silent or now - self.last_block > .15))
        if not (changed and now - changed >= SETTLE) and now - asked <= SKIP_WAIT:
            return None
        seam = changed or now
        start = next((n for n, x in enumerate(self.after) if x[0] >= seam + TAIL), len(self.after))
        for n, (t, _, gap) in enumerate(self.after):
            if gap and t >= seam - .5:
                start = n + 1                       # the first sound after a gap can still have a rest of the old song in it
        out = [x[1] for x in self.after[start:]]
        self.after.clear()
        self.skip, self.after_pause = None, True
        self.level.cut()
        return out

    # --- the player's sound

    def _read(self):
        while not self.stop_event.is_set():
            data = self.capture.read(BLOCK * FRAME)
            if not data:
                if self.stop_event.wait(.2):
                    return
                continue
            with self.lock:
                if self.skip is None:
                    blocks = [data]
                else:
                    blocks = self._skipping(data, not any(data))
                    self.trial = None if blocks is None else []
                    self.power = []
                self.last_block = time.monotonic()
                if self.trial is None:
                    took = any([self._take(b) for b in blocks or ()])
                else:
                    for b in blocks:
                        if self.trial or any(b):
                            self.trial.append(b); self.power.append(power(b))
                    start = self._music()
                    if start is not None or len(self.trial) * BLOCK >= SEARCH:
                        self._settle(start)
                    took = self.ready()
            if took:
                self.on_change()

    def _music(self):
        """Where the music of the new song begins, in blocks: loud at once, mostly loud for half a second, and loud over the next seconds."""
        n, short = LISTEN // BLOCK, RATE // 2 // BLOCK
        start = len(self.trial) - n
        if start < 0:
            return None
        least = 10 ** ((self.usual - QUIET) / 10) if self.usual is not None else 1e-5
        now = self.power[start:]
        return start if now[0] >= least and sum(e >= least / 4 for e in now[:short]) > short / 2 and sum(now) / n >= least else None

    def _settle(self, start=None):
        """The new song goes to the stock, from its music on. Not found, or no time to look for it: from the loudest place so far."""
        blocks, self.trial = self.trial, None
        if start is None:
            n = READY // BLOCK
            last = max(0, len(blocks) - n)
            sums = [sum(self.power[i:i + n]) for i in range(last + 1)]
            loud = max(self.power) / 10
            start = next((i for i, x in enumerate(sums) if x >= max(sums) / 2 and self.power[i] >= loud), 0)       # the first place that is nearly as loud
        blocks = blocks[start:]
        loud = db(sum(self.power[start:]) / max(1, len(blocks)))
        self.usual = loud if self.usual is None else self.usual + .3 * (max(self.usual - QUIET, loud) - self.usual)
        self.level.settle(blocks)
        for b in blocks:
            self._take(b)

    def _take(self, data):
        """Into the stock, without the silence before a song or in a pause."""
        if not any(data):
            if len(self.quiet) < GAP * FRAME:
                self.quiet += data
            else:
                self.after_pause = True
            return False
        if self.quiet and not self.after_pause:
            self.stock += self.level(bytes(self.quiet))
        self.quiet.clear(); self.after_pause = False
        self.stock += self.level(data)
        return True

    # --- the player's buttons

    def _control(self):
        b = backend()
        running, first, pressed, looked = None, True, 0.0, 0.0
        while not self.stop_event.is_set():
            now = time.monotonic()
            if self.skip and self.skip[1] is None:
                b.press(self.state, "Next")
                if self.state.get("status") != "Playing" or not self.wants:
                    b.press(self.state, "Play")
                self.wants = running = True
                pressed = now = time.monotonic()
                self.skip = (self.skip[0], now, None)
            if now - looked >= (.15 if self.skip else 1):
                looked = now
                state = b.find(self.choice) or {}
                if state.get("id") != self.state.get("id"):
                    first, self.held = True, False
                elif state and now - pressed > 2:
                    playing = state["status"] == "Playing"
                    if self.wants and running and not playing and not self.held:
                        self.held = True            # not our doing
                    elif playing and self.held:
                        self.held = False
                    running = playing
                if self.skip and self.skip[1] and not self.skip[2] and state.get("track") != self.skip[0]:
                    self.skip = (self.skip[0], self.skip[1], time.monotonic())
                changed = state != self.state
                self.state = state
                self.capture.attach(state)
                if changed:
                    self.on_change()
            n = len(self.stock) // FRAME
            if self.skip:
                pass                                # let it run until the new song is there
            elif self.wants and n > (BUSY_STOCK if self.busy else IDLE_STOCK):
                self.wants = False
            elif not self.wants and n < (RESUME if self.busy else IDLE_STOCK // 2):
                self.wants = True
            if self.state and not self.held and (first or running != self.wants):
                if first or self.wants != (self.state["status"] == "Playing") or running != self.wants:
                    if not self.wants:
                        with self.lock:
                            self.after_pause = True
                    b.press(self.state, "Play" if self.wants else "Pause")
                    pressed = time.monotonic()
                running, first = self.wants, False
            self.wake.wait(.1 if self.skip else .25); self.wake.clear()
        if self.state:                              # quiet first, then back to the speakers
            b.press(self.state, "Pause")
            time.sleep(.3)
        self.capture.close()
