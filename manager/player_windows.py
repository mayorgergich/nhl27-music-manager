"""Players on Windows: buttons and titles through the media sessions of Windows, the sound as "process loopback" of one program.

EXPERIMENTAL: written from Microsoft's documentation and samples, not yet tried on a real Windows PC.

Windows cannot send the sound of a running program somewhere else. So the player is turned down until nobody hears it, and what is taken
from it is raised again. Whether Windows takes the sound before or after that volume is found out with the first song.
All of this happens in a small program of its own (this file, started as a script): a fault there cannot harm the manager, and it puts the
player's volume back when the manager is gone. Windows remembers the volume of a program, so the old one is also kept in a file,
and put back at the next start if something went wrong."""
import array, ctypes, json, math, os, queue, re, struct, subprocess, sys, threading, time, uuid

RATE, FRAME = 48000, 4
LOW = .001                          # -60 dB
OVER = 1.2 * LOW                    # louder than anything can be that was turned down
FIREFOX = {"308046b0af4a39cb", "6f193ccc56814779", "ca9422711ae1a81c", "e7cf176e110c211b"}      # Firefox gives itself a number for a name
NOT_PLAYERS = {"kytyemulator", "python", "pythonw", "nhl27musicmanager", "faceoff"}


def plain(text):
    return re.sub(r"[^a-z0-9]", "", str(text or "").lower())


def volume_file():
    return os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "nhl27-music-manager", "player-volume.json")


# ---------------------------------------------------------------------------------------------------- what can be tested without Windows

def app_name(app):
    """A name for people from the name Windows gives an app: Spotify.exe, chrome, SpotifyAB.SpotifyMusic_zpdnekdrzrea0!Spotify"""
    if plain(app) in FIREFOX:
        return "Firefox"
    name = app.rsplit("!", 1)[-1] if "!" in app and not app.endswith("!App") else app.split("_")[0].split("!")[0]
    name = re.sub(r"\.exe$", "", re.split(r"[\\/]", name)[-1], flags=re.I)
    name = name.rsplit(".", 1)[-1]
    return {"msedge": "Edge", "chrome": "Chrome", "zunemusic": "Media Player"}.get(plain(name), name[:1].upper() + name[1:])


def is_app(app, exe, own_app=""):
    """Does the program EXE (with the name OWN_APP, if it comes from the store) belong to the app of a media session?"""
    if own_app and own_app.lower() == app.lower():
        return True
    exe = plain(re.sub(r"\.exe$", "", exe, flags=re.I))
    if not exe or exe in NOT_PLAYERS:
        return False
    if plain(app) in FIREFOX:
        return exe == "firefox"
    parts = {plain(re.sub(r"\.exe$", "", p, flags=re.I)) for p in re.split(r"[!\\/_.]", app)} | {plain(re.sub(r"\.exe$", "", app, flags=re.I)), plain(app_name(app))}
    return exe in parts or len(exe) >= 4 and exe in plain(app)


def root_of(pid, processes):
    """The first process of the program: a browser plays its sound in a process that it started. PROCESSES: pid -> (parent, exe)."""
    exe, seen = processes[pid][1].lower(), set()
    while pid not in seen:
        seen.add(pid)
        parent = processes[pid][0]
        if parent not in processes or processes[parent][1].lower() != exe:
            break
        pid = parent
    return pid


def tree(root, processes):
    """ROOT and everything it started."""
    out, more = {root}, True
    while more:
        new = {p for p, (parent, _) in processes.items() if parent in out and p not in out and p != parent}
        out |= new; more = bool(new)
    return out


def find_process(app, processes, sounding, own_app=lambda pid: ""):
    """The first process of the app. SOUNDING: pid -> is it playing now, for the programs that have a sound stream."""
    mine = [p for p in sounding if p in processes and is_app(app, processes[p][1], own_app(p))] or [p for p in processes if is_app(app, processes[p][1])]
    if not mine:                    # a name that says nothing: the only program that plays something
        playing = {root_of(p, processes) for p, on in sounding.items() if on and p in processes and plain(re.sub(r"\.exe$", "", processes[p][1], flags=re.I)) not in NOT_PLAYERS}
        mine = list(playing) if len(playing) == 1 else []
    roots = [root_of(p, processes) for p in mine]
    return max(set(roots), key=lambda r: (roots.count(r), -r)) if roots else None


