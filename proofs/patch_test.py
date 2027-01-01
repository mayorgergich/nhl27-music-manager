#!/usr/bin/env python3
"""The patch file and the way into Faceoff, with made-up games and a made-up Faceoff for Windows and Linux. No emulator is started.
usage: python3 patch_test.py --work EMPTY_FOLDER [--game GAME_FOLDER]     with a real game: also the seven places of NHL 27 01.003.001"""
import argparse, json, os, random, struct, subprocess, sys, time

HERE = os.path.dirname(os.path.abspath(__file__)); sys.dont_write_bytecode = True
sys.path[:0] = [os.path.join(HERE, "..", "manager"), os.path.join(HERE, "..", "hook")]
import faceoff, game_patch, music_manager
from game_patch import CALLS, GAME, IMPORTS, PatchError

p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); p.add_argument("--work", required=True); p.add_argument("--game"); a = p.parse_args()
work = os.path.abspath(a.work); os.makedirs(work, exist_ok=True); failed = 0
OURS = json.load(open(os.path.join(HERE, "..", "manager", "game_code.json")))


def ok(good, text):
    global failed
    failed += not good; print("ok    " if good else "FAILED", text)


def refused(f, *args):
    try:
        f(*args)
    except PatchError as e:
        return str(e)
    return "accepted"


def fake_game(name, version="01.009.000", container=True, popup=True, leave_out=None, twice=False, seed=1):
    """A small program with the same kind of parts as the game's, but all in other places."""
    root = os.path.join(work, name); os.makedirs(root + "/sce_sys", exist_ok=True); rnd = random.Random(seed)
    json.dump(dict(titleId="PPSA34063", contentVersion=version), open(root + "/sce_sys/param.json", "w"))
    code, DATA = bytearray(b"\x90" * 0x30000), 0x40000
    names = [(n, i) for n, i in IMPORTS if n != leave_out] + [("other", "AAAAAAAAAA" + c) for c in "abcdefgh"]; rnd.shuffle(names)
    texts, symbols, table, where = bytearray(b"\0"), bytearray(24), bytearray(), {}
    for k, (n, nid) in enumerate(names):
        slot = DATA + 0x8000 + 8 * k; where[n] = slot; symbols += struct.pack("<IIQQ", len(texts), 0, 0, 0); texts += nid.encode() + b"#A#B\0"; table += struct.pack("<QQq", slot, (k + 1) << 32 | 7, 0)
        at = 0x20000 + 16 * k; code[at:at + 6] = b"\xff\x25" + struct.pack("<i", slot - at - 6); where[n + " jump"] = at
    if twice:
        at = 0x21000; code[at:at + 6] = b"\xff\x25" + struct.pack("<i", where[IMPORTS[3][0]] - at - 6)
    if popup:
        code[0x5000:0x5000 + 17] = bytes.fromhex("8b435485c07e113b43680f851122000000"); code[0x5400:0x5400 + 28] = bytes.fromhex("8b7354488b5358488b4b604889dfe8") + struct.pack("<i", 0x7000 - 0x5413) + bytes.fromhex("8b4354894368e91122")
    data = bytearray(0x9000); data[0x100:0x100 + len(texts)] = texts; data[0x1000:0x1000 + len(symbols)] = symbols; data[0x2000:0x2000 + len(table)] = table
    tags = [(5, DATA + 0x100), (6, DATA + 0x1000), (0x17, DATA + 0x2000), (2, len(table)), (0, 0)]; dynamic = b"".join(struct.pack("<2Q", *t) for t in tags); data[0x3000:0x3000 + len(dynamic)] = dynamic
    parts = [(1, 1, 0x4000, 0, len(code)), (1, 6, 0x40000, DATA, len(data)), (2, 6, 0x43000, DATA + 0x3000, len(dynamic))]
    elf = bytearray(b"\x7fELF" + bytes(60)); struct.pack_into("<Q", elf, 32, 64); struct.pack_into("<H", elf, 56, 3)
    for kind, flags, at, address, size in parts:
        elf += struct.pack("<2I6Q", kind, flags, at, address, address, size, size, 0x4000)
    if container:                               # in its container the parts lie elsewhere than the ELF header says
        head = b"\x54\x14\xf5\xee" + bytes(20) + struct.pack("<H", 3) + bytes(6); start = 0x1000
        head += struct.pack("<4Q", 0x110004, 0x800, 16, 16) + struct.pack("<4Q", 0x2804, start, len(code), len(code)) + struct.pack("<4Q", 0x102804, start + len(code), len(data), len(data)) + elf
        out = head + bytes(start - len(head)) + code + data
    else:
        out = elf + bytes(0x4000 - len(elf)) + code + bytes(0x40000 - 0x4000 - len(code)) + data
    open(root + "/eboot.bin", "wb").write(out); return root, where


