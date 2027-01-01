#!/usr/bin/env python3
"""The song list made from the player's own game, the first start without one, and programs that are missing. Nothing can be heard or seen.
usage: python3 song_list_test.py --game GAME_FOLDER [--songs LIST_TO_COMPARE_WITH.json] [--port 27930]
Four parts side by side. The game's folder is only read; about 20 seconds."""
import argparse, json, os, subprocess, sys, tempfile, threading, time
here = os.path.dirname(os.path.abspath(__file__)); manager = os.path.join(here, "..", "manager"); sys.path.insert(0, manager)
a = argparse.ArgumentParser(); a.add_argument("--game", required=True); a.add_argument("--songs"); a.add_argument("--port", type=int, default=27930); a.add_argument("--part", type=int, help=argparse.SUPPRESS); a = a.parse_args()
if not a.part:
    runs = [subprocess.Popen([sys.executable, __file__, "--game", a.game, *(["--songs", a.songs] if a.songs else []), "--port", str(a.port + n), "--part", str(n + 1)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) for n in range(4)]
    lines = [x for r in runs for x in r.communicate()[0].splitlines() if x.startswith(("ok  ", "FAILED", "Traceback")) or "Error" in x]
    bad = sum(not x.startswith("ok  ") for x in lines) + sum(r.returncode != 0 for r in runs); print(*lines, f"{bad} failed", sep="\n"); sys.exit(bad > 0)
os.environ["QT_QPA_PLATFORM"] = "offscreen"
import game_folder, game_songs, standin
from standin import B, Game, ok
threading.excepthook = lambda x: None if x.exc_type in (OSError, SystemExit) else threading.__excepthook__(x)        # the stand-in game after its end
root = game_songs.find_game(a.game); work = tempfile.mkdtemp(); at = lambda *n: os.path.join(work, *n)


def reads(folder):
    try:
        return game_songs.make(folder)[0]
    except game_songs.GameError as e:
        return str(e)


def new_manager(name="config.json", **conf):
    import music_manager, player
    player.backend = lambda: B; B.players = lambda: []
    json.dump(dict(dict(port=a.port, volumes=2), **conf), open(at(name), "w"))
    return music_manager.Manager(at(name), open(at("log.jsonl"), "a"))


if a.part == 1:
    parts = []; info, facts = game_songs.make(root, parts.append); songs = info["songs"]
    ok(len(songs) > 1000 and facts["alike"] == 0 and sum("title" in s for s in songs) > 400 and all(s["keys"] and s["data"] for s in songs if "/goalhorn/" not in s["places"][0]), f"{info['game']}: {len(songs)} songs, {sum('title' in s for s in songs)} with a title, {facts}")
    ok(parts == sorted(parts) and parts[-1] == 1, f"progress from {parts[0]:.0%} to {parts[-1]:.0%}")
    if a.songs:
        known = json.load(open(a.songs)); ok(known["songs"] == songs, "the same list as the one to compare with, song by song")
    import game_files, numpy as np
    pick = songs[::len(songs) // 12]; good = 0
    for s in pick:
        r = subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "wav", "-i", "pipe:0", "-f", "s16le", "-ac", "2", "-"], input=game_files.song(root, s["data"]), capture_output=True).stdout
        x = np.frombuffer(r, "<i2"); good += abs(len(x) / 2 / 48000 - s["seconds"]) < .2 and np.abs(x.astype(int)).max() > 500
    ok(good == len(pick), f"{good} of {len(pick)} songs decode to their length")
elif a.part == 2:
    os.makedirs(at("empty")); os.makedirs(at("games", "nhl")); [os.symlink(os.path.join(root, d), at("games", "nhl", d)) for d in ("Data", "Patch") if os.path.isdir(os.path.join(root, d))]
    f = game_songs.find_game; ok(f(at("empty")) is None and f(at("nothing")) is None and f(at("games")) == f(at("games", "nhl")) == f(at("games", "nhl", "Data")) == at("games", "nhl"), "the folder is found from the one above and from one in it, and not where there is none")
    os.makedirs(at("first")); os.symlink(os.path.join(root, "Data"), at("first", "Data")); x = reads(at("first")); ok(isinstance(x, dict) and len(x["songs"]) > 1000 and x["game"] == "", f"the game without its update: {len(x['songs']) if isinstance(x, dict) else x} songs")
    os.makedirs(at("cut", "Data")); open(at("cut", "Data", "layout.toc"), "wb").write(open(os.path.join(root, "Data", "layout.toc"), "rb").read()[:5000]); x = reads(at("cut")); ok(x == "A part of the game could not be read.", f"a damaged copy: {x}")
    os.makedirs(at("half")); os.makedirs(at("half", "Data")); [os.symlink(os.path.join(root, "Data", n), at("half", "Data", n)) for n in ("layout.toc",)]; x = reads(at("half")); ok(x == "This is not the folder of the game.", f"a copy without its archives: {x}")