class Volumes:
    """Turns programs down and puts them back. The old volume is in the file before anything is changed."""

    def __init__(self, path):
        self.path = path
        try:
            with open(path, encoding="utf-8") as f:
                self.old = {str(k): float(v) for k, v in json.load(f).items()}
        except (OSError, ValueError, AttributeError, TypeError):
            self.old = {}

    def save(self):
        try:
            if not self.old:
                if os.path.exists(self.path):
                    os.remove(self.path)
                return True
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            with open(self.path + ".tmp", "w", encoding="utf-8") as f:
                json.dump(self.old, f)
            os.replace(self.path + ".tmp", self.path)
            return True
        except OSError:
            return False

    def lower(self, stream):
        """STREAM has name, get() and set(). Nothing is turned down that could not be put back."""
        now = stream.get()
        if now <= OVER:
            return
        before = self.old.get(stream.name)
        self.old[stream.name] = now
        if before == now or self.save():
            stream.set(LOW)

    def back(self, stream):
        if stream.name in self.old:
            if stream.get() <= OVER:            # not when the person has set another volume meanwhile
                stream.set(self.old[stream.name])
            del self.old[stream.name]; self.save()


class Raise:
    """The sound of a program that was turned down, as loud as it was. Finds out whether Windows takes the sound before or after the volume."""
    LEARN = RATE * 3 // 10          # so much quiet sound says: after
    NOTHING = RATE * 3 // 2         # so much silence says: nothing is left of it
    WRONG = 2 * RATE                # so much sound that does not fit says: it was the other way

    def __init__(self, log=lambda text: None):
        self.tap, self.loud, self.held, self.quiet, self.silent, self.log = None, False, [], 0, 0, log      # tap: None, "before", "after", "nothing"

    def ready(self):
        """May the player be turned down? Only when it was heard first: otherwise nothing can be learned."""
        return self.tap in ("before", "after") or self.tap is None and self.loud

    def found(self, tap):
        self.tap, self.quiet = tap, 0
        self.log(f"Windows takes the sound: {tap} the volume" if tap != "nothing" else "nothing is left of the sound: the player stays on the speakers")

    def __call__(self, data, low):
        """DATA: 32 bit floats. LOW: all streams of the player are turned down. Returns 16 bit sound; nothing while it is not clear how loud it is."""
        a = array.array("f", data)
        n, peak = len(a) // 2, max(max(a), -min(a)) if a else 0.0
        if self.tap is None:
            if peak > .01 and not low:
                self.loud = True
            if low and self.loud:
                self.held.append(a)
                if peak > OVER:
                    self.found("before")
                else:
                    self.quiet, self.silent = (self.quiet + n, 0) if peak > 0 else (self.quiet, self.silent + n)
                    if self.quiet >= self.LEARN:
                        self.found("after")
                    elif self.silent >= self.NOTHING:
                        self.found("nothing")
                    else:
                        return b""
                held, self.held = self.held, []
                return b"".join(self.sound(h) for h in held)
        elif low and self.tap != "nothing" and peak > 0:
            fits = (peak > OVER) == (self.tap == "before")
            self.quiet = 0 if fits else self.quiet + n
            if self.quiet > self.WRONG:
                self.found("after" if self.tap == "before" else "before")
        return self.sound(a)

    def sound(self, a):
        k = 32767.0
        if self.tap == "after" and a and max(max(a), -min(a)) <= OVER:      # louder: a new stream that is not turned down yet
            k /= LOW
        return array.array("h", [max(-32768, min(32767, int(v * k))) for v in a]).tobytes()


class Steady:
    """Sound that comes as regularly as the clock: silence where the program gives nothing."""
    LATE = RATE // 10

    def __init__(self, clock=time.monotonic):
        self.clock, self.begin, self.sent = clock, clock(), 0

    def __call__(self, data, wait=False):
        self.sent += len(data) // FRAME
        due = int((self.clock() - self.begin) * RATE)
        if self.sent > due:
            self.begin, self.sent = self.clock(), 0
        elif not wait and due - self.sent > self.LATE:
            n = due - self.sent - self.LATE // 2
            self.sent += n
            data += bytes(n * FRAME)
        return data


