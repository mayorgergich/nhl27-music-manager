#!/usr/bin/env python3
"""The button beside "FFmpeg is missing", with a stand-in for winget. Nothing is downloaded or installed. About 15 seconds.
usage: python3 ffmpeg_test.py --songs songs.json     (on Windows too)"""
import argparse, json, os, stat, sys, tempfile, time
os.environ["QT_QPA_PLATFORM"] = "offscreen"
here = os.path.dirname(os.path.abspath(__file__)); a = argparse.ArgumentParser(); a.add_argument("--songs", required=True); a = a.parse_args()
sys.dont_write_bytecode = True; sys.path.insert(0, os.path.join(here, "..", "manager"))
import faceoff, ffmpeg, music_manager, player, window
from standin import B, ok
import standin

REAL = sys.platform == "win32"; work = tempfile.mkdtemp(); home = os.path.join(work, "home [1]"); links = os.path.join(home, "Microsoft", "WinGet", "Links"); empty = os.path.join(work, "empty"); said = os.path.join(work, "said.txt")
os.makedirs(links); os.makedirs(empty); os.environ.update(PATH=empty, LOCALAPPDATA=home); ffmpeg.BESIDE = empty
player.backend = lambda: B; B.players = staticmethod(lambda: []); faceoff.running = lambda: False
name = "ffmpeg.exe" if REAL else "ffmpeg"


def stand_in(code, puts=""):
    """A winget that takes a second, writes down what it was asked and "installs" an ffmpeg into the folder `puts`."""
    path = os.path.join(work, "winget.cmd" if REAL else "winget"); new = os.path.join(puts, name)
    with open(path, "w") as f:
        f.write(f'@echo off\necho %* > "{said}"\n' + (f'echo x > "{new}"\n' if puts else "") + f"exit /b {code}\n" if REAL else
                f'#!/bin/sh\n/bin/sleep .6\necho "$@" > "{said}"\n' + (f'echo > "{new}"; /bin/chmod +x "{new}"\n' if puts else "") + f"exit {code}\n")
    os.chmod(path, os.stat(path).st_mode | stat.S_IXUSR); ffmpeg.winget = lambda: path


def spin(s, there=lambda: False):
    end = time.time() + s
    while time.time() < end and not there():
        app.processEvents(); time.sleep(.01)


def fresh(windows=True):
    """A window with a goal horn of the player's own, on a computer without FFmpeg."""
    global w
    os.environ["PATH"] = empty; ffmpeg.WINDOWS = windows
    for folder in (links, empty):
        if os.path.exists(os.path.join(folder, name)):
            os.remove(os.path.join(folder, name))
    w = window.Window(music_manager.Manager(work + "/config.json")); w.manager.scan(); w.manager.build(); w.show(); spin(.7)
    return w


open(work + "/horn.mp3", "wb").write(b"x")
json.dump(dict(port=27179, songs=os.path.abspath(a.songs), volumes=2, events={"goal-horn": {"source": "song", "path": work + "/horn.mp3"}}), open(work + "/config.json", "w"))
app = window.make_app(); opened = []; window.QDesktopServices.openUrl = staticmethod(lambda u: opened.append(u.toString()))
shown = lambda: (w.get.isVisible(), w.get.text())

if not REAL:                                    # Linux: the system's own command
    def os_release(text, fixed="/nowhere"):
        open(work + "/os", "w").write(text); return ffmpeg.command(work + "/os", fixed)
    got = [os_release(t) for t in ('ID=cachyos\nID_LIKE=arch\n', 'ID=ubuntu\nID_LIKE=debian\n', 'ID=linuxmint\nID_LIKE="ubuntu debian"\n', 'ID=fedora\n', 'ID="opensuse-tumbleweed"\nID_LIKE="opensuse suse"\n', 'ID=steamos\nID_LIKE=arch\n', 'ID=other\n')]
    ok([g.split()[1] if g else "" for g in got] == ["pacman", "apt", "apt", "dnf", "zypper", "", ""] and os_release("ID=fedora\n", "/") == "" and ffmpeg.command("/nowhere") == "", f"a command for each system, none where it would not work: {got}")
    keep = ffmpeg.command; ffmpeg.command = lambda: "sudo pacman -S ffmpeg"; fresh(False); one = shown(); w.get.click(); ok(one == (True, "Copy the install command") and app.clipboard().text() == "sudo pacman -S ffmpeg" and w.get.text() == "Copied" and "sudo pacman -S ffmpeg" in w.wrong.text(), f"Linux: the command is copied and shown: {w.wrong.text()}")
    w.grab().save(work + "/linux.png"); ffmpeg.command = lambda: ""; fresh(False); w.get.click(); ok(w.get.text() == "Open the FFmpeg page" and opened == [ffmpeg.PAGE], f"an unknown Linux: {opened}"); opened.clear(); ffmpeg.command = keep

