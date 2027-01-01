#!/usr/bin/env python3
"""What the window says about a folder that is not the whole game, with made-up folders full of empty files. No game is needed, nothing can be seen.
usage: python3 folder_test.py [--manager FOLDER] [--pictures FOLDER]      (also with a Windows Python; --pictures needs PySide6)"""
import argparse, json, os, shutil, sys, tempfile
here = os.path.dirname(os.path.abspath(__file__)); sys.dont_write_bytecode = True
a = argparse.ArgumentParser(); a.add_argument("--manager", default=os.path.join(here, "..", "manager")); a.add_argument("--pictures"); a = a.parse_args(); sys.path.insert(0, a.manager)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import game_folder as f, game_songs, music_manager, player
player.backend = lambda: type("Nobody", (), dict(players=staticmethod(lambda: []), missing=staticmethod(lambda: [])))
work = tempfile.mkdtemp(); at = lambda *n: os.path.join(work, *n); bad = []; count = 0
TABLES, REST = ("Data/layout.toc", "Patch/layout.toc"), ("eboot.bin", "sce_sys/param.json", "Data/Ps5/one.toc", "Patch/Ps5/one.toc")
json.dump(dict(songs="none.json", volumes=2), open(at("config.json"), "w")); m = music_manager.Manager(at("config.json"))


def ok(good, text):
    global count
    count += 1; print("ok  " if good else "FAILED", text)
    if not good:
        bad.append(text)


def make(name, *files, title="NHL\u00ae 27"):
    for n in files:
        p = at(name, *n.split("/")); os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as x:
            x.write(json.dumps(dict(titleId="PPSA00000", contentVersion="01.000.000", localizedParameters={"en-US": {"titleName": title}}), ensure_ascii=False) if n.endswith("param.json") else "")
    os.makedirs(at(name), exist_ok=True)
    return at(name)


def says(folder):
    m.list_problem = ""; m.read_game(folder)
    return m.list_problem


def case(what, folder, text):
    got = says(folder); ok(got == text, f"{what}: {got}")


packed = make("packed/NHL 27", "eboot.bin", "sce_sys/param.json", "ampr_zstd.index", "ampr_zstd-000.pak", "ampr_emu.index"); [os.makedirs(os.path.join(packed, d)) for d in ("Data", "Patch")]
case("packed", packed, f.PACKED); case("packed, the folder above", at("packed"), f.PACKED); case("packed, Data chosen", os.path.join(packed, "Data"), f.PACKED)
seen = make("seen/NHL 27", "ampr_emu.index", "ampr_zstd.index", *(f"ampr_zstd-{n:03}.pak" for n in range(14)), "eboot.bin", "Engine.Render.Core2.PlatformPs5.prx"); [os.makedirs(os.path.join(seen, d)) for d in ("Data", "fakelib", "Patch", "sce_module", "sce_sys", "Scripts")]
case("packed, as a player's folder looked", seen, f.PACKED)
case("packed, only the pak files", make("paks", "AMPR_ZSTD-000.PAK"), f.PACKED)
case("packed, with its tables beside it", make("mixed", *TABLES, *REST, "ampr_zstd.index"), f.PACKED)
half = make("half/NHL 27", *REST)
case("no layout.toc", half, f.NO_TABLE); case("no layout.toc, the folder above", at("half"), f.NO_TABLE); case("no layout.toc, Patch chosen", os.path.join(half, "Patch"), f.NO_TABLE)
case("only eboot.bin", make("alone", "eboot.bin"), f.NO_TABLE)
faceoff = make("Faceoff", "Faceoff.exe", "builds/one/kyty_emulator.exe", "game_path.txt")
case("Faceoff on Windows", faceoff, f.FACEOFF); case("its builds", os.path.join(faceoff, "builds"), f.FACEOFF)
case("Faceoff on Linux", make("faceoff-linux", "kyty_emulator", "nhl27.env"), f.FACEOFF)
case("an empty folder", make("empty"), f.NOTHING); case("some other folder", make("other", "a.txt", "b/c.txt"), f.NOTHING)
case("another game", make("more/Racing", *REST, title="Racing 5"), f.NOTHING); case("the folder above another game", at("more"), f.NOTHING)
case("two above the game", (make("far/games/NHL 27", *TABLES, *REST), at("far"))[1], f.NOTHING)
case("a package", make("pkg", "game.pkg"), f.PACKAGE); case("a package among other files", make("pkg2", "NHL 27.pkg", "read me.txt"), f.PACKAGE)
case("a zip", make("zip", "game.zip"), f.ARCHIVE); case("a 7z in parts", make("parts", "x.7z.001", "x.7z.002"), f.ARCHIVE); case("a rar among other files", make("rar", "PPSA00000.part1.rar", "a.txt"), f.ARCHIVE)
case("downloads with any zip", make("downloads", "holiday.zip", "letter.txt"), f.NOTHING)
case("a folder that is gone", at("gone"), f.CLOSED)

