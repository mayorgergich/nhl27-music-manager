#!/usr/bin/env python3
"""The music player for Windows, as far as it can be tested without Windows: names and processes, volumes that are always put back, the sound at its old
loudness however Windows behaves, the helper program with a made-up Windows, and the calls of Windows objects with made-up objects.
It does not show whether a real Windows behaves like the made-up one.
usage: python3 windows_player_test.py --work EMPTY_FOLDER"""
import argparse, array, ctypes, json, math, os, signal, struct, sys, threading, time
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, "..", "manager"))
import player_windows as pw
from player_windows import LOW, RATE

APP = "SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify"


# ------------------------------------------------------------------------------------------------ a made-up Windows, for the helper program
def fake(work, mode):
    state = os.path.join(work, "mixer.json")           # Windows remembers the volume of a program
    mixer = lambda: json.load(open(state))

    class Stream:
        name, pid = "{speakers}|Spotify.exe", 12
        @property
        def playing(self): return mixer()["playing"]
        def get(self): return mixer()["volume"]
        def set(self, v): put(volume=v)

    def put(**more):
        d = {**mixer(), **more}
        with open(state + ".new", "w") as f:
            json.dump(d, f)
        os.replace(state + ".new", state)

    class Sound:
        def __init__(self): self.on, self.t, self.n = None, 0, 0
        def processes(self): return {1: (0, "explorer.exe"), 10: (1, "Spotify.exe"), 12: (10, "Spotify.exe"), 20: (1, "game.exe")}
        def store_app(self, pid): return APP if pid in (10, 12) else ""
        def streams(self): return [Stream()] if mixer()["open"] else []
        def open(self, pid):
            if mode == "old":
                raise OSError("0x80070057")
            self.on, self.t, self.n = pid, time.monotonic(), 0
        def shut(self): self.on = None
        def wait(self, ms): time.sleep(ms / 1000)
        def read(self):
            n = int((time.monotonic() - self.t) * RATE) - self.n
            m = mixer(); self.n += n
            if self.on != 10 or not m["playing"] or n <= 0:
                return b""
            v = {"before": 1, "after": m["volume"], "nothing": 0 if m["volume"] <= pw.OVER else 1}[mode]
            return array.array("f", [x for i in range(self.n - n, self.n) for x in [.5 * v * math.sin(2 * math.pi * 1000 * i / RATE)] * 2]).tobytes()

    class Media:
        def __init__(self):
            if mode == "old":
                raise OSError("0x80040154")
        def players(self):
            m = mixer()
            return [dict(id=APP, name="Spotify", track="A|" + str(m["song"]), next=True, status="Playing" if m["playing"] else "Paused", song=str(m["song"]), artist="A", title=f"A - {m['song']}")]
        def press(self, app, button):
            assert app == APP
            put(**{"Play": dict(playing=True), "Pause": dict(playing=False), "Next": dict(song=mixer()["song"] + 1)}[button])

    pw.Helper(Media, Sound, os.path.join(work, "conf", "player-volume.json")).run(sys.stdin.buffer)


if sys.argv[1] == "--fake":
    fake(sys.argv[2], sys.argv[3]); sys.exit()

p = argparse.ArgumentParser(); p.add_argument("--work", required=True); W = os.path.abspath(p.parse_args().work); os.makedirs(W, exist_ok=True)
failed = 0


def ok(good, text):
    global failed
    failed += not good; print("ok    " if good else "FAILED", text, flush=True)


print("--- names and processes")
names = {"Spotify.exe": "Spotify", APP: "Spotify", "308046B0AF4A39CB": "Firefox", "chrome": "Chrome", "MSEdge": "Edge", "Microsoft.ZuneMusic_8wekyb3d8bbwe!Microsoft.ZuneMusic": "Media Player", r"C:\Tools\foobar2000.exe": "Foobar2000", "com.squirrel.TIDAL.TIDAL": "TIDAL"}
got = {a: pw.app_name(a) for a in names}; ok(got == names, f"names for people: {sorted(set(got.values()))}")
P = {1: (0, "explorer.exe"), 10: (1, "chrome.exe"), 11: (10, "chrome.exe"), 12: (10, "chrome.exe"), 20: (1, "firefox.exe"), 21: (20, "firefox.exe"), 30: (1, "Spotify.exe"), 31: (30, "Spotify.exe"), 40: (1, "kyty_emulator.exe"), 50: (1, "odd.exe"), 60: (1, "Microsoft.Media.Player.exe")}
f = lambda app, sounding={}, own={}: pw.find_process(app, P, sounding, lambda pid: own.get(pid, ""))
ok((f("Chrome", {12: True}), f("308046B0AF4A39CB", {21: True}), f(APP, {31: False}), f("Spotify.exe")) == (10, 20, 30, 30), "the first process of a browser and of a player, also without a sound stream")
Z = "Microsoft.ZuneMusic_8wekyb3d8bbwe!Microsoft.ZuneMusic"; ok(f(Z, {60: True}, {60: Z}) == 60, "a program from the store, by its own name")
ok((f("X.Y_1!App", {50: True, 40: True}), f("X.Y_1!App", {50: True, 31: True}), f("X.Y_1!App", {40: True})) == (50, None, None), "a name that says nothing: the only one that plays, never the game, and no guess between two")
ok(pw.tree(10, P) == {10, 11, 12} and pw.root_of(1, {1: (2, "a"), 2: (1, "a")}) in (1, 2), "all processes of a program; a circle does not hang")