elif a.part == 3:
    import window
    m = new_manager(events={"menu": {"source": "player"}}); app = window.make_app(); w = window.Window(m); w.show(); real = m.read_game; m.scan(); m.build()

    def spin(until, sec=40):
        end = time.time() + sec
        while time.time() < end and not until():
            app.processEvents(); time.sleep(.02)
        app.processEvents(); w.refresh()
        return until()
    threading.Thread(target=m.serve, daemon=True).start(); B.playing = True; g = Game(a.port); spin(lambda: m.conn, 5)
    ok(w.wrong.text() == "Song list missing" and not w.choose_game.isHidden() and (len(w.teams) + 1) == 1 and not w.alert.isHidden(), f"first start: {w.wrong.text()!r}, a button {w.choose_game.text()!r}"); w.grab().save(at("missing.png"))
    m.read_game(work); w.refresh(); ok(w.wrong.text() == game_folder.NOTHING and not w.choose_game.isHidden(), f"the wrong folder: {w.wrong.text()!r}")
    seen = set(); w.read_game(root); spin(lambda: (seen.add(w.wrong.text()), m.songs)[1]); spin(lambda: m.reading is None)
    ok(len(seen) > 3 and all(x.startswith(("Reading", "No NHL")) for x in seen if x), f"while it reads: {sorted(seen)[len(seen) // 2]!r}, {len(seen)} steps"); spin(lambda: False, 1.5)
    ok(w.alert.isHidden() and len(w.teams) > 300 and "0" != w.rows["menu"].songs.text().split()[0], f"then: {len(w.teams)} teams, menu {w.rows['menu'].songs.text()!r}, and the line is gone"); w.grab().save(at("there.png"))
    ok(len(g.rules) >= 30, f"the running game has the list too: {len(g.rules)} songs of the menu are the player's"); s = json.load(open(at("songs.json"))); ok(s["root"] == root and s["version"] == game_songs.VERSION and len(s["teams"]) > 300 and len(s["players"]) > 5000, "saved beside the settings")
    s["game"] = "PPSA34063 01.000.000"; json.dump(s, open(at("songs.json"), "w")); m2 = new_manager("second.json", port=a.port + 20); ok(m2.list_problem == "The game was updated", "another version of the game is noticed")
    w2 = window.Window(m2); m, w = m2, w2; w.show(); w.refresh(); first = w.wrong.text(); spin(lambda: m.reading is None and not m.list_problem); ok(first.startswith("Reading") and w.alert.isHidden() and json.load(open(at("songs.json")))["game"] == game_songs.game_version(root), f"and read again by itself: {first!r}")
    s["root"] = at("gone"); json.dump(s, open(at("songs.json"), "w")); m3 = new_manager("third.json"); ok(m3.list_problem == "Game folder not found" and m3.songs, "the game was moved: that is said, the list still works"); g.s.close()
else:
    info = reads(root); json.dump(info, open(at("songs.json"), "w")); horn = [s for s in info["songs"] if "/goalhorn/" in s["places"][0]][7]; menu = [s for s in info["songs"] if "soundtrack_licensed" in s["places"][0]][:3]
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i", "sine=duration=2", at("a.wav")], check=True)
    import music_manager
    m = new_manager(events={"goal-horn": {"source": "song", "path": at("a.wav")}, "menu": {"source": "player"}, "stoppage": {"source": "player"}}, horns={str(horn["id"]): "boston", "99999": "utah"}, off=[menu[0]["places"][0]])
    ok(m.horns.get(horn["places"][0]) == "boston" and str(horn["id"]) not in m.horns, "a horn learned under its number is known by its place now")
    path, os.environ["PATH"] = os.environ["PATH"], at("no programs"); B.missing = lambda: ["pw-record"]
    threading.Thread(target=m.serve, daemon=True).start(); g = Game(a.port); time.sleep(1.5); v = g.start(menu[1]["id"]); h = g.start(horn["id"]); time.sleep(1); g.end(h); g.end(v)
    ok(m.conn is not None and not v["own"] and not h["own"], "without FFmpeg and pw-record the game stays connected and plays its own")
    ok(m.missing == ["FFmpeg", "pw-record"] and m.problems["goal-horn"] == "FFmpeg is missing" and m.problems["stoppage"] == "pw-record is missing", f"both are named: {m.missing}, {m.problems}")
    os.environ["PATH"] = path; B.missing = lambda: []; m.apply(events=dict(m.conf["events"])); time.sleep(1.5); h = g.start(horn["id"]); time.sleep(1); g.end(h); ok(not m.missing and not m.problems and h["own"], "installed meanwhile: works after the next change in the window"); g.s.close()
    code = "import sys, runpy; sys.stdout = sys.stderr = None; sys.path.insert(0, sys.argv[1]); sys.argv = ['x', '--no-window', '--once', '--config', sys.argv[2]]; runpy.run_path(sys.path[0] + '/music_manager.py', run_name='__main__')"
    json.dump(dict(port=a.port + 20, volumes=2), open(at("quiet.json"), "w")); p = subprocess.Popen([sys.executable, "-c", code, manager, at("quiet.json")]); time.sleep(1.5); up = p.poll() is None
    if up:
        q = Game(a.port + 20); time.sleep(.5); q.s.shutdown(2)
    ok(up and p.wait(5) == 0, "started without a console, as with a double click")
print(len(standin.failed), "failed", work if a.part == 3 else "", flush=True); os._exit(bool(standin.failed))