# no permission
shut = make("shut", *TABLES, *REST)
if os.name != "nt" and os.geteuid():
    for what, places in (("Data and Patch", ("Data", "Patch")), ("the whole folder", ("",)), ("the tables", TABLES)):
        for p in places:
            os.chmod(os.path.join(shut, p), 0)
        case(f"no permission for {what}", shut, f.CLOSED)
        for p in places:
            os.chmod(os.path.join(shut, p), 0o755)
else:           # Windows: as it answers then
    import builtins, unittest.mock as mock
    no = lambda real, inner: lambda p=".", *x, **y: (_ for _ in ()).throw(PermissionError(13, "Access is denied", p)) if str(p).replace("\\", "/").startswith(shut.replace("\\", "/") + inner) else real(p, *x, **y)
    for what, inner in (("Data and Patch", "/"), ("the whole folder", ""), ("the tables", "/Data/layout.toc")):
        with mock.patch("os.listdir", no(os.listdir, inner)), mock.patch("os.scandir", no(os.scandir, inner)), mock.patch("builtins.open", no(open, inner)), mock.patch("os.path.isfile", lambda p, real=os.path.isfile: real(p) and not (inner == "/" and str(p).startswith(shut + os.sep))):
            case(f"no permission for {what} (made up)", shut, f.CLOSED)

# what worked before
whole = os.path.normpath(make("whole/up/NHL 27", *TABLES, *REST)); g = game_songs.find_game
ok(g(whole) == g(at("whole", "up")) == g(os.path.join(whole, "Data")) == g(os.path.join(whole, "Data", "Ps5")) == whole, "the game is found from its folder, the one above it and those in it")
ok(all(len(x) < 100 for k, x in vars(f).items() if k.isupper() and isinstance(x, str)), "every line is short")
n = count

if a.pictures:
    import time, window
    os.makedirs(a.pictures, exist_ok=True); app = window.make_app(); w = window.Window(m); w.show()
    for name, folder in (("1-packed", packed), ("2-incomplete", half), ("3-nothing", at("empty")), ("4-faceoff", faceoff), ("5-package", at("pkg")), ("6-archive", at("zip")), ("7-closed", at("gone"))):
        for wide, tail in ((1240, ""), (1090, "-narrow")):
            says(folder); w.resize(wide, 480); w.refresh(); end = time.time() + .4
            while time.time() < end:
                app.processEvents(); time.sleep(.01)
            fits = w.wrong.height() >= w.wrong.heightForWidth(w.wrong.width()) and w.wrong.text() == m.list_problem
            if not fits: bad.append(name)
            print("ok  " if fits else "FAILED", f"{name}, {wide} wide: the text fits"); w.grab().save(os.path.join(a.pictures, name + tail + ".png"))
shutil.rmtree(work, ignore_errors=True)
print(f"{n} checks, {len(bad)} failed"); sys.stdout.flush(); os._exit(bool(bad))
