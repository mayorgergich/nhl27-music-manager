#!/usr/bin/env python3
"""Goal songs for single players: the list, who scored, and the page in the window, with a stand-in game. Nothing can be heard. About 30 seconds.
usage: python3 players_test.py --songs songs.json"""
import argparse, json, os, sys, tempfile, threading, time
import numpy as np
os.environ["QT_QPA_PLATFORM"] = "offscreen"
here = os.path.dirname(os.path.abspath(__file__)); a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); a.add_argument("--songs", required=True); a = a.parse_args()
sys.dont_write_bytecode = True; sys.path.insert(0, os.path.join(here, "..", "manager"))
from PySide6.QtWidgets import QLabel
import faceoff, music_manager, player, standin, window
from events import keys_of, label
from music_manager import name_code
from standin import B, Game, ok

S = json.load(open(a.songs)); men = dict(S["players"])
ok(len(men) > 5000 and len(men) == len(S["players"]), f"{len(men)} players in the list, every name once")
ok((name_code("Johnsson"), name_code("Nordstrom"), name_code("Skellefte\u00e5 AIK")) == (0xA8F621A3, 0x11386F23, 0xC7675F79), "the codes that a real match had")
ok(men.get("Connor McDavid") == "Edmonton Oilers" and "Skelleftea AIK" in men.get("Andreas Johnsson", ""), "names and teams fit")

player.backend = lambda: B; faceoff.running = lambda: False; work = tempfile.mkdtemp(); PORT = 27174
for n, f in (("one", 900), ("two", 700), ("home", 600), ("mine", 400)):
    os.system(f"ffmpeg -nostdin -v error -f lavfi -i sine=frequency={f}:duration=6 {work}/{n}.wav")
song = lambda n: dict(source="song", path=f"{work}/{n}.wav")
find = lambda key: next(s["id"] for s in S["songs"] if keys_of(s["places"]) == [key]); HOME, AWAY = find("goal-home"), find("goal-away")
conf = {"goal-home": song("home"), "my-goal": song("mine"), "player-goal:Erik Karlsson": song("one"), "player-goal:James van Riemsdyk": song("two"), "player-goal:Linus Karlsson": dict(source="game"), "player-goal:Gel\u00f6scht Name": song("one")}
json.dump(dict(port=PORT, songs=os.path.abspath(a.songs), volumes=2, events=conf), open(work + "/config.json", "w"))
B.players = staticmethod(lambda: [])
m = music_manager.Manager(work + "/config.json", open(work + "/log.jsonl", "a")); m.scan(); threading.Thread(target=m.serve, daemon=True).start(); m.apply(events=conf); g = Game(PORT); time.sleep(1.2)


def facts(scorer, first, last, score, locked=-1, old=False):
    n = [10, 1, 0, scorer, 5, 6, *score, -1, -1, 51, 71, locked, locked, 2640, -1, -1, -1, -1, 4, 4, 4, 4, 4]; word = lambda code: [code] + [0] * 7
    g.send(4, *[x & 0xFFFFFFFF for x in n], *[0] * 40, *word(name_code(last) if last else 0), *[0] * 8, *([] if old else word(name_code(first) if first else 0)))


def goal(where=None):
    """What is heard: 900, 700, 600, 400 Hz, or None for the game's own."""
    time.sleep(.5); v = g.start(where or HOME); time.sleep(1.3); g.end(v); time.sleep(.3)
    if not v["own"]:
        return None
    x = np.frombuffer(b"".join(d for _, d in v["heard"][10:60]), "<i2")[::2]; return round(np.argmax(np.abs(np.fft.rfft(x))) * 48000 / max(1, len(x)) / 100) * 100