# ---------------------------------------------------------------------------------------------------- Windows, inside the helper

class Ref:
    """An object of Windows (COM): a call is a number in its table. Released when nobody needs it."""

    def __init__(self, p):
        self.p = p

    def call(self, n, *args, check=True):
        kinds = [type(a) if isinstance(a, ctypes._SimpleCData) and not isinstance(a, ctypes.c_void_p) else ctypes.c_void_p for a in args]
        table = ctypes.cast(self.p, ctypes.POINTER(ctypes.POINTER(ctypes.c_void_p)))[0]
        r = ctypes.CFUNCTYPE(ctypes.c_int32, ctypes.c_void_p, *kinds)(table[n])(self.p, *args)     # 64 bit Windows has only one way to call
        if check and r < 0:
            raise OSError(f"call {n}: 0x{r & 0xffffffff:08x}")
        return r

    def get(self, n, *args):
        out = ctypes.c_void_p()
        self.call(n, *args, ctypes.byref(out))
        return Ref(out.value) if out.value else None

    def number(self, n, kind=ctypes.c_int32):
        out = kind()
        self.call(n, ctypes.byref(out))
        return out.value

    def as_(self, name):
        return self.get(0, guid(name))

    def __del__(self):
        if self.p and sys and not sys.is_finalizing():
            p, self.p = self.p, None
            Ref.call(type("Bare", (), {"p": p})(), 2, check=False)


IDS = dict(IUnknown="00000000-0000-0000-c000-000000000046", IAgileObject="94ea2b94-e9cc-49e0-c0ff-ee64ca8f5b90", IAsyncInfo="00000036-0000-0000-c000-000000000046",
           MMDeviceEnumerator="bcde0395-e52f-467c-8e3d-c4579291692e", IMMDeviceEnumerator="a95664d2-9614-4f35-a746-de8db63617e6",
           IAudioSessionManager2="77aa99a0-1bd6-484f-8bc7-2c654c9a9b6f", IAudioSessionControl2="bfb7ff88-7239-4fc9-8fa2-07c950be9c6d",
           ISimpleAudioVolume="87ce5498-68d6-44e5-9215-6da47ef883d8", IAudioClient="1cb9ad4c-dbfa-4c32-b178-c2f568a703b2", IAudioCaptureClient="c8adbd64-e71e-48a0-a4de-185c395cd317",
           ActivateCompletionHandler="41d949ab-9862-444a-80f6-c261334da5eb", MediaSessions="2050c4ee-11a0-57de-aed7-c97c70338245")


def guid(name):
    return (ctypes.c_byte * 16).from_buffer_copy(uuid.UUID(IDS[name]).bytes_le)


def ok(r):
    if r < 0:
        raise OSError(f"0x{r & 0xffffffff:08x}")


