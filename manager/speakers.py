"""The computer's own speakers, for listening to a song in the window. Half a second is always written ahead."""
import array, ctypes, shutil, subprocess, sys, time

RATE, FRAME, VOLUME = 48000, 4, .5
BUFFER = RATE // 2 * FRAME


class Linux:
    def start(self):
        program = next((p for p in ("pw-cat", "pacat") if shutil.which(p)), None)
        if not program:
            raise OSError("pw-cat is missing")
        command = [program, "-p", "--raw", "--rate", str(RATE), "--channels", "2", "--format", "s16", "--volume", str(VOLUME), "-"] if program == "pw-cat" else \
            [program, "-p", "--raw", f"--rate={RATE}", "--channels=2", "--format=s16le", f"--volume={int(65536 * VOLUME ** (1 / 3))}", "--latency-msec=100"]
        self.process = subprocess.Popen(command, stdin=subprocess.PIPE, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        try:
            import fcntl
            fcntl.fcntl(self.process.stdin, 1031, 1 << 20)          # room in the pipe, so that the window never waits
        except OSError:
            pass
        self.begin, self.sent = time.monotonic(), 0
        return self

    def bytesFree(self):
        played = int((time.monotonic() - self.begin) * RATE) * FRAME
        if played > self.sent:                  # ran dry
            self.begin, self.sent, played = time.monotonic(), 0, 0
        return max(0, BUFFER - (self.sent - played))

    def write(self, data):
        try:
            self.process.stdin.write(data); self.process.stdin.flush()
        except (OSError, ValueError):
            pass
        self.sent += len(data)

    def stop(self):
        self.process.kill(); self.process.wait()
        try:
            self.process.stdin.close()
        except OSError:
            pass


class Header(ctypes.Structure):
    _fields_ = [("data", ctypes.c_void_p), ("size", ctypes.c_uint32), ("recorded", ctypes.c_uint32), ("user", ctypes.c_size_t), ("flags", ctypes.c_uint32), ("loops", ctypes.c_uint32),
                ("next", ctypes.c_void_p), ("reserved", ctypes.c_size_t)]


class Windows:
    """waveOut, which every Windows has."""

    def start(self):
        self.dll, self.me, self.blocks = ctypes.WinDLL("winmm"), ctypes.c_void_p(), []
        for name in ("waveOutPrepareHeader", "waveOutWrite", "waveOutUnprepareHeader"):
            getattr(self.dll, name).argtypes = (ctypes.c_void_p, ctypes.c_void_p, ctypes.c_uint32)
        self.dll.waveOutReset.argtypes = self.dll.waveOutClose.argtypes = (ctypes.c_void_p,)
        self.dll.waveOutOpen.argtypes = (ctypes.c_void_p, ctypes.c_uint32, ctypes.c_void_p, ctypes.c_size_t, ctypes.c_size_t, ctypes.c_uint32)
        form = ctypes.create_string_buffer(array.array("H", [1, 2]).tobytes() + array.array("I", [RATE, RATE * FRAME]).tobytes() + array.array("H", [FRAME, 16, 0]).tobytes())
        if self.dll.waveOutOpen(ctypes.byref(self.me), 0xffffffff, form, 0, 0, 0):
            raise OSError("no speakers")
        return self

    def bytesFree(self):
        while self.blocks and self.blocks[0][0].flags & 1:          # played
            self.dll.waveOutUnprepareHeader(self.me, ctypes.byref(self.blocks.pop(0)[0]), ctypes.sizeof(Header))
        return max(0, BUFFER - sum(h.size for h, _ in self.blocks))

    def write(self, data):
        sound = array.array("h", data)
        sound = ctypes.create_string_buffer(array.array("h", [int(v * VOLUME) for v in sound]).tobytes(), len(data))
        h = Header(data=ctypes.addressof(sound), size=len(data))
        self.dll.waveOutPrepareHeader(self.me, ctypes.byref(h), ctypes.sizeof(h)); self.dll.waveOutWrite(self.me, ctypes.byref(h), ctypes.sizeof(h))
        self.blocks.append((h, sound))

    def stop(self):
        self.dll.waveOutReset(self.me); self.bytesFree(); self.dll.waveOutClose(self.me)


Speakers = Windows if sys.platform == "win32" else Linux
Linux.bufferSize = Windows.bufferSize = lambda self: BUFFER