print("--- volumes")
class S:
    def __init__(self, name, v): self.name, self.v = name, v
    def get(self): return self.v
    def set(self, v): self.v = v
path = f"{W}/vol/player-volume.json"; v, s = pw.Volumes(path), S("a", .7); v.lower(s); again = pw.Volumes(path)
ok(s.v == LOW and again.old == {"a": .7}, "turned down, and the old volume is in the file"); v.lower(s); ok(v.old == {"a": .7}, "turned down twice: the old volume stays the right one")
again.back(s); ok(s.v == .7 and not os.path.exists(path) and not pw.Volumes(path).old, "put back by the next start, the file is gone")
v = pw.Volumes(path); v.lower(s); s.v = .4; v.back(s); ok(s.v == .4, "the person set another volume meanwhile: it stays")
open(path, "w").write("{broken"); ok(pw.Volumes(path).old == {}, "a damaged file does no harm")
v = pw.Volumes("/proc/no/file.json"); s = S("a", .7); v.lower(s); ok(s.v == .7, "nothing is turned down when the old volume cannot be kept")


print("--- loudness")
tone = lambda sec, amp, at=0: array.array("f", [x for i in range(at, at + int(sec * RATE)) for x in [amp * math.sin(2 * math.pi * 440 * i / RATE)] * 2]).tobytes()
peak = lambda b: max(map(abs, array.array("h", b)), default=0) / 32767
def feed(r, sec, amp, low): return b"".join(r(tone(.01, amp, i * 480), low) for i in range(round(sec * 100)))
for way, k in (("before", 1), ("after", LOW)):
    r = pw.Raise(); a = feed(r, .5, .5, False); b = feed(r, 2, .5 * k, True); ok(r.tap == way and abs(peak(a) - .5) < .01 and abs(peak(b) - .5) < .01 and len(b) == 2 * RATE * 4, f"Windows takes the sound {way} the volume: found out, as loud as before ({peak(b):.3f}), nothing lost")
r = pw.Raise(); feed(r, .5, .5, False); b = feed(r, 2, 0, True); ok(r.tap == "nothing" and not r.ready(), "nothing is left of the sound: the player is not turned down")
r = pw.Raise(); feed(r, 2, 0, False); ok(not r.ready(), "a player that was not heard yet is not turned down")
r = pw.Raise(); r.tap = "after"; b = r(tone(.2, .8), True); ok(peak(b) < .82, "a new stream that is still loud does not become a bang")
r = pw.Raise(); r.tap = "before"; feed(r, 2.5, .5 * LOW, True); c = feed(r, .5, .5 * LOW, True); ok(r.tap == "after" and abs(peak(c) - .5) < .01, "a wrong guess is noticed after two seconds")
r = pw.Raise(); r.tap = "after"; feed(r, 2.5, .5, True); ok(r.tap == "before", "also the other way round")
t = [0.0]; st = pw.Steady(lambda: t[0]); total = 0
for i in range(1000):
    t[0] += .01; total += len(st(bytes(480 * 4) if i % 300 < 200 else b"")) // 4
ok(abs(total / RATE - 10) < .2, f"10 s with pauses are {total / RATE:.2f} s of sound")


print("--- the helper program with a made-up Windows")
def spin(there, sec=6):
    end = time.monotonic() + sec
    while time.monotonic() < end:
        if there():
            return True
        time.sleep(.03)
    return False


def world(mode, **more):
    d = f"{W}/{mode}"; os.makedirs(d, exist_ok=True); m = f"{d}/mixer.json"
    json.dump({**dict(volume=.7, playing=True, open=True, song=1), **more}, open(m, "w"))
    link = pw.link = pw.Link(); link.COMMAND = [sys.executable, "-B", os.path.abspath(__file__), "--fake", d, mode]
    def mixer():
        return json.load(open(m))
    return d, mixer, link


def heard(c, sec):
    out = b""
    end = time.monotonic() + sec
    while time.monotonic() < end:
        out += c.read(960 * 4)
    return out


def level(b): a = array.array("h", b)[::2]; return math.sqrt(sum(x * x for x in a) / max(1, len(a))) / 32767 * math.sqrt(2)