class Media:
    """The media sessions of Windows: what the media keys work on."""
    CLASS = "Windows.Media.Control.GlobalSystemMediaTransportControlsSessionManager"
    BUTTONS = {"Play": 10, "Pause": 11, "Next": 16}

    def __init__(self):
        self.dll = d = ctypes.WinDLL("combase")
        d.WindowsGetStringRawBuffer.restype, d.WindowsGetStringRawBuffer.argtypes = ctypes.c_void_p, (ctypes.c_void_p, ctypes.c_void_p)
        d.WindowsDeleteString.argtypes = (ctypes.c_void_p,)
        d.WindowsCreateString.argtypes = (ctypes.c_wchar_p, ctypes.c_uint32, ctypes.c_void_p)
        d.RoGetActivationFactory.argtypes = (ctypes.c_void_p,) * 3
        for f in (d.RoInitialize, d.RoGetActivationFactory, d.WindowsCreateString):
            f.restype = ctypes.c_int32
        d.RoInitialize(1)
        name, out = ctypes.c_void_p(), ctypes.c_void_p()
        ok(d.WindowsCreateString(self.CLASS, len(self.CLASS), ctypes.byref(name)))
        try:
            ok(d.RoGetActivationFactory(name, guid("MediaSessions"), ctypes.byref(out)))
        finally:
            d.WindowsDeleteString(name)
        self.manager, self.last = self.wait(Ref(out.value).get(6)), {}

    def wait(self, op, result=True, sec=3):
        info, end = op.as_("IAsyncInfo"), time.monotonic() + sec
        while (s := info.number(7)) == 0:
            if time.monotonic() > end:
                raise OSError("no answer")
            time.sleep(.005)
        if s != 1:
            raise OSError("refused")
        return op.get(8) if result else None

    def text(self, ref, n):
        h = ctypes.c_void_p()
        ref.call(n, ctypes.byref(h))
        if not h.value:
            return ""
        try:
            size = ctypes.c_uint32()
            return ctypes.wstring_at(self.dll.WindowsGetStringRawBuffer(h, ctypes.byref(size)), size.value)
        finally:
            self.dll.WindowsDeleteString(h)

    def sessions(self):
        view = self.manager.get(7)
        for i in range(view.number(7, ctypes.c_uint32)):
            s = view.get(6, ctypes.c_uint32(i))
            if s:
                yield self.text(s, 6), s

    def players(self):
        out = {}
        for app, s in self.sessions():
            try:
                info = s.get(9)
                status = {4: "Playing", 5: "Paused", 2: None}.get(info.number(7), "Stopped")       # 2: it changes just now
                controls = info.get(6)
                more = bool(controls.number(12, ctypes.c_ubyte)) if controls else False
                try:
                    p = self.wait(s.get(7), sec=1)
                    song, artist = self.text(p, 6), self.text(p, 9) or self.text(p, 8)
                except OSError:                 # some have none for a moment
                    song, artist = self.last.get(app, {}).get("song", ""), self.last.get(app, {}).get("artist", "")
                status = status or self.last.get(app, {}).get("status", "Playing")
                p = dict(id=app, name=app_name(app), track=artist + "|" + song, next=more, status=status, song=song, artist=artist, title=" - ".join(x for x in (artist, song) if x))
                if app not in out or status == "Playing" != out[app]["status"]:
                    out[app] = p
            except OSError:
                continue
        self.last = out
        return list(out.values())

    def press(self, app, button):
        all_ = [s for a, s in self.sessions() if a == app]
        for s in sorted(all_, key=lambda s: s.get(9).number(7) != 4)[:1]:
            self.wait(s.get(self.BUTTONS[button]), result=False, sec=1)


class Stream:
    """One entry of the volume mixer."""

    def __init__(self, control, volume, name):
        self.control, self.volume, self.name = control, volume, name
        self.pid, self.playing = control.number(14, ctypes.c_uint32), control.number(3) == 1

    def get(self):
        return self.volume.number(4, ctypes.c_float)

    def set(self, v):
        self.volume.call(3, ctypes.c_float(v), None)


class Entry(ctypes.Structure):
    _fields_ = [("size", ctypes.c_uint32), ("usage", ctypes.c_uint32), ("pid", ctypes.c_uint32), ("heap", ctypes.c_size_t), ("module", ctypes.c_uint32), ("threads", ctypes.c_uint32),
                ("parent", ctypes.c_uint32), ("priority", ctypes.c_int32), ("flags", ctypes.c_uint32), ("exe", ctypes.c_wchar * 260)]


class Blob(ctypes.Structure):
    _fields_ = [("kind", ctypes.c_uint16), ("rest", ctypes.c_uint16 * 3), ("size", ctypes.c_uint32), ("data", ctypes.c_void_p)]


