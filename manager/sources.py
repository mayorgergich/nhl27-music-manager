"""Music sources: audio files, folders and playlist files (m3u, m3u8, pls). FFmpeg reads the sound, so every format it knows works."""
import json, os, random, re, shutil, subprocess, sys, threading
import game_files

RATE, FRAME = 48000, 4          # stereo, 16 bit
TARGET, PEAK = -9.5, 0.89       # the game's own songs are at about -9 LUFS
AUDIO = {".mp3", ".flac", ".ogg", ".oga", ".opus", ".m4a", ".aac", ".wav", ".wma", ".aiff", ".aif", ".alac", ".mka"}
QUIET = {"creationflags": 0x08000000} if sys.platform == "win32" else {}    # no console window
if sys.platform == "win32":     # FFmpeg beside the program, or installed a moment ago: Windows tells running programs nothing about that
    os.environ["PATH"] = os.pathsep.join([os.environ.get("PATH", ""), os.path.dirname(os.path.dirname(os.path.abspath(__file__))), os.path.expandvars(r"%LOCALAPPDATA%\Microsoft\WinGet\Links")])


def has_ffmpeg():
    return shutil.which("ffmpeg") is not None


def find_tracks(source, lost=None):
    """A file, a folder (with everything in it) or a playlist file -> list of paths. lost: gets the lines of a playlist that cannot be used."""
    lost = [] if lost is None else lost
    source = os.path.abspath(os.path.expanduser(source))
    if os.path.isdir(source):
        return sorted(os.path.join(d, f) for d, _, names in os.walk(source) for f in names if os.path.splitext(f)[1].lower() in AUDIO)
    ext = os.path.splitext(source)[1].lower()
    if ext not in (".m3u", ".m3u8", ".pls"):
        return [source] if os.path.isfile(source) else []
    raw = open(source, "rb").read()
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw.decode("cp1252", "replace")
    out = []
    for line in text.splitlines():
        line = line.strip()
        if ext == ".pls":
            m = re.match(r"file\d+\s*=\s*(.+)", line, re.I)
            line = m.group(1) if m else ""
        if not line or line.startswith("#"):
            continue
        if re.match(r"[a-z][a-z0-9+.-]+://", line, re.I):
            lost.append(line.split("?")[0]); print("not supported yet, left out:", lost[-1])
            continue
        if os.sep == "/":
            line = line.replace("\\", "/")
        path = os.path.normpath(os.path.join(os.path.dirname(source), line))
        if os.path.isfile(path):
            out.append(path)
        else:
            lost.append(path); print("file not found, left out:", path)
    return out


class Library:
    """Remembers loudness and title of each file. Files are measured in the background, so that a big folder holds nothing up."""

    def __init__(self, cache):
        self.cache, self.lock, self.queue, self.busy = cache, threading.Condition(), [], None
        try:
            self.known = json.load(open(cache, encoding="utf-8"))
        except (OSError, ValueError):
            self.known = {}

    @staticmethod
    def _key(path):
        try:
            st = os.stat(path)
        except OSError:
            return None
        return f"{path}|{st.st_size}|{int(st.st_mtime)}"

    def info(self, path):
        """gain and name; None = cannot be played. Not measured yet: no change of volume."""
        key = self._key(path)
        if key is None:
            return None
        return self.known.get(key, dict(gain=0.0, name=os.path.splitext(os.path.basename(path))[0]))

    def measure(self, paths):
        with self.lock:
            self.queue = [p for p in dict.fromkeys(paths) if (k := self._key(p)) and (k not in self.known or self.known[k] and "seconds" not in self.known[k])]
            if self.queue and self.busy is None and has_ffmpeg():
                self.busy = ""
                threading.Thread(target=self._work, daemon=True).start()

    def wait(self, seconds):
        with self.lock:
            return self.lock.wait_for(lambda: self.busy is None, seconds)

    def _work(self):
        done = 0
        while True:
            with self.lock:
                self.busy = self.queue.pop(0) if self.queue else None
                path = self.busy
            if path is None or done % 20 == 19:
                tmp = self.cache + ".tmp"
                with open(tmp, "w", encoding="utf-8") as f:
                    json.dump(self.known, f)
                os.replace(tmp, self.cache)
            if path is None:
                with self.lock:
                    self.lock.notify_all()
                    if self.queue:              # new ones came in while saving
                        self.busy = ""
                        continue
                return
            key = self._key(path)
            if key:
                self.known[key] = self._look(path)
            done += 1

    @staticmethod
    def _look(path):
        r = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-i", path, "-map", "0:a:0", "-af", "ebur128=framelog=quiet", "-f", "null", "-"],
                           capture_output=True, **QUIET)
        text = r.stderr.decode("utf-8", "replace")
        loud = re.findall(r"^\s+I:\s+(-?[\d.]+) LUFS", text, re.M)
        if r.returncode != 0 or not loud:
            return None
        tag = {k: m.group(1).strip() for k in ("title", "artist") if (m := re.search(rf"^\s+{k}\s*: (.+)$", text, re.M | re.I))}
        name = " - ".join(x for x in (tag.get("artist"), tag.get("title")) if x) if "title" in tag else os.path.splitext(os.path.basename(path))[0]
        long = re.search(r"Duration: (\d+):(\d+):([\d.]+)", text)
        return dict(gain=round(max(-30.0, min(20.0, TARGET - float(loud[-1]))), 1), name=name, seconds=round(int(long[1]) * 3600 + int(long[2]) * 60 + float(long[3]), 1) if long else 0, **({"title": tag["title"], "artist": tag.get("artist", "")} if "title" in tag else {}))