def holes(b):
    a = array.array("h", b)[::2]; n = 48
    return sum(1 for i in range(0, len(a) - n, n) if not any(a[i:i + n]))


for mode in ("before", "after"):
    d, mixer, link = world(mode); pw.find.last = None
    ok(pw.missing() == [] and pw.find("auto")["title"] == "A - 1" and pw.find("nobody") is None, f"{mode}: the player is found")
    c = pw.Capture(); c.attach(pw.find("auto")); there = spin(lambda: mixer()["volume"] == LOW); kept = json.load(open(f"{d}/conf/player-volume.json"))
    heard(c, 1.2); b = heard(c, 1.5); want = .5
    ok(there and list(kept.values()) == [.7] and abs(level(b) - want) < .03 and holes(b) == 0 and abs(len(b) / 4 / RATE - 1.5) < .25, f"{mode}: turned down for the speakers, in the game at full loudness ({level(b):.2f}), no hole, {len(b) / 4 / RATE:.2f} s in 1.5 s")
    pw.press(pw.find("auto"), "Pause"); time.sleep(.4); heard(c, .3); q = heard(c, .5); ok(not any(q) and len(q) > RATE, f"{mode}: a pause is silence that goes on")
    pw.press(pw.find("auto"), "Next"); pw.press(pw.find("auto"), "Play"); ok(pw.find("auto")["song"] == "2" and pw.find("auto")["status"] == "Playing", f"{mode}: next and play")
    if mode == "after":
        old = link.process; os.kill(old.pid, signal.SIGKILL); old.wait(); pw.find("auto"); came = spin(lambda: link.process is not old and mixer()["volume"] == LOW); heard(c, 2); b = heard(c, 1)
        ok(came and list(json.load(open(f"{d}/conf/player-volume.json")).values()) == [.7] and abs(level(b) - .5) < .03, f"the helper is killed: it starts again and goes on, and still knows the old volume ({level(b):.2f})")
        new = pw.Capture(); c.close(); new.attach(pw.find("auto")); ok(level(heard(new, 2)[RATE * 4:]) > .4 and c.read(960 * 4) == b"", "another player chosen: closing the old one does not stop the new one"); c = new
    t = time.monotonic(); c.close(); ok(mixer()["volume"] == .7 and not os.path.exists(f"{d}/conf/player-volume.json") and time.monotonic() - t < 2, f"{mode}: closed, the volume is back ({time.monotonic() - t:.1f} s)")
    c = pw.Capture(); c.attach(pw.find("auto")); low = spin(lambda: mixer()["volume"] == LOW); link.process.stdin.close(); gone = spin(lambda: link.process.poll() is not None); ok(low and gone and mixer()["volume"] == .7, f"{mode}: the manager is gone: the helper puts the volume back and ends")
print("      log:", open(f"{W}/after/conf/player-log.txt").read().replace("\n", " | ")[:300])
d, mixer, link = world("before", volume=LOW); os.makedirs(d + "/conf", exist_ok=True); json.dump({"{speakers}|Spotify.exe": .7}, open(d + "/conf/player-volume.json", "w")); pw.find("auto")
ok(spin(lambda: mixer()["volume"] == .7), "everything was killed the last time: the next start puts the volume back, before a player is chosen"); link.process.stdin.close(); link.process.wait(5)
d, mixer, link = world("nothing"); c = pw.Capture(); c.attach(pw.find("auto")); heard(c, 3.5); b = heard(c, .5); ok(mixer()["volume"] == .7 and level(b) > .4, "nothing would be left of the sound: the player stays as loud as it was, and is in the game too"); c.close(); link.process.stdin.close(); link.process.wait(5)
d, mixer, link = world("old"); r = pw.missing(); ok(len(r) == 1 and "media control" in r[0] and pw.players() == [] and mixer()["volume"] == .7, f"a Windows that cannot do it: {r[0]} is missing"); link.process.stdin.close(); link.process.wait(5)
link = pw.link = pw.Link(); link.COMMAND = [sys.executable, "-c", "raise SystemExit"]; t = time.monotonic(); r = [pw.players() for _ in range(6)]; ok(r == [[]] * 6 and len(link.starts) <= 3 and time.monotonic() - t < 5, "a helper that breaks at once is not started for ever")


print("--- calls of Windows objects, with made-up objects")
V, I, K = ctypes.c_void_p, ctypes.c_int32, []
count = {"new": 0, "gone": 0}