class Done:
    """The small object that Windows calls when the sound of a program is there."""

    def __init__(self):
        self.event = threading.Event()
        C, p = ctypes.CFUNCTYPE, ctypes.c_void_p
        self.functions = [C(ctypes.c_int32, p, p, ctypes.POINTER(p))(self.query), C(ctypes.c_uint32, p)(lambda me: 2), C(ctypes.c_uint32, p)(lambda me: 1), C(ctypes.c_int32, p, p)(self.done)]
        self.table = (p * 4)(*[ctypes.cast(f, p).value for f in self.functions])
        self.me = p(ctypes.addressof(self.table))
        self.p = ctypes.addressof(self.me)

    def query(self, me, name, out):
        good = ctypes.string_at(name, 16) in [bytes(guid(n)) for n in ("IUnknown", "IAgileObject", "ActivateCompletionHandler")]
        out[0] = me if good else None
        return 0 if good else -2147467262

    def done(self, me, operation):
        self.event.set()
        return 0


class Sound:
    """The programs in the volume mixer, and the sound of one of them."""

    def __init__(self):
        self.kernel, self.ole, self.device = ctypes.WinDLL("kernel32"), ctypes.WinDLL("ole32"), ctypes.WinDLL("mmdevapi")
        self.kernel.CreateToolhelp32Snapshot.restype = self.kernel.OpenProcess.restype = self.kernel.CreateEventW.restype = ctypes.c_void_p
        self.kernel.CloseHandle.argtypes = (ctypes.c_void_p,)
        self.kernel.WaitForSingleObject.argtypes = (ctypes.c_void_p, ctypes.c_uint32)
        self.kernel.Process32FirstW.argtypes = self.kernel.Process32NextW.argtypes = (ctypes.c_void_p, ctypes.c_void_p)
        self.kernel.CreateEventW.argtypes = (ctypes.c_void_p, ctypes.c_int, ctypes.c_int, ctypes.c_void_p)
        self.ole.CoTaskMemFree.argtypes = (ctypes.c_void_p,)
        self.ole.CoCreateInstance.argtypes = (ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_void_p)
        self.device.ActivateAudioInterfaceAsync.argtypes = (ctypes.c_wchar_p,) + (ctypes.c_void_p,) * 4
        for f in (self.ole.CoInitializeEx, self.ole.CoCreateInstance, self.device.ActivateAudioInterfaceAsync):
            f.restype = ctypes.c_int32
        self.ole.CoInitializeEx(None, 0)
        self.event = self.kernel.CreateEventW(None, 0, 0, None)
        self.client = self.capture = None
        self.keep = []                          # what Windows may still call

    def processes(self):
        out, e = {}, Entry(size=ctypes.sizeof(Entry))
        h = self.kernel.CreateToolhelp32Snapshot(ctypes.c_uint32(2), ctypes.c_uint32(0))
        more = self.kernel.Process32FirstW(h, ctypes.byref(e))
        while more:
            out[e.pid] = (e.parent, e.exe)
            more = self.kernel.Process32NextW(h, ctypes.byref(e))
        self.kernel.CloseHandle(h)
        return out

    def store_app(self, pid):
        h = self.kernel.OpenProcess(ctypes.c_uint32(0x1000), 0, ctypes.c_uint32(pid))
        if not h:
            return ""
        size, text = ctypes.c_uint32(260), ctypes.create_unicode_buffer(260)
        try:
            return text.value if self.kernel.GetApplicationUserModelId(ctypes.c_void_p(h), ctypes.byref(size), text) == 0 else ""
        except AttributeError:
            return ""
        finally:
            self.kernel.CloseHandle(h)

    def streams(self):
        out = ctypes.c_void_p()
        ok(self.ole.CoCreateInstance(guid("MMDeviceEnumerator"), None, 23, guid("IMMDeviceEnumerator"), ctypes.byref(out)))
        devices, found = Ref(out.value).get(3, ctypes.c_int32(0), ctypes.c_uint32(1)), []
        for i in range(devices.number(3, ctypes.c_uint32)):
            try:
                manager = devices.get(4, ctypes.c_uint32(i)).get(3, guid("IAudioSessionManager2"), ctypes.c_uint32(23), None)
                sessions = manager.get(5)
                for k in range(sessions.number(3)):
                    control = sessions.get(4, ctypes.c_int32(k)).as_("IAudioSessionControl2")
                    if control.call(15, check=False) == 0:          # the sounds of Windows itself
                        continue
                    name = ctypes.c_void_p()
                    control.call(12, ctypes.byref(name))
                    text = ctypes.wstring_at(name.value) if name.value else ""
                    self.ole.CoTaskMemFree(name)
                    found.append(Stream(control, control.as_("ISimpleAudioVolume"), text))
            except (OSError, AttributeError):
                continue
        return found

    def open(self, pid):
        """Begin to take the sound of this process and all it started."""
        self.shut()
        done, op, r, thing = Done(), ctypes.c_void_p(), ctypes.c_int32(), ctypes.c_void_p()
        what = (ctypes.c_uint32 * 3)(1, pid, 0)                 # process loopback, of this process, with its children
        blob = Blob(kind=65, size=ctypes.sizeof(what), data=ctypes.addressof(what))
        self.keep = [done, what, blob]
        ok(self.device.ActivateAudioInterfaceAsync("VAD\\Process_Loopback", guid("IAudioClient"), ctypes.byref(blob), done.p, ctypes.byref(op)))
        op = Ref(op.value)
        if not done.event.wait(3):
            raise OSError("no answer")
        op.call(3, ctypes.byref(r), ctypes.byref(thing))
        ok(r.value)
        thing = Ref(thing.value)
        form = ctypes.create_string_buffer(struct.pack("<HHIIHHH", 3, 2, RATE, RATE * 8, 8, 32, 0))        # 32 bit floats: turned down very far, nothing is lost
        for size in (2000000, 0):
            client = thing.as_("IAudioClient")
            try:
                client.call(3, ctypes.c_int32(0), ctypes.c_uint32(0x80060000), ctypes.c_int64(size), ctypes.c_int64(0), form, None)
                break
            except OSError:
                if not size:
                    raise
        client.call(13, ctypes.c_void_p(self.event))
        self.capture = client.get(14, guid("IAudioCaptureClient"))
        client.call(10)
        self.client = client

    def read(self):
        """What has come since the last time."""
        out = []
        while self.capture and (n := self.capture.number(5, ctypes.c_uint32)):
            data, frames, flags = ctypes.c_void_p(), ctypes.c_uint32(), ctypes.c_uint32()
            self.capture.call(3, ctypes.byref(data), ctypes.byref(frames), ctypes.byref(flags), None, None)
            out.append(bytes(frames.value * 8) if flags.value & 2 or not data.value else ctypes.string_at(data.value, frames.value * 8))
            self.capture.call(4, frames)
        return b"".join(out)

    def wait(self, ms):
        self.kernel.WaitForSingleObject(self.event, ms)

    def shut(self):
        if self.client:
            self.client.call(11, check=False)
        self.capture = self.client = None