facts(-1, "", "", (0, 0)); ok(goal() == 600, "nobody has scored: the team's song")
facts(3, "Erik", "Karlsson", (1, 0)); ok(goal() == 900, "a player with a song of their own")
facts(3, "Erik", "Karlsson", (2, 0)); ok(goal() == 900, "and the second goal")
facts(4, "William", "Karlsson", (3, 0)); ok(goal() == 600, "the same last name, another player: the team's song")
facts(44, "James", "van Riemsdyk", (3, 1)); ok(goal(AWAY) == 700, "a last name of two words, as a visitor")
facts(5, "Linus", "Karlsson", (4, 1)); ok(goal() is None, "a player who keeps the game's own song")
facts(6, "Gel\u00f6scht", "Name", (5, 1)); ok(goal() == 900, "a name with an accent that is not in the list")
facts(7, "Erik", "Karlsson", (6, 1), 7); ok(goal() == 400, "my own pro comes first")
facts(8, "", "Karlsson", (7, 1), old=True); ok(goal() == 900, "a game that gives no first names: the last name decides")
facts(-1, "", "", (0, 0)); ok(goal() == 600 and m.shooter == "", "a new match")

# --- the page in the window
app = window.make_app(); w = window.Window(m); w.show()


def spin(s):
    end = time.time() + s
    while time.time() < end:
        app.processEvents(); time.sleep(.01)


spin(.3); w.show_team(window.PLAYERS); spin(.3); K = "player-goal:"
ok(w.head.text() == "Players" and set(w.rows) == {k for k in conf if k.startswith(K)} and w.back.isHidden() and w.items[window.PLAYERS].text(1) == "4", "the page has a line for each player with a setting")
ok(w.rows[K + "Erik Karlsson"].name.text() == "Erik Karlsson" and label(K + "Erik Karlsson").endswith(": Erik Karlsson") and [w.rows[K + "Erik Karlsson"].source.itemData(i) for i in range(4)] == ["game", "song", "list", "silent"], "with their name, and files only")
w.add.setText("lafreniere"); w.names.setCompletionPrefix("lafreniere"); found = [w.names.pathFromIndex(w.names.completionModel().index(i, 0)) for i in range(w.names.completionCount())]
ok("Alexis Lafreni\u00e8re" in found, f"found without the accent: {found}")
asked = []; w.ask_song = lambda title, path: asked.append(title) or (f"{work}/two.wav" if len(asked) > 1 else "")
w.add_man("connor mcdavid"); spin(.2); ok(asked and len(w.rows) == 4, "no file chosen: nothing is added")
w.add_man("connor mcdavid"); spin(1); ok(K + "Connor McDavid" in w.rows and m.conf["events"][K + "Connor McDavid"]["path"].endswith("two.wav"), "typed in small letters: added with the right name, and saved")
w.add_man("Connor"); w.add_man("a:b c"); ok(len(asked) == 2, "one word, or a name that cannot be: nothing happens")
facts(9, "Connor", "McDavid", (1, 0)); time.sleep(.2); ok(goal() == 700, "their song comes in the running match")
w.resize(1180, 620); spin(.3); ok(all(QLabel.text(r.name) == r.team for r in w.rows.values()), "all names can be read"); w.rows[K + "Erik Karlsson"].open.click(); spin(.3); w.grab().save(work + "/players.png"); w.add.setFocus(); w.add.setText("karlsson"); w.names.setCompletionPrefix("karlsson"); w.names.complete(); spin(.3); w.names.popup().grab().save(work + "/found.png"); w.names.popup().hide(); w.add.clear(); print("picture", work + "/players.png")
w.rows[K + "Connor McDavid"].more.click(); spin(1); ok(K + "Connor McDavid" not in w.rows and not w.undo.isHidden() and K + "Connor McDavid" not in m.conf["events"], "removed"); w.undo.click(); spin(1); ok(K + "Connor McDavid" in w.rows and K + "Connor McDavid" in m.conf["events"], "and back")
facts(-1, "", "", (0, 0)); time.sleep(.3); ok(goal() == 600, "nothing is left over from before")
w.show_team("tampabay"); spin(.3); ok(w.head.text() == "Tampa Bay" and not w.back.isHidden(), "a team again"); w.show_team(""); spin(.3); ok(all(not k.startswith(K) for k in w.rows), "no such line under All teams")
print("\nall good" if not standin.failed else f"\n{len(standin.failed)} failed", flush=True); os._exit(bool(standin.failed))