def thing(**calls):
    """An object with a table. CALLS: m7=(kinds, function)"""
    count["new"] += 1
    refs = [1]
    def add(me): refs[0] += 1; return refs[0]
    def gone(me):
        refs[0] -= 1; count["gone"] += refs[0] == 0
        assert refs[0] >= 0, "released too often"
        return refs[0]
    def query(me, name, out): refs[0] += 1; out[0] = me; return 0
    table = {0: ((V, ctypes.POINTER(V)), query), 1: ((), add), 2: ((), gone), **{int(k[1:]): x for k, x in calls.items()}}
    f = {n: ctypes.CFUNCTYPE(I, V, *kinds)(fn) for n, (kinds, fn) in table.items()}
    t = (V * (max(f) + 1))(*[ctypes.cast(f[n], V).value if n in f else None for n in range(max(f) + 1)]); me = V(ctypes.addressof(t)); K.append((f, t, me))
    return ctypes.addressof(me)


O = ctypes.POINTER(V)
def gives(make): return (O,), lambda me, out: (out.__setitem__(0, make()), 0)[1]
def value(kind, v): return (ctypes.POINTER(kind),), lambda me, out: (out.__setitem__(0, v), 0)[1]
texts = []
def text(t): b = ctypes.create_unicode_buffer(t); texts.append((b, len(t))); return ctypes.addressof(b)
class Combase:
    """combase.dll"""
    class F:
        def __init__(self, f): self.f = f
        def __call__(self, *a): return self.f(*a)
    def __init__(self):
        F = self.F
        self.RoInitialize = F(lambda n: 1)
        self.WindowsCreateString = F(lambda t, n, out: (setattr(out._obj, "value", text(t)), 0)[1])
        self.WindowsDeleteString = F(lambda h: 0)
        def raw(h, n):
            b, size = next(x for x in texts if ctypes.addressof(x[0]) == h.value); n._obj.value = size; return h.value
        self.WindowsGetStringRawBuffer = F(raw)
        self.RoGetActivationFactory = F(lambda name, iid, out: (setattr(out._obj, "value", factory), 0)[1] if bytes(iid) == bytes(pw.guid("MediaSessions")) else -2147221164)


pressed, late = [], [0]
def later(make):
    """An answer that is not there at once (0, then 1)."""
    n = [0]
    def status(me, out): n[0] += 1; out[0] = int(n[0] > 2); return 0
    return thing(m7=((ctypes.POINTER(I),), status), m8=gives(make)) if make else thing(m7=((ctypes.POINTER(I),), status))
props = lambda: thing(m6=gives(lambda: text("Lied für Ä")), m8=gives(lambda: None), m9=gives(lambda: text("Künstler")))
controls = lambda: thing(m12=value(ctypes.c_ubyte, 1))
def session(app, state):
    def button(name): return (O,), lambda me, out: (pressed.append((app, name)), out.__setitem__(0, later(None)), 0)[2]
    return lambda: thing(m6=gives(lambda: text(app)), m7=gives(lambda: later(props)), m9=gives(lambda: thing(m6=gives(controls), m7=value(I, state))), m10=button("Play"), m11=button("Pause"), m16=button("Next"))
all_ = [session("chrome", 5), session("Spotify.exe", 4)]
view = lambda: thing(m6=((ctypes.c_uint32, O), lambda me, i, out: (out.__setitem__(0, all_[i]()), 0)[1]), m7=value(ctypes.c_uint32, len(all_)))
# IAsyncInfo and the answer are one object here, so its number 7 is the state and 8 the answer, as in the two real tables
factory = thing(m6=gives(lambda: later(lambda: thing(m7=gives(view)))))
ctypes.WinDLL = lambda name: Combase()
m = pw.Media(); r = m.players()
ok([(x["name"], x["status"], x["song"], x["artist"], x["next"]) for x in r] == [("Chrome", "Paused", "Lied für Ä", "Künstler", True), ("Spotify", "Playing", "Lied für Ä", "Künstler", True)], f"players, titles and state through the tables: {r[1]['title']}")
m.press("Spotify.exe", "Pause"); m.press("chrome", "Next"); m.press("nobody", "Play"); ok(pressed == [("Spotify.exe", "Pause"), ("chrome", "Next")], "buttons go to the right player")
del m, r; import gc; gc.collect(); ok(count["new"] - count["gone"] <= 1, f"{count['new']} objects made, {count['gone']} released, none too often")
done = pw.Done(); obj = pw.Ref(done.p); q = obj.as_("ActivateCompletionHandler"); bad = V(); r = obj.call(0, pw.guid("IAudioClient"), ctypes.byref(bad), check=False); obj.call(3, None); ok(q and r == -2147467262 and not bad.value and done.event.is_set(), "the object that Windows calls answers as it should"); q.p = obj.p = None
ok(ctypes.sizeof(pw.Blob) == 24 and pw.Blob.data.offset == 16 and ctypes.sizeof(pw.Entry) == (44 + 260 * ctypes.sizeof(ctypes.c_wchar) + 7) // 8 * 8 and pw.Entry.exe.offset == 44, "the structures have the sizes of 64 bit Windows")
print(f"{failed} failed"); os._exit(bool(failed))