class Helper:
    """Commands come in as lines of JSON, answers and sound go out in blocks: a letter, the length, the content."""

    def __init__(self, media=Media, sound=Sound, path=None, out=None):
        path = path or volume_file()
        self.media, self.sound, self.volumes, self.out = media, sound, Volumes(path), out or sys.stdout.buffer
        self.notes, self.told, self.began = os.path.join(os.path.dirname(path), "player-log.txt"), [], time.monotonic()
        self.lock, self.stop, self.asked, self.app, self.listening = threading.Lock(), threading.Event(), queue.Queue(), None, False
        self.fault, self.ready, self.shut = {}, threading.Event(), threading.Event()

    def send(self, letter, data):
        with self.lock:
            try:
                self.out.write(letter + struct.pack("<I", len(data)) + data); self.out.flush()
            except (OSError, ValueError):
                self.stop.set()

    def log(self, text):
        """For people who try this and want to tell how it went. No titles of songs."""
        if text in self.told[-3:] or len(self.told) > 300:
            return
        try:
            os.makedirs(os.path.dirname(self.notes), exist_ok=True)
            with open(self.notes, "a" if self.told else "w", encoding="utf-8") as f:
                f.write(f"{time.monotonic() - self.began:8.1f}  {text}\n")
        except OSError:
            pass
        self.told.append(text)

    def answer(self, n, value):
        self.send(b"J", json.dumps({"n": n, "is": value}).encode())

    def run(self, lines):
        import platform
        self.log(f"{platform.system()} {platform.version()}" + (f", volumes of the last time: {len(self.volumes.old)}" if self.volumes.old else ""))
        threads = [threading.Thread(target=f, daemon=True) for f in (self.talk, self.listen)]
        for t in threads:
            t.start()
        for line in lines:
            c = json.loads(line)
            if c["do"] in ("players", "press", "probe"):
                self.asked.put(c)
            elif c["do"] == "open":
                self.listening = True
            elif c["do"] == "attach":
                self.app = c["id"]
            elif c["do"] == "close":
                self.app, self.listening = None, False
                self.shut.clear(); self.shut.wait(3); self.answer(c["n"], True)
            if self.stop.is_set():
                break
        self.app, self.listening = None, False
        self.stop.set(); self.asked.put(None)
        threads[1].join(5)

    def talk(self):
        try:
            media = self.media()
        except (OSError, AttributeError) as e:
            media, self.fault["media"] = None, str(e)
            self.log(f"no media control: {e}")
        while c := self.asked.get():
            value = None
            try:
                if c["do"] == "probe":
                    self.ready.wait(8); value = dict(self.fault)
                elif c["do"] == "players":
                    value = media.players() if media else []
                elif media:
                    media.press(c["id"], c["button"])
            except OSError as e:
                value = [] if c["do"] == "players" else None
                self.log(f"{c['do']}: {e}")
            self.answer(c["n"], value)

    def listen(self):
        try:
            sound = self.sound()
            sound.open(os.getpid()); sound.shut()           # can this Windows do it at all?
        except (OSError, AttributeError) as e:
            self.fault["sound"] = str(e); self.ready.set(); self.log(f"no sound of one program: {e}")
            while not self.stop.is_set():
                self.shut.set(); time.sleep(.1)
            return
        self.ready.set()
        raise_, steady, app, root, family, low, looked, listed, processes = Raise(self.log), None, None, None, set(), 0.0, 0.0, 0.0, {}
        while True:
            now, stop = time.monotonic(), self.stop.is_set()
            over = stop or not self.listening
            try:
                if over and root is None and not self.volumes.old:      # nothing to do
                    steady, app = None, None
                    self.shut.set()
                    if stop:
                        return
                    time.sleep(.1)
                    continue
                if over or app != self.app or now - looked >= .2:
                    looked, streams = now, sound.streams()
                    if app != self.app or over:
                        app, root, family, low = None if over else self.app, None, set(), 0.0
                        sound.shut()
                    if now - listed > 2 or any(s.pid not in processes for s in streams):
                        listed, processes = now, sound.processes()
                        family = tree(root, processes) if root in processes else set()
                    if app and root not in processes:
                        sound.shut(); low, playing = 0.0, {}
                        for s in streams:
                            playing[s.pid] = playing.get(s.pid, False) or s.playing
                        root = find_process(app, processes, playing, sound.store_app)
                        family = tree(root, processes) if root else set()
                        if root:
                            sound.open(root); self.log(f"{app}: {processes[root][1]}, {len(family)} processes, {sum(s.pid in family for s in streams)} streams")
                        else:
                            self.log(f"{app}: no such program. Sound comes from: " + ", ".join(sorted({processes[p][1] for p in playing if p in processes})))
                    mine = [s for s in streams if s.pid in family]
                    quiet = bool(mine) and raise_.ready()
                    for s in mine if quiet else ():
                        self.volumes.lower(s)
                    low = low or now if quiet else 0.0
                    for s in streams:
                        if s.name in self.volumes.old and not (quiet and s.pid in family):
                            self.volumes.back(s)
                if over:                        # what could not be put back stays in the file until the program is there again
                    self.shut.set()
                    if stop:
                        return
                    self.stop.wait(1)
                    continue
                steady = steady or Steady()
                sound.wait(10)
                data = sound.read() if root else b""
                out = raise_(data, bool(low) and now - low > .3) if data else b""      # the new volume takes a moment to be heard
                out = steady(out, wait=bool(data) and not out)
                if out:
                    self.send(b"S", out)
            except OSError as e:                # the program was closed, or the headphones were pulled out
                self.log(f"sound: {e}")
                root, family, low = None, set(), 0.0
                sound.shut()
                if stop:
                    return
                time.sleep(.2)


