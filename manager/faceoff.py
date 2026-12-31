"""Faceoff and the patch file: the official Faceoff loads the player's music into the game while the Music Manager is open.
Windows: a settings file for this game beside Faceoff's own (builds/<build>/cfg<title>.json) carries the option --game-patch. Faceoff's app and its script
         play-nhl27.ps1 add the options in it to those of cfgGlobal.json (seen with the app of 0.72.1). It is taken out again when the Music Manager is closed or the switch is off, so that Faceoff's online play, which needs the same option, works.
Linux:   Faceoff's start script takes no options, so the game is started from here, with the settings of that script (nhl27.env, my.env).
Settings: "faceoff" (its folder), "own_music" (the switch). --start COMMAND: another way to start the game, {patch} is the patch file."""
import json, os, re, subprocess, sys, threading
import game_patch

NAME = "nhl27-music.json"
OPTION = re.compile(r'\s*--game-patch\s+(?:"[^"]*' + re.escape(NAME) + r'"|\S*' + re.escape(NAME) + r")")
WINDOWS = sys.platform == "win32"


def is_linux(folder):
    return os.path.isfile(os.path.join(folder, "kyty_emulator")) and os.path.isfile(os.path.join(folder, "nhl27.env"))


def is_windows(folder):
    return os.path.isfile(os.path.join(folder, "Faceoff.exe")) and os.path.isdir(os.path.join(folder, "builds"))


def find(folder, up=4):
    """The folder of Faceoff: the one that was chosen, or one above it (someone picks builds or the emulator's own folder)."""
    good, folder = is_windows if WINDOWS else is_linux, os.path.abspath(folder)
    for _ in range(up):
        if good(folder):
            return folder
        folder = os.path.dirname(folder)
    return None


def read(path):
    with open(path, encoding="utf-8-sig") as f:
        return json.load(f)


def write(path, d):
    """Only ASCII, because Windows PowerShell reads a file without a mark in the code page of the PC."""
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="ascii", newline="\n") as f:
        json.dump(d, f, indent=2)
    os.replace(tmp, path)


def build_folder(folder):
    """The build that Faceoff uses now: the one it picked, else the newest."""
    builds, exe = os.path.join(folder, "builds"), lambda b: os.path.isfile(os.path.join(folder, "builds", b, "kyty_emulator.exe"))
    try:
        picked = read(os.path.join(folder, "faceoff.json")).get("build")
    except (OSError, ValueError, AttributeError):
        picked = None
    if isinstance(picked, str) and picked and exe(picked):
        return os.path.join(builds, picked)
    all_of_them = sorted((b for b in os.listdir(builds) if exe(b)), key=lambda b: int("0" + re.sub(r"\D", "", b)))
    return os.path.join(builds, all_of_them[-1]) if all_of_them else None


def options(path):
    """extra_args of a settings file of Faceoff. None: there is no such file or no such entry."""
    try:
        d = read(path)
    except FileNotFoundError:
        return None
    if not isinstance(d, dict) or not isinstance(d.get("emu", {}), dict):
        raise ValueError(path)
    return d.get("emu", {}).get("extra_args")


def switch(build, title, patch):
    """Puts the option for the patch file into the settings of this build, or takes it out (patch None). True: something was changed."""
    path, everything = os.path.join(build, f"cfg{title}.json"), os.path.join(build, "cfgGlobal.json")
    mine = options(path); there = os.path.isfile(path)
    if patch is None and (mine is None or not OPTION.search(mine)):
        return False
    before = OPTION.sub("", mine or "").strip()
    if patch is not None and "--game-patch" in (before + " " + (options(everything) or "")).split():
        raise game_patch.PatchError("Faceoff loads another patch file")
    d = read(path) if there else {"emu": {"env": {}}}
    if not there and os.path.isfile(everything) and "version" in (g := read(everything)):
        d["version"] = g["version"]
    emu = d.setdefault("emu", {}); emu.setdefault("env", {})
    if patch is not None:
        patch = patch.replace("\\", "/")                                             # Faceoff takes both, and this way nothing has to be escaped
        want = " ".join(x for x in (before, "--game-patch", f'"{patch}"' if " " in patch else patch) if x)
        if mine == want:
            return False
        emu["extra_args"] = want
    else:
        emu["extra_args"] = before
        if not before:
            del emu["extra_args"]
        if set(d) <= {"version", "emu"} and emu == {"env": {}}:                     # nothing left but what was made here
            os.remove(path)
            return True
    write(path, d)
    return True


def script_settings(folder):
    """(variables, size) as Faceoff's start script reads them."""
    env, size = {}, "1920x1080"
    for name in ("nhl27.env", "my.env"):
        try:
            with open(os.path.join(folder, name), encoding="utf-8", errors="replace") as f:
                lines = f.read().splitlines()
        except OSError:
            continue
        for line in lines:
            if re.match(r"SCREEN=\d+x\d+", line):
                size = line[7:]
            elif re.match(r"[A-Z]\w*=", line):
                key, _, value = line.partition("="); env[key] = value
    return env, size.split("x")


def running():
    """Is a game running? Linux only."""
    for pid in filter(str.isdigit, os.listdir("/proc")) if os.path.isdir("/proc") else ():
        try:
            with open(f"/proc/{pid}/comm") as f:
                if f.read().strip() == "kyty_emulator":
                    return True
        except OSError:
            pass
    return False


