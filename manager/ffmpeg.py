"""FFmpeg, which reads the player's own files: is it there, and how does it get there?

Windows: a button has winget, Windows' own installer, fetch it. Linux: the button copies the command of the system, because installing needs the password there.
Nothing happens before the click. Without winget, or when it fails, the button opens a download page."""
import glob, os, shutil, subprocess, sys, threading

WINDOWS = sys.platform == "win32"
PACKAGE = "Gyan.FFmpeg"         # the one that the guide names as well
PAGE = "https://www.gyan.dev/ffmpeg/builds/" if WINDOWS else "https://ffmpeg.org/download.html"
BESIDE = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
OFFLINE = {0x8A150008, 0x80072EE7, 0x80072EFD, 0x80072EE2}      # winget: the download failed; Windows: no connection
COMMANDS = {"arch": "sudo pacman -S ffmpeg", "debian": "sudo apt install ffmpeg", "ubuntu": "sudo apt install ffmpeg", "fedora": "sudo dnf install ffmpeg-free",
            "suse": "sudo zypper install ffmpeg", "opensuse": "sudo zypper install ffmpeg"}


def there():
    """Also finds it beside the program and right after winget: Windows tells running programs nothing about a new PATH."""
    if shutil.which("ffmpeg"):
        return True
    if WINDOWS:
        home = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "WinGet")
        for folder in (BESIDE, os.path.join(home, "Links"), *sorted(glob.glob(os.path.join(glob.escape(home), "Packages", PACKAGE + "_*", "*", "bin")), reverse=True)):
            if os.path.isfile(os.path.join(folder, "ffmpeg.exe")):
                os.environ["PATH"] = os.environ.get("PATH", "") + os.pathsep + folder
                return shutil.which("ffmpeg") is not None
    return False


def winget():
    path = os.path.join(os.environ.get("LOCALAPPDATA", ""), "Microsoft", "WindowsApps", "winget.exe")
    return shutil.which("winget") or (path if os.path.lexists(path) else None)


def command(release="/etc/os-release", fixed="/run/ostree-booted"):
    """The command for this Linux, "" if it is not known or the system cannot be changed that way."""
    try:
        with open(release, encoding="utf-8") as f:
            d = {k: v.strip().strip("\"'") for k, _, v in (line.partition("=") for line in f)}
    except OSError:
        return ""
    names = [d.get("ID", ""), *d.get("ID_LIKE", "").split()]
    return "" if os.path.exists(fixed) or "steamos" in names else next((COMMANDS[n] for n in names if n in COMMANDS), "")


class Installer:
    """state: "" | running | done | failed. text: what went wrong."""
    def __init__(self):
        self.state, self.text = "", ""
        self.way = ("winget" if winget() else "page") if WINDOWS else "copy" if command() else "page"

    def start(self):
        if self.state != "running":
            self.state, self.text = "running", ""
            threading.Thread(target=self._run, daemon=True).start()

    def _run(self):
        try:
            code = subprocess.run([winget(), "install", "--id", PACKAGE, "--exact", "--source", "winget", "--silent", "--disable-interactivity",
                                   "--accept-package-agreements", "--accept-source-agreements"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                                  **({"creationflags": 0x08000000} if sys.platform == "win32" else {})).returncode & 0xFFFFFFFF
        except (OSError, TypeError):            # winget is gone, or Windows does not let it run
            code = None
        if there():                             # also when winget says that it was there already
            self.state = "done"
            return
        self.text = ("FFmpeg is installed: close the Music Manager and open it again" if code == 0 else "FFmpeg could not be downloaded: is the Internet there?" if code in OFFLINE
                     else "FFmpeg could not be installed" + (f" (winget {code:08X})" if code is not None else ""))
        self.way = self.way if code == 0 or code in OFFLINE else "page"
        self.state = "failed"