# ---------------------------------------------------------------------------------------------------- the side of the manager

class Link:
    """The helper program: started when it is needed, and again when it broke."""
    COMMAND = None                  # the tests put something else here

    def __init__(self):
        self.lock, self.process, self.n, self.waiting, self.starts, self.fault = threading.RLock(), None, 0, {}, [], None
        self.sound, self.more, self.opened, self.app = bytearray(), threading.Condition(), False, None
        self.owner = None

    def running(self):
        with self.lock:
            if self.process and self.process.poll() is None:
                return True
            now = time.monotonic()
            self.starts = [t for t in self.starts if now - t < 60]
            if len(self.starts) >= 3:           # it breaks again and again
                return False
            self.starts.append(now)
            try:
                self.process = subprocess.Popen(self.COMMAND or [sys.executable, "-X", "utf8", os.path.abspath(__file__)], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            except OSError:
                return False
            threading.Thread(target=self._read, args=(self.process,), daemon=True).start()
            if self.opened:
                self._write(dict(do="open"))
                self._write(dict(do="attach", id=self.app))
            return True

    def _write(self, c):
        try:
            self.process.stdin.write(json.dumps(c).encode() + b"\n"); self.process.stdin.flush()
            return True
        except (OSError, ValueError):
            return False

    def _read(self, p):
        while True:
            head = p.stdout.read(5)
            data = p.stdout.read(struct.unpack("<I", head[1:])[0]) if len(head) == 5 else b""
            if len(head) < 5:
                break
            if head[:1] == b"S":
                with self.more:
                    self.sound += data
                    del self.sound[:max(0, len(self.sound) - 10 * RATE * FRAME)]
                    self.more.notify_all()
            else:
                r = json.loads(data)
                w = self.waiting.pop(r["n"], None)
                if w:
                    w[1] = r["is"]; w[0].set()
        for w in list(self.waiting.values()):
            w[0].set()

    def ask(self, do, sec=4, **more):
        with self.lock:
            if not self.running():
                return None
            self.n += 1
            n, w = self.n, [threading.Event(), None]
            self.waiting[n] = w
            if not self._write(dict(do=do, n=n, **more)):
                self.waiting.pop(n, None)
                return None
        w[0].wait(sec)
        self.waiting.pop(n, None)
        return w[1]

    def tell(self, do, **more):
        with self.lock:
            if self.running():
                self._write(dict(do=do, **more))


link = Link()


def missing():
    """What this Windows cannot do, in words for the window."""
    if link.fault is None:
        r = link.ask("probe", 12)
        link.fault = [] if r == {} else ["Music player: " + ("media control of Windows" if r and "media" in r else "sound of one program (Windows 10 version 2004 or newer)")]
    return link.fault


def players():
    return link.ask("players") or []


def find(choice):
    """The chosen player; 'auto' takes the one that plays, or else the one that was used last."""
    all_ = players()
    if choice != "auto":
        return next((p for p in all_ if p["id"] == choice), None)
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
    if player.get("id"):
        link.ask("press", 2, id=player["id"], button=button)


class Capture:
    def __init__(self):
        with link.more:
            link.owner = self                   # with another player chosen, the new one can be there before the old one is closed
            link.sound.clear()
        link.opened, link.app = True, None
        link.tell("open")

    def read(self, size):
        with link.more:
            end = time.monotonic() + .5
            while len(link.sound) < size:
                if not link.opened or link.owner is not self or not link.more.wait(max(0, end - time.monotonic())) and time.monotonic() >= end:
                    return b""
            if link.owner is not self:
                return b""
            data = bytes(link.sound[:size]); del link.sound[:size]
        return data

    def attach(self, player):
        app = player.get("id") if player else None
        if link.owner is self and app != link.app:
            link.app = app
            link.tell("attach", id=app)

    def close(self):
        """The player is as loud as before when this returns."""
        if link.owner is self:
            link.owner, link.opened, link.app = None, False, None
            link.ask("close", 5)


if __name__ == "__main__":
    Helper().run(sys.stdin.buffer)