def title_and_artist(info):
    """For the game's pop-up. Without tags: a file name like "Artist - Title"."""
    if info.get("title"):
        return info["title"], info.get("artist", "")
    artist, dash, title = info["name"].partition(" - ")
    return (title.strip(), artist.strip()) if dash and title.strip() else (info["name"], "")


def decode(path, *options, data=None):
    """FFmpeg -> (process with the sound at its stdout). data: a file in memory instead of a path."""
    p = subprocess.Popen(["ffmpeg", "-nostdin", "-v", "error", *([] if data is None else ["-f", "wav"]), *options[:-1], "-i", path if data is None else "pipe:0", "-map", "0:a:0", "-af", options[-1], "-f", "s16le", "-ac", "2", "-ar", str(RATE), "pipe:1"],
                         stdin=None if data is None else subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, **QUIET)
    if data is not None:
        def feed():
            try:
                p.stdin.write(data); p.stdin.close()
            except OSError:
                pass                            # stopped before the end
        threading.Thread(target=feed, daemon=True).start()
    return p


class Deck:
    """Endless sound from a list of tracks. The next track is opened in advance, so that a slow disk or a busy computer leaves no gap."""

    def __init__(self, library, tracks, shuffle=False, seed=None, start=0.0, once=False):
        """start: seconds to leave out at the beginning; once: silence after the end of a track, until the next one is asked for"""
        self.once, self.ended = once, False
        self.library, self.tracks, self.shuffle, self.start = library, list(tracks), shuffle, float(start)
        self.random, self.order, self.back = random.Random(seed), [], b""
        self.now, self.following, self.name, self.text, self.last = None, None, "", ("", ""), None     # now, following: (process, name, text, track)

    def _open(self):
        while self.tracks:
            if not self.order:
                self.order = list(self.tracks)
                if self.shuffle:
                    self.random.shuffle(self.order)
                    if len(self.order) > 1 and self.order[0] == self.last:
                        self.order.append(self.order.pop(0))
            track = self.order.pop(0)
            got = self.begin(track)
            if got is None:
                print("cannot be played, left out:", track)
                self.tracks = [t for t in self.tracks if t != track]
                self.order = [t for t in self.order if t != track]
                continue
            self.last = track
            return *got, track
        return None

    def begin(self, path):
        """-> (process, name, (title, artist)), None = cannot be played"""
        info = self.library.info(path)
        return info and (decode(path, *(["-ss", str(self.start)] if self.start > 0 else []), f"volume={info['gain']}dB,alimiter=limit={PEAK}:level=false"), info["name"], title_and_artist(info))

    def only(self, tracks):
        """The list has changed. -> is the track that runs now still in it?"""
        self.tracks, self.order = list(tracks), [t for t in self.order if t in tracks]
        if self.following and self.following[3] not in tracks:
            self._stop(self.following)
            self.following = None
        return self.now is None or self.now[3] in tracks

    @staticmethod
    def _stop(track):
        if track:
            track[0].kill(); track[0].stdout.close(); track[0].wait()

    def next_track(self):
        self.back, self.ended = b"", False
        self._stop(self.now)
        self.now = None

    def close(self):
        self.next_track()
        self._stop(self.following)
        self.following = None

    def give_back(self, data):
        """Sound that was handed out but never heard."""
        self.back = data + self.back

    def read(self, frames):
        want = frames * FRAME
        out, self.back = self.back[:want], self.back[want:]
        empty = 0
        while len(out) < want and empty <= len(self.tracks) + 1 and not self.ended:
            if self.now is None:
                self.now = self.following or self._open()
                if self.now is None:
                    break
                self.name, self.text, self.following = self.now[1], self.now[2], self._open()
            part = self.now[0].stdout.read(want - len(out))
            if part:
                out += part[:len(part) - len(part) % FRAME]
                empty = 0
            else:
                self._stop(self.now)
                self.now, self.ended = None, self.once
                empty += 1
        return out + bytes(want - len(out))


class GameDeck(Deck):
    """Songs of the game itself, as loud as they are. tracks: {place: song of the song list}"""

    def __init__(self, root, songs, once=False):
        self.root, self.songs = root, songs
        super().__init__(None, songs, True, once=once)

    def begin(self, place):
        try:
            data = game_files.song(self.root, self.songs[place]["data"])
        except (OSError, ValueError, AssertionError, IndexError, KeyError):
            return None
        title, _, artist = self.songs[place].get("title", "").partition(" - ")
        return decode(None, "anull", data=data), self.songs[place].get("title") or place.rsplit("/", 1)[-1], (title, artist)