def target(m):
    return int(m["offset"], 16) + 5 + struct.unpack("<i", bytes.fromhex(m["on"])[1:5])[0] - (OURS["address"] - GAME)


print("--- the patch file")
for kind in (True, False):
    root, where = fake_game(f"other-{kind}", container=kind, seed=2 + kind); d = game_patch.make(root, 4711); m = d["mods"][0]["memory"]; code = bytearray()
    for x in m[7:]:
        code[int(x["offset"], 16) - (OURS["address"] - GAME):] = bytes.fromhex(x["on"]) if len(x["on"]) > 2 else b""
        if len(x["on"]) == 2:
            break
    slots = struct.unpack_from("<15Q", code, OURS["symbols"]["game_imports"])
    ok([int(x["offset"], 16) for x in m[:7]] == [where[n + " jump"] for n, _ in IMPORTS[:5]] + [0x5000, 0x540E] and [target(x) for x in m[:7]] == [OURS["symbols"][n] for n in [*CALLS, "popup_check", "popup_show"]],
       f"another version of the game{' in its container' if kind else ''}: all seven places are found and lead to our code")
    ok(slots == tuple(GAME + where[n] for n, _ in IMPORTS) and struct.unpack_from("<Q", code, OURS["symbols"]["popup_original"])[0] == GAME + 0x7000 and struct.unpack_from("<H", code, OURS["symbols"]["music_port"])[0] == 4711,
       "our code knows the game's 15 functions, the pop-up and the port")
