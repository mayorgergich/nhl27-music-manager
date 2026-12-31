"""A stand-in game and a stand-in player for the tests, both in the test's own program: no sound system, nothing can be heard.
In a song of the stand-in player the pitch rises with time, so the place in the song can be read from what the game got."""
import socket, struct, sys, threading, time
import numpy as np

RATE, STEP = 48000, 960
LEVEL = [-9, -20, -9, -22, -9, -20, -9, -20, -9, -20, -9, -20]         # dB of the songs of the player
INTRO = {2: (5, -45), 3: (1, -80), 6: (2, -40)}          # songs with a quiet beginning: seconds, dB
failed = []


def ok(good, text):
    good or failed.append(text); print("ok    " if good else "FAILED", text, flush=True)


def music(song, at, n):
    """Pitch 400 Hz + 40 Hz per second; every song has its own hiss marker in the right channel: 2000 + 300 x song Hz."""
    t = at + np.arange(n) / RATE; sec, low = INTRO.get(song, (0, 0)); amp = 10 ** (np.where(t < sec, low, LEVEL[song]) / 20)
    return np.stack([amp * 1.414 * np.sin(2 * np.pi * (400 * t + 20 * t * t)), amp * 1.414 * np.sin(2 * np.pi * (2000 + 300 * song) * t)], 1)


class Backend:
    song, at, playing, log = 0, 0.0, True, []
    load = 0.0              # seconds of silence before a new song begins

    def find(self, choice):
        return dict(id="x", track=str(self.song), next=True, status="Playing" if self.playing else "Paused", song=f"song {self.song}", artist="Test", title=f"Test - song {self.song}")

    def press(self, state, button):
        self.log.append((time.monotonic(), button))
        if button == "Next":
            self.song, self.at = self.song + 1, -self.load
        else:
            self.playing = button == "Play"

    def missing(self):
        return []

    def Capture(self):
        return Capture()


class Capture:
    def __init__(self):
        self.next = time.monotonic()

    def read(self, size):
        n = size // 4; self.next += n / RATE; time.sleep(max(0, self.next - time.monotonic()))
        if not B.playing:
            return bytes(size)
        if B.at < 0:
            B.at += n / RATE
            return bytes(size)
        x = music(B.song, B.at, n); B.at += n / RATE
        return (np.clip(x, -1, 1) * 32767).astype("<i2").tobytes()

    def attach(self, state): pass
    def close(self): pass


class Game:
    """Asks for sound like the hook in Faceoff: one second ahead, a new request when a quarter of it is gone."""

    def __init__(self, port):
        for _ in range(50):
            try:
                self.s = socket.create_connection(("127.0.0.1", port)); break
            except OSError:
                time.sleep(.1)
        self.s.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        self.late = 0           # how far this stand-in was behind the clock, when the computer is busy
        self.lock, self.rules, self.cues, self.voices, self.n, self.t0 = threading.RLock(), {}, {}, {}, 0, time.monotonic()
        self.s.sendall(b"NHLMUSIC" + struct.pack("<I", 1)); self.get(12)
        threading.Thread(target=self.listen, daemon=True).start(); threading.Thread(target=self.run, daemon=True).start()

    def get(self, n):
        out = b""
        while len(out) < n:
            out += self.s.recv(n - len(out)) or sys.exit("the manager is gone")
        return out

    def send(self, kind, *values):
        self.s.sendall(struct.pack(f"<IB{len(values)}I", 1 + 4 * len(values), kind, *values))

    def listen(self):
        while True:
            size, kind = struct.unpack("<IB", self.get(5)); d = self.get(size - 1)
            with self.lock:
                if kind == 2:
                    self.rules = {s: (act, cue) for s, act, cue in struct.iter_unpack("<III", d)}
                elif kind == 3:
                    k = struct.unpack("<I", d[:4])[0]; self.cues.pop(k, None)
                    if len(d) > 4:
                        self.cues[k] = d[4:]
                elif kind in (4, 5) and (v := self.voices.get(struct.unpack("<I", d[:4])[0])):
                    if kind == 5:
                        v["played"] += len(v["sound"]) // 4; v["sound"], v["asked"] = b"", 0
                    v["sound"] += d[4:]; v["asked"] = max(0, v["asked"] - (len(d) - 4) // 4)

    def start(self, song, total=9999):
        with self.lock:
            act, cue = self.rules.get(song, (0, 0)); data = self.cues.pop(cue, b"") if act == 1 else b""; self.n += 1
            v = self.voices[self.n] = dict(id=self.n, own=act == 1, silent=act == 2, sound=data, asked=0, played=0, missing=0, heard=[], paused=False, total=total, t=time.monotonic())
            self.send(1, self.n, song, 0, act, cue, 1, total, len(data) // 4)
        return v

    def pause(self, v):
        """The puck is in play. Returns how many seconds were heard so far."""
        with self.lock:
            v["paused"] = True
            return len(v["heard"]) / 50

    def end(self, v, whole=False):
        with self.lock:
            v["paused"] = True; self.voices.pop(v["id"]); self.send(3, v["id"], v["total"] if whole else 0, v["played"], v["missing"], int(1000 * (time.monotonic() - v["t"])))
        return v

    def run(self):
        next_ = time.monotonic()
        while True:
            next_ += STEP / RATE; time.sleep(max(0, next_ - time.monotonic())); self.late = max(self.late, time.monotonic() - next_)
            with self.lock:
                for v in self.voices.values():
                    if v["paused"] or not v["own"]:
                        continue
                    d, v["sound"] = v["sound"][:STEP * 4], v["sound"][STEP * 4:]; v["played"] += len(d) // 4; v["missing"] += STEP - len(d) // 4
                    v["heard"].append((time.monotonic(), d + bytes(STEP * 4 - len(d)))); ahead = len(v["sound"]) // 4 + v["asked"]
                    if ahead < 36000:
                        v["asked"] += 48000 - ahead; self.send(2, v["id"], 48000 - ahead)


def look(v, frm=0.0, sec=None):
    """What was heard: [(time, song, place in the song, dB)] for windows of 80 ms; silence has song None."""
    h = v["heard"]; out = []
    for i in range(round(frm * 50), len(h) - 3 if sec is None else min(len(h) - 3, round((frm + sec) * 50)), 4):
        x = np.frombuffer(b"".join(d for _, d in h[i:i + 4]), "<i2").reshape(-1, 2) / 32768; db = 10 * np.log10(np.mean(x ** 2) + 1e-9)
        if db < -50:
            out.append((h[i][0], None, 0, db)); continue
        f = [np.argmax(np.abs(np.fft.rfft(x[:, c] * np.hanning(len(x)), 1 << 16))) * RATE / (1 << 16) for c in (0, 1)]
        out.append((h[i][0], round((f[1] - 2000) / 300), (f[0] - 400) / 40 - .04, db))
    return out


B = Backend()