stand_in(0, links); fresh(); ok(shown() == (True, "Install FFmpeg") and w.wrong.text() == "FFmpeg is missing" and not os.path.exists(said), "nothing is installed before the click"); ok("GPL 3" in w.get.toolTip() and "winget" in w.get.toolTip(), "the button says whose program it is and what is accepted"); w.grab().save(work + "/missing.png")
w.get.click(); ok(w.get.text() == "Installing…" and not w.get.isEnabled() and w.wrong.text() == "Installing FFmpeg", "it says that it works"); w.grab().save(work + "/installing.png"); w.installer.start()
if not REAL:
    os.rename(links, links + "-"); os.mkdir(links); real_isfile = os.path.isfile; os.path.isfile = lambda p: real_isfile(p) or p.endswith("ffmpeg.exe") and real_isfile(p[:-4])
spin(6, lambda: not w.get.isVisible()); words = open(said).read().split()
ok(words[:5] == ["install", "--id", "Gyan.FFmpeg", "--exact", "--source"] and "--silent" in words, f"asked of winget: {' '.join(words)}")
ok(not w.get.isVisible() and not w.manager.missing and "goal-horn" in w.manager.events and not w.alert.isVisible(), "there without a restart: the line is gone and the horn is ready")
fresh(); ok(w.get.isVisible(), "gone again for the next test"); stand_in(0, empty); w.get.click(); spin(6, lambda: not w.get.isVisible()); ok(not w.get.isVisible(), "found in the PATH as well")
fresh(); open(os.path.join(empty, name), "w").write("x"); os.chmod(os.path.join(empty, name), 0o755); spin(3, lambda: not w.get.isVisible()); ok(not w.get.isVisible(), "installed by hand while the window is open: noticed")

for code, text, button in ((0, "close the Music Manager and open it again", "Try again"), (0x8A150008, "is the Internet there?", "Try again"), (0x8A150014, "(winget 8A150014)", "Open the FFmpeg page")):
    fresh(); stand_in(0); run = ffmpeg.subprocess.run
    ffmpeg.subprocess.run = lambda *x, **k: type("R", (), {"returncode": code - (1 << 32) if code and not REAL else code})
    w.get.click(); spin(3, lambda: w.installer.state == "failed"); ffmpeg.subprocess.run = run; w.refresh(); ok(text in w.wrong.text() and w.get.text() == button and w.get.isEnabled(), f"{code:08X}: {w.wrong.text()} [{w.get.text()}]")
spin(.3); w.resize(w.minimumSize()); spin(.3); ok(w.get.sizeHint().width() <= w.get.width(), "the longest button fits into the smallest window"); w.grab().save(work + "/failed.png"); w.get.click(); ok(opened == [ffmpeg.PAGE], f"then the page: {opened}"); opened.clear()
ffmpeg.winget = lambda: None; fresh(); w.get.click(); ok(w.get.text() == "Open the FFmpeg page" and opened == [ffmpeg.PAGE], "Windows without winget: the page")
fresh(); w.manager.conf["events"] = {}; w.manager.build(); w.refresh(); ok(not w.get.isVisible(), "no files of your own: no button")
pack = os.path.join(home, "Microsoft", "WinGet", "Packages", "Gyan.FFmpeg_Microsoft.Winget.Source_8wekyb3d8bbwe", "ffmpeg-9.1-full_build", "bin"); os.makedirs(pack); open(os.path.join(pack, name), "w").write("x"); os.chmod(os.path.join(pack, name), 0o755); os.environ["PATH"] = empty; ok(ffmpeg.there() and pack in os.environ["PATH"], "a winget that made no links: found in its folder, also with brackets in the path")
print("pictures", work); print(len(standin.failed), "failed"); sys.stdout.flush(); os._exit(bool(standin.failed))
