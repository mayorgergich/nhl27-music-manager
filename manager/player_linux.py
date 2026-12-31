"""Players on Linux: buttons and titles through MPRIS (busctl), the sound through a virtual output (PipeWire).

The virtual output belongs to the recording process. When that process ends, also after a crash, the output is gone and the sound
system puts the player back on the speakers by itself."""
import json, os, re, shutil, subprocess, threading, time

SINK, PREFIX = "nhl27_music_manager", "org.mpris.MediaPlayer2."
QUIET = dict(stdin=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def missing():
    """The programs this needs and does not find."""
    return [p for p in ("pw-record", "pactl", "busctl") if not shutil.which(p)]


def _run(*command):
    try:
        r = subprocess.run(command, stdout=subprocess.PIPE, timeout=3, **QUIET)
        return r.stdout.decode("utf-8", "replace") if r.returncode == 0 else ""
    except (OSError, subprocess.TimeoutExpired):
        return ""


def _bus(*args):
    try:
        return json.loads(_run("busctl", "--user", "--json=short", *args) or "null")
    except ValueError:
        return None


def _values(name, interface):
    r = _bus("call", name, "/org/mpris/MediaPlayer2", "org.freedesktop.DBus.Properties", "GetAll", "s", interface)
    return {k: v.get("data") for k, v in r["data"][0].items()} if r else {}


def look(name):
    p = _values(name, PREFIX + "Player")
    if not p:
        return None
    meta = {k: v.get("data") for k, v in (p.get("Metadata") or {}).items()}
    artist = ", ".join(meta.get("xesam:artist") or [])
    return dict(id=name[len(PREFIX):], track=str(meta.get("mpris:trackid") or "") + "|" + str(meta.get("xesam:title")), next=bool(p.get("CanGoNext")), status=p.get("PlaybackStatus", "Stopped"), song=str(meta.get("xesam:title") or ""), artist=artist, title=" - ".join(x for x in (artist, meta.get("xesam:title")) if x))


_known = {}         # bus name -> what stays the same while the player runs


def players():
    names = [n["name"] for n in _bus("list") or [] if n["name"].startswith(PREFIX)]
    for n in [n for n in _known if n not in names]:
        del _known[n]
    out = []
    for n in names:
        if n not in _known:
            v = _values(n, "org.mpris.MediaPlayer2")
            pid = _bus("call", "org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "GetConnectionUnixProcessID", "s", n)
            _known[n] = dict(name=v.get("Identity") or n[len(PREFIX):], entry=v.get("DesktopEntry") or "", pid=pid["data"][0] if pid else 0)
        s = look(n)
        if s:
            out.append({**s, **_known[n]})
    return out


def find(choice):
    """The chosen player; 'auto' takes the one that plays, or else the one that was used last."""
    all_ = players()
    if choice != "auto":            # browsers add a changing number to their id
        return next((p for p in all_ if p["id"].split(".instance")[0] == choice.split(".instance")[0]), None)
    best = [p for p in all_ if p["status"] == "Playing"] or [p for p in all_ if p["id"] == find.last] or [p for p in all_ if p["status"] == "Paused"]
    if best:
        kept = next((p for p in all_ if p["id"] == find.last), None)
        if kept and kept["status"] != "Stopped":    # do not jump to another player in the middle of a game
            return kept
        find.last = best[0]["id"]
        return best[0]
    return None


find.last = None


def press(player, button):
    _run("busctl", "--user", "call", PREFIX + player["id"], "/org/mpris/MediaPlayer2", PREFIX + "Player", button)


def _parents(pid):
    out = []
    while pid > 1 and len(out) < 20:
        out.append(pid)
        try:
            pid = int(open(f"/proc/{pid}/stat").read().rsplit(")", 1)[1].split()[1])
        except (OSError, ValueError, IndexError):
            break
    return out


def _plain(text):
    return re.sub(r"[^a-z0-9]", "", str(text or "").lower())


def belongs(stream, player):
    """Is this sound stream the player's? By process first, by name for sandboxed apps."""
    p, pid = stream.get("properties", {}), player.get("pid") or -1
    try:
        own = int(p.get("application.process.id") or 0)
    except ValueError:
        own = 0
    if own and os.path.exists(f"/proc/{own}") and pid in _parents(own):
        return True
    names = {_plain(p.get(k)) for k in ("application.name", "application.process.binary", "application.id", "node.name", "pipewire.access.portal.app_id")}
    mine = {_plain(player.get("name")), _plain(player.get("entry")), _plain(player.get("entry", "").rsplit(".", 1)[-1]), _plain(player["id"].split(".")[0])}
    return any(a == b or (len(b) >= 4 and b in a) for a in names if a for b in mine if b)


class Capture:
    def __init__(self):
        props = f'{{ media.class=Audio/Sink node.name={SINK} node.description="NHL 27 Music Manager" node.virtual=true priority.session=0 state.restore-props=false }}'
        self.process = subprocess.Popen(["pw-record", "--raw", "--latency", "20ms", "--rate", "48000", "--channels", "2", "--format", "s16", "-P", props, "-"],
                                        stdout=subprocess.PIPE, **QUIET)
        self.home = ""              # where the player's sound was before
        # Many players close their sound stream in a pause and open a new one, which would be heard on the speakers until it is moved.
        # So the sound system tells about new streams at once.
        self.player, self.lock = None, threading.Lock()
        self.news = subprocess.Popen(["pactl", "subscribe"], stdout=subprocess.PIPE, env={**os.environ, "LC_ALL": "C"}, **QUIET)
        threading.Thread(target=self._listen, daemon=True).start()

    def read(self, size):
        return self.process.stdout.read(size)

    def _listen(self):
        for line in self.news.stdout:
            if b"'new' on sink-input" in line and self.player:
                self.attach(self.player)

    def _streams(self):
        try:
            sinks = {s["index"]: s["name"] for s in json.loads(_run("pactl", "-f", "json", "list", "sinks") or "[]")}
            return sinks, json.loads(_run("pactl", "-f", "json", "list", "sink-inputs") or "[]")
        except ValueError:
            return {}, []

    def attach(self, player):
        """Take the player's sound (all of its streams, new ones too) off the speakers."""
        with self.lock:
            if self.player is False:            # closed
                return
            self.player = player
            sinks, streams = self._streams()
            for s in streams:
                mine, here = bool(player) and belongs(s, player), sinks.get(s["sink"]) == SINK
                if mine and not here:
                    self.home = sinks.get(s["sink"]) or self.home
                    _run("pactl", "move-sink-input", str(s["index"]), SINK)
                elif here and not mine:
                    self._back(s)

    def _back(self, stream):
        home = self.home or _run("pactl", "get-default-sink").strip()
        if home and home != SINK:
            _run("pactl", "move-sink-input", str(stream["index"]), home)

    def close(self):
        with self.lock:
            self.player = False
        self.news.kill(); self.news.wait()
        for _ in range(5):
            sinks, streams = self._streams()
            left = [s for s in streams if sinks.get(s["sink"]) == SINK]
            for s in left:
                self._back(s)
            if sinks and not left:
                break
            time.sleep(.1)
        self.process.kill()             # not terminate: it can be stuck in writing sound that nobody reads any more
        self.process.stdout.close()
        self.process.wait()