ok((d["id"], d["version"], d["process"], d["popup"]) == ("PPSA34063", "01.009.000", "eboot.bin", True) and all(len(x["off"]) == len(x["on"]) for x in m), "title and version are the game's")
pages = {int(x["offset"], 16) // 0x4000 for x in m[7:]}; ok(pages == set(range(0x60000000 // 0x4000, (0x60000000 + OURS["memory"] - 1) // 0x4000 + 1)), f"every page of our memory is asked for ({len(pages)})")
d = game_patch.make(fake_game("no-popup", popup=False)[0], 1); ok(not d["popup"] and len([x for x in d["mods"][0]["memory"] if set(x["off"]) != {"0"}]) == 5, "without the pop-up's places: music yes, the pop-up keeps the game's text")
SORRY, BROKEN = "This version of NHL 27 is not supported yet", "eboot.bin cannot be read"
ok(refused(game_patch.make, fake_game("less", leave_out="sceNetSend")[0], 1) == SORRY and refused(game_patch.make, fake_game("twice", twice=True)[0], 1) == SORRY, "a function is missing or not clear: refused, no guess")
root, _ = fake_game("broken"); whole = open(root + "/eboot.bin", "rb").read(); said = []
for part in (b"", b"x" * 5000, whole[:0x90], whole[:0x9000], whole[:-0x8000]):
    open(root + "/eboot.bin", "wb").write(part); said.append(refused(game_patch.make, root, 1))
ok(set(said) <= {SORRY, BROKEN}, f"a damaged program is refused {said}")
root, _ = fake_game("game"); path = work + "/one.json"; game_patch.update(root, path, 1); first = os.stat(path).st_mtime_ns; time.sleep(.02)
same = game_patch.update(root, path, 1) and os.stat(path).st_mtime_ns == first; game_patch.update(root, path, 2); port = os.stat(path).st_mtime_ns != first
fake_game("game", version="01.010.000"); game_patch.update(root, path, 2); new = json.load(open(path))["version"]; open(path, "w").write("{"); game_patch.update(root, path, 2)
ok(same and port and new == "01.010.000" and json.load(open(path))["mods"], "it is made again only for a new game version, another port, or when it is damaged")
if a.game:
    import hashlib
    t = time.monotonic(); d = game_patch.make(a.game, 27127); t = time.monotonic() - t; at = [x["offset"] for x in d["mods"][0]["memory"][:7]]
    if d["version"] == "01.003.001":
        ok(hashlib.sha256(" ".join(at).encode()).hexdigest() == "3053b7a4e71f5feb2fc2e10e8aa1e213ed1b863323e969812efc73f958cfd5bf", f"the real game: the places that worked in the game ({t:.1f} s)")
        f = game_patch.places(a.game + "/eboot.bin")["facts"]
        ok(f and len(d["mods"][0]["memory"][7]["on"]) == 10 and d["mods"][0]["memory"][7]["offset"] == "34f90ea" and f["entries"][game_patch.FACTS.index("Game_LastScorerPlayerIndex")] == 0x1278, "the real game: the tables with the teams, the arena and the scorer")
try:
    import build
    made = build.build(); ok(made == OURS, f"game_code.json is hook/music.c, compiled ({len(OURS['code']) // 2} bytes)")
except (OSError, subprocess.CalledProcessError):
    print("       clang is not here: game_code.json was not compared with its source")


def manager(name, root, **conf):
    folder = os.path.join(work, name); os.makedirs(folder, exist_ok=True)
    json.dump(dict(port=4712, songs="songs.json", events={}, volumes=2, **conf), open(folder + "/config.json", "w")); json.dump(dict(version=2, songs=[], root=root), open(folder + "/songs.json", "w"))
    return music_manager.Manager(folder + "/config.json")


print("--- Windows")
faceoff.WINDOWS = True; W = os.path.join(work, "Spiele für mich", "Faceoff"); root, _ = fake_game("wgame")
for b in ("rc9", "rc21"):
    os.makedirs(f"{W}/builds/{b}", exist_ok=True); open(f"{W}/builds/{b}/kyty_emulator.exe", "w").close(); json.dump(dict(version=1, emu=dict(env=dict(A="1"), extra_args="--redzone")), open(f"{W}/builds/{b}/cfgGlobal.json", "w"))
open(W + "/Faceoff.exe", "w").close(); open(W + "/game_path.txt", "w", encoding="utf-8-sig").write(root + "\n"); json.dump(dict(build="rc21"), open(W + "/faceoff.json", "w"))
cfg = lambda b="rc21": f"{W}/builds/{b}/cfgPPSA34063.json"; patch = f"{W}/nhl27-music.json"; option = f'--game-patch "{patch}"'
m = manager("wm", "/nowhere"); f = m.faceoff; f.check(); none = not f.ready and not f.problem; bad = f.choose(work) or f.problem; good = f.choose(W + "/builds/rc21")
ok(none and bad == "No Faceoff in this folder" and good and f.folder == W and json.load(open(m.path))["faceoff"] == W, "Faceoff's folder is asked for once; a folder in it is right too")
raw = open(cfg(), "rb").read(); d = json.loads(raw)
ok(d == dict(version=1, emu=dict(env={}, extra_args=option)) and raw.isascii() and json.load(open(patch))["version"] == "01.009.000", "the settings file has the option for the patch file, made from the game that Faceoff starts; readable for PowerShell")
stamp = os.stat(cfg()).st_mtime_ns; f.check(); json.dump(dict(build="rc9"), open(W + "/faceoff.json", "w")); same = os.stat(cfg()).st_mtime_ns == stamp; f.check()
ok(same and os.path.exists(cfg("rc9")) and not os.path.exists(cfg()), "after an update of Faceoff the option moves to the new build")
f.set_on(False); off = not os.path.exists(cfg("rc9")); f.set_on(True); on = os.path.exists(cfg("rc9")); f.close(); f.check(); ok(off and on and not os.path.exists(cfg("rc9")), "switch off, or the Music Manager closed: Faceoff is as it was")
own = dict(version=1, emu=dict(env=dict(B="2"), fullscreen_enabled=True)); json.dump(own, open(cfg("rc9"), "w")); m = manager("wm", "/nowhere", faceoff=W); m.faceoff.check(); d = json.load(open(cfg("rc9"))); m.faceoff.close()
ok(d["emu"] == dict(env=dict(B="2"), fullscreen_enabled=True, extra_args=option) and json.load(open(cfg("rc9"))) == own, "settings that the player made for this game stay")
own["emu"]["extra_args"] = "--show-fps"; json.dump(own, open(cfg("rc9"), "w")); m = manager("wm", "/nowhere", faceoff=W); m.faceoff.check(); d = json.load(open(cfg("rc9"))); m.faceoff.close()
ok(d["emu"]["extra_args"] == "--show-fps " + option and json.load(open(cfg("rc9"))) == own, "options of their own stay too")
own["emu"]["extra_args"] = "--game-patch C:/other.json"; json.dump(own, open(cfg("rc9"), "w")); m = manager("wm", "/nowhere", faceoff=W); m.faceoff.check(); ok(m.faceoff.problem == "Faceoff loads another patch file" and json.load(open(cfg("rc9"))) == own, "another patch file is not replaced, the window says it")
os.remove(cfg("rc9")); g = f"{W}/builds/rc9/cfgGlobal.json"; d = json.load(open(g)); d["emu"]["extra_args"] = "--game-patch x.json"; json.dump(d, open(g, "w")); m.faceoff.check()
ok(m.faceoff.problem == "Faceoff loads another patch file" and not os.path.exists(cfg("rc9")), "the same when it is in Faceoff's settings for all games"); d["emu"]["extra_args"] = "--redzone"; json.dump(d, open(g, "w"))
m.faceoff.check(); fine = not m.faceoff.problem and os.path.exists(cfg("rc9")); fake_game("wgame", version="02.000.000", leave_out="sceNetSend"); m.faceoff.check()
ok(fine and m.faceoff.problem == SORRY and not os.path.exists(cfg("rc9")), "the game was updated to a version that does not fit: the option is taken out, so that the game starts")
fake_game("wgame"); m.faceoff.check(); left = os.path.exists(cfg("rc9")); m = manager("wm", "/nowhere", faceoff=W, own_music=False); m.faceoff.check(); ok(left and not os.path.exists(cfg("rc9")), "what a crash left behind is taken out at the next start")
open(cfg("rc9"), "w").write("{broken"); m = manager("wm", "/nowhere", faceoff=W); m.faceoff.check(); ok(m.faceoff.problem == "Faceoff's settings cannot be changed" and open(cfg("rc9")).read() == "{broken", "a settings file that cannot be read is left alone")
m = manager("wm", "/nowhere", faceoff=work + "/gone"); m.faceoff.check(); m.faceoff.close(); ok(m.faceoff.problem == "Faceoff not found", "Faceoff's folder is gone: the window says it")

print("--- Linux")
faceoff.WINDOWS = False; L = os.path.join(work, "Face off"); os.makedirs(L, exist_ok=True); root, _ = fake_game("l game"); faceoff.running = lambda: False
open(L + "/kyty_emulator", "w").write('#!/bin/sh\necho "$PWD"\nfor x in "$@"; do echo "[$x]"; done\necho "A=$A B=$B C=$C"\nsleep ${S:-0}\nexit ${E:-0}\n'); os.chmod(L + "/kyty_emulator", 0o755)
open(L + "/nhl27.env", "w").write("# comment\nA=1\nB=two words\nlower=no\n"); open(L + "/my.env", "w").write("A=5\r\nSCREEN=2560x1440\r\nC=x=y\r\n")
m = manager("lm", root, faceoff=L); f = m.faceoff; log = lambda name="play_log.txt": open(f"{L}/{name}").read().splitlines()


def play():
    started = f.start(); f.game and f.game.wait(10); f.ended(); return started


good = play(); want = [L, "[--game]", f"[{root}]", "[--screen-width]", "[2560]", "[--screen-height]", "[1440]"]
ok(good and log() == want + ["[--game-patch]", f"[{m.base}/nhl27-music.json]", "A=5 B=two words C=x=y"], "the game starts with the settings of Faceoff's own script and the patch file")
f.set_on(False); play(); ok(log() == want + ["A=5 B=two words C=x=y"] and "[--game-patch]" in log("play_log_previous.txt"), "switch off: without the patch file. The log before this one is kept"); f.set_on(True)
open(L + "/my.env", "a").write("S=1\nE=7\n"); f.start(); second = f.start(); f.game.wait(10); f.ended(); ok(second is False and f.problem == "The game stopped with code 7", "one game at a time; a game that stops with an error is said")
faceoff.running = lambda: True; ok(f.start() is False and f.busy(), "a game that was started elsewhere counts too"); faceoff.running = lambda: False
f.command = ["sh", "-c", 'echo "patch: $1"', "x", "{patch}"]; f.start(); f.game.wait(10); ok(open(m.base + "/game-start.txt").read() == f"patch: {m.base}/nhl27-music.json\n", "--start: another way to start the game gets the patch file"); f.command = []
fake_game("l game", leave_out="sceNetSend"); os.remove(L + "/play_log.txt"); no = f.start(); ok(no is False and f.problem == SORRY and not os.path.exists(L + "/play_log.txt"), "a version that does not fit: the game is not started, the window says why")
f.set_on(False); open(L + "/my.env", "w").close(); ok(play() and not f.problem and "[--game-patch]" not in log(), "with the switch off it starts all the same")

print("--- the window")
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import player, window
from PySide6.QtWidgets import QFileDialog
player.backend = lambda: None; fake_game("l game"); open(L + "/my.env", "w").write("S=2\n"); app = window.make_app(); m = manager("win", root); w = window.Window(m); w.show(); asked = []


def spin(until, sec=8):
    end = time.monotonic() + sec
    while time.monotonic() < end and not until():
        app.processEvents(); time.sleep(.01)
    return bool(until())


QFileDialog.getExistingDirectory = staticmethod(lambda *x: asked.append(x[1]) or L); f = m.faceoff
before = (w.play.text(), w.play.isEnabled(), w.other.isHidden(), w.own.isChecked()); w.play.click(); off = not w.play.isEnabled(); ran = spin(lambda: f.game is not None)
ok(before == ("Start NHL 27", True, True, True) and len(asked) == 1 and off and ran and f.folder == L, "Start NHL 27: the first time it asks for Faceoff's folder, then the game starts, and the button rests")
rests = not spin(lambda: w.play.isEnabled(), 1.2); again = spin(lambda: w.play.isEnabled()); ok(rests and again and f.game is None and "[--game-patch]" in log() and not w.other.isHidden(), "after the game it can be started again, and the folder can be changed")
w.own.click(); off = spin(lambda: json.load(open(m.path)).get("own_music") is False); open(L + "/my.env", "w").close(); w.play.click(); ok(off and spin(lambda: f.game is None and w.play.isEnabled() and "[--game-patch]" not in log()) and len(asked) == 1, "the switch is kept in the settings and counts from the next start")
w.own.click(); spin(lambda: f.on); fake_game("l game", leave_out="sceNetSend"); w.play.click(); ok(spin(lambda: SORRY in w.wrong.text() and not w.alert.isHidden()), "a version that does not fit is said in the window"); w.close()

# the song list comes while the window is open, on a slow disk
TEAM_PLACES = [f"sound/music_fb/be/{x}_wave#0" for x in ("intro/nhl_music_be_intro_boston", "goalhome/nhl_music_be_goalhome_boston")]
m = manager("slow", root); m.songs, m.keys = [], {}; w = window.Window(m); w.show(); real = music_manager.game_songs.game_version
music_manager.game_songs.game_version = lambda r: (time.sleep(.8), real(r))[1]
json.dump(dict(root=root, game="x", songs=[dict(id=i, places=[p], keys=[], blocks=1, seconds=30, title="", artist="") for i, p in enumerate(TEAM_PLACES)]), open(m.at(m.conf.get("songs", "songs.json")), "w"))
import threading; t = threading.Thread(target=m.load_songs); t.start(); spin(lambda: not t.is_alive()); spin(lambda: False, 1.2); music_manager.game_songs.game_version = real
ok(w.songs is m.songs and len(w.songs) == len(TEAM_PLACES) and len(w.teams) == 1 and w.rows, "a song list that comes slowly: the teams and lines are there afterwards"); w.close()

# a damaged settings file, a second window, and the first start on Windows
open(m.path, "w").write('{"events": {'); m = music_manager.Manager(m.path); ok(m.conf["events"] == {} and os.path.exists(m.path + ".damaged"), "a damaged settings file is put aside, the window opens with new ones")
m.save(); there = open(m.path).read(); m.error = "The manager is already open"; m.conf["player"] = "x"; m.save(); w = window.Window(m); w.show(); spin(lambda: False, .3); ok(open(m.path).read() == there and not w.area.isEnabled() and not w.own.isEnabled(), "a second window changes nothing"); w.close()
faceoff.WINDOWS = True; root, _ = fake_game("wgame"); inside = os.path.join(W, "mods", "Music", "NHL 27 Music Manager", "manager"); os.makedirs(inside, exist_ok=True); was, faceoff.__file__ = faceoff.__file__, os.path.join(inside, "faceoff.py")
m = manager("first", root); m.conf.pop("faceoff", None); m.root, m.list_problem = "", "Song list missing"; m.faceoff = faceoff.Faceoff(m); read = []; m.read_game = read.append; w = window.Window(m); spin(lambda: read, 3)
ok(m.conf["faceoff"] == W and read == [m.faceoff.root()] and read[0], "first start inside Faceoff's folder on Windows: Faceoff and the game are found, nobody is asked"); w.close(); faceoff.__file__, faceoff.WINDOWS = was, False; player.backend = None
print(f"{failed} failed"); sys.exit(bool(failed))