class Faceoff:
    def __init__(self, manager):
        self.manager, self.command, self.lock = manager, [], threading.Lock()       # command: from --start
        self.problem, self.popup, self.game, self.starting = "", True, None, False
        self.closed = False
        if WINDOWS and not self.folder and (found := find(os.path.dirname(os.path.abspath(__file__)), 7)):      # the mod lies in Faceoff's folder
            manager.conf["faceoff"] = found

    @property
    def folder(self):
        return self.manager.conf.get("faceoff", "")

    @property
    def on(self):
        return bool(self.manager.conf.get("own_music", True))

    @property
    def ready(self):
        return bool(self.command or self.folder and find(self.folder) == self.folder)

    def root(self):
        """The game that will be started. Faceoff on Windows remembers a folder of its own."""
        if WINDOWS and self.folder:
            try:
                with open(os.path.join(self.folder, "game_path.txt"), encoding="utf-8-sig") as f:
                    path = f.readline().strip()
                path = os.path.dirname(path) if os.path.basename(path).lower() == "eboot.bin" else path
                if os.path.isfile(os.path.join(path, "eboot.bin")):
                    return path
            except OSError:
                pass
        return self.manager.root

    def patch(self):
        """The patch file for the game that is there now."""
        root = self.root()
        if not root or not os.path.isdir(root):
            raise game_patch.PatchError("Game folder not found")
        path = os.path.join(self.folder if WINDOWS else self.manager.base, NAME)
        self.popup = game_patch.update(root, path, self.manager.conf["port"])
        return path

    def check(self):
        """Settings of Faceoff as the switch says. Windows only; called at the start, when something changes and now and then, because Faceoff and the game get updates."""
        with self.lock:
            if not WINDOWS or not self.folder or self.closed:
                return
            if not self.ready:
                self.problem = "Faceoff not found"
                return
            build = None
            try:
                build = build_folder(self.folder)
                if build is None:
                    raise game_patch.PatchError("Faceoff has no build yet")
                patch = self.patch() if self.on else None
                self.off(keep=build if patch else None)
                if patch:
                    switch(build, game_patch.about(self.root())[0], patch)
                self.problem = ""
            except (game_patch.PatchError, OSError, ValueError) as e:
                self.off()                      # a patch file that does not fit would keep the game from starting
                self.problem = str(e) if isinstance(e, game_patch.PatchError) else "Faceoff's settings cannot be changed"

    def off(self, keep=None):
        """Our option out of all builds but one. Also after a crash of the Music Manager, so it looks into every build."""
        builds = os.path.join(self.folder, "builds")
        for build in sorted(os.listdir(builds)) if os.path.isdir(builds) else ():
            folder = os.path.join(builds, build)
            for name in os.listdir(folder) if os.path.isdir(folder) and folder != keep else ():
                if m := re.fullmatch(r"cfg([A-Z]{4}\d{5})\.json", name):
                    try:
                        switch(folder, m[1], None)
                    except (OSError, ValueError):
                        pass

    def choose(self, folder):
        found = find(folder)
        if not found:
            self.problem = "No Faceoff in this folder"
            return False
        with self.lock:
            if WINDOWS and self.ready and found != self.folder:
                self.off()
            self.manager.conf["faceoff"], self.problem = found, ""; self.manager.save()
        self.check()
        return True

    def set_on(self, on):
        self.manager.conf["own_music"] = bool(on); self.manager.save(); self.check()

    def busy(self):
        return self.starting or self.plays()

    def plays(self):
        return bool(self.manager.conn or self.game and self.game.poll() is None or not WINDOWS and running())

    def start(self):
        """Starts the game (Linux) or opens Faceoff, whose Play button starts it (Windows)."""
        self.check()
        with self.lock:
            try:
                if self.problem and WINDOWS or self.plays():
                    return False
                self.starting = True            # until the game runs: the window asks at any time
                patch, env = "", dict(os.environ)
                if WINDOWS:
                    command, folder, log = [os.path.join(self.folder, "Faceoff.exe")], self.folder, None
                elif self.command:
                    patch = self.patch() if self.on else ""
                    command, folder = [c.replace("{patch}", patch) for c in self.command], self.manager.base
                    log = os.path.join(self.manager.base, "game-start.txt")
                else:
                    patch = self.patch() if self.on else ""
                    if not os.path.isfile(os.path.join(self.root() or "", "eboot.bin")):
                        raise game_patch.PatchError("Game folder not found")
                    more, (width, height) = script_settings(self.folder); env.update(more); folder = self.folder
                    command = [os.path.join(folder, "kyty_emulator"), "--game", self.root(), "--screen-width", width, "--screen-height", height, *(["--game-patch", patch] if patch else [])]
                    log = os.path.join(folder, "play_log.txt")
                    if os.path.isfile(log):
                        os.replace(log, os.path.join(folder, "play_log_previous.txt"))
                out = open(log, "wb") if log else subprocess.DEVNULL
                self.game = subprocess.Popen(command, cwd=folder, env=env, stdin=subprocess.DEVNULL, stdout=out, stderr=subprocess.STDOUT, start_new_session=not WINDOWS)
                if log:
                    out.close()
                self.problem = ""
                return True
            except game_patch.PatchError as e:
                self.problem = str(e)
            except OSError:
                self.problem = "Faceoff does not start"
            finally:
                self.starting = False
            return False

    def ended(self):
        """Says it when the game could not be started. Asked by the window now and then."""
        code = self.game.poll() if self.game else None
        if code is not None:
            self.game = None
            if code and not WINDOWS:
                self.problem = f"The game stopped with code {code}"

    def close(self):
        with self.lock:
            self.closed = True
            if WINDOWS and self.ready and not self.manager.error:       # not when another window is open
                self.off()
