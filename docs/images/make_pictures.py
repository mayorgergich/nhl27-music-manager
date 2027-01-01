#!/usr/bin/env python3
"""Draws the pictures for the README, invisibly and with made-up songs: no game, no real song list, no real music player.
usage: python3 make_pictures.py [FOLDER]      (default: this folder)"""
import json, os, sys, tempfile, time
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.dont_write_bytecode = True
HERE = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.abspath(sys.argv[1] if len(sys.argv) > 1 else HERE)
sys.path.insert(0, os.path.join(HERE, "..", "..", "manager"))
import faceoff, music_manager, player, window
from events import EVENTS

COUNTS = {"menu": 35, "menu-theme": 34, "bap-menu": 26, "goal-home": 27, "goal-horn": 524, "goal-away": 18, "team-intro": 1, "stoppage": 209, "hype": 13, "organ": 6, "penalty-home": 12, "penalty-away": 32,
          "intermission": 4, "win": 24, "loss": 18, "cup-win": 3, "custom": 265, "bap-scenes": 26, "highlights": 6, "broadcast": 16, "anthem": 25, "festival": 25, "x-factor": 1, "hut": 1}       # songs of the game on each line
TEAMS = ("anaheim boston buffalo calgary carolina chicago colorado columbus dallas detroit edmonton florida la lasvegas minnesota montreal nashville newjersey newyorkislanders newyorkrangers ottawa "
         "philadelphia pittsburgh sanjose seattle stlouis tampabay toronto utah vancouver washington winnipeg").split()
FIRST, SECOND = ("Blue Line", "Cold", "Empty Net", "Fresh", "Last", "Loud", "Overtime", "Second"), ("Lights", "Morning", "Parade", "Shift", "Winter")
BANDS = ("Example Band", "Test Quartet", "Sample Trio", "Demo Orchestra")
songs = []


def song(folder, name, seconds, title=""):
    songs.append(dict(id=len(songs) + 1, places=[f"sound/{'sfx_fb' if 'goalhorn' in folder else 'music_fb'}/{folder}/{name}"], blocks=1, seconds=seconds, layers=1, keys=[], data=["none", 0, 0, 0], **({"title": title} if title else {})))


for event, _, _, folders, _ in EVENTS:
    for n in range(COUNTS.get(event, 0)):
        title = "" if n % 5 == 4 or event == "goal-horn" else f"{FIRST[n % 8]} {SECOND[n // 8 % 5]} - {BANDS[n * 7 % 4]}"
        song(folders[0], f"made_up#{n}", 25 + n * 37 % 60, title)
for team in TEAMS:
    song("be/goalhome", f"x_goalhome_{team}_wave#0", 45); song("be/intro", f"x_intro_{team}_wave#0", 68)

work = tempfile.mkdtemp(); os.chdir(work); os.makedirs("Whistles")
for name in ("Whistles/First Shift.mp3", "Whistles/Long Change.mp3", "Whistles/Power Play.mp3", "My goal horn.wav", "My goal song.mp3"):
    open(name, "w").close()
os.makedirs("Faceoff"); [open("Faceoff/" + name, "w").close() for name in ("kyty_emulator", "nhl27.env")]       # as in Faceoff's folder on Linux; nothing is started
teams = [dict(id=n, key=t, name=t, league="NHL") for n, t in enumerate(sorted(TEAMS, key=window.team_name))]
for league, many in (("PWHL", 12), ("AHL", 32), ("ECHL", 30), ("SHL", 14), ("Liiga", 17), ("DEL", 14), ("OHL", 20)):         # closed in the picture, so their teams need no names
    teams += [dict(id=len(teams) + n, key=str(len(teams) + n), name=f"Team {n + 1}", league=league) for n in range(many)]
json.dump(dict(songs=songs, teams=teams, root=work), open("songs.json", "w")); json.dump(dict(songs="none.json", volumes=2), open("first.json", "w"))
MINE = {"source": "player"}
events = {"menu": MINE, "menu-theme": MINE, "bap-menu": MINE, "team-intro": MINE, "stoppage": MINE, "hype": {**MINE, "share": .5}, "intermission": {"source": "list", "path": work + "/Whistles", "shuffle": True, "volume": .9}, "win": {"source": "song", "path": work + "/My goal song.mp3", "start": 42},
          "highlights": MINE, "organ": {"source": "silent"}, "goal-horn:vancouver": {"source": "song", "path": work + "/My goal horn.wav", "volume": 1.2}, "goal-home:vancouver": {"source": "song", "path": work + "/My goal song.mp3", "start": 42}, "loss:vancouver": {"source": "silent"}}
json.dump(dict(events=events, volumes=2, faceoff=work + "/Faceoff"), open("config.json", "w"))
shown = dict(id="player", name="My player", title="Example Band - Fresh Lights", status="Playing", next=True)
player.backend = lambda: type("Nobody", (), dict(players=staticmethod(lambda: [shown]), missing=staticmethod(lambda: [])))
faceoff.WINDOWS, faceoff.running = False, lambda: False           # the buttons as before a game, also when one runs here
app = window.make_app(); m = music_manager.Manager("config.json")
m.found = {c["path"]: window.find_tracks(c["path"]) for c in events.values() if "path" in c}; m.build()
m.conn, m.playing, m.home = object(), ("stoppage", shown["title"], True), "vancouver"
w = window.Window(m); w.show()


def save(widget, name, wide, high):
    widget.resize(wide, high); end = time.time() + .8
    while time.time() < end:
        app.processEvents(); time.sleep(.01)
    widget.grab().save(os.path.join(OUT, name)); print(name)


w.rows["win"].open.click(); save(w, "window.png", 1240, 1400)
w.show_team("vancouver"); save(w, "team.png", 1240, 900)
names = [s["places"][0] for s in m.in_game("stoppage")]; w.off |= {names[2], names[5], names[6]}; w.browse(w.rows["stoppage:vancouver"]); save(w.browser, "songs.png", 720, 520)
save(window.Window(music_manager.Manager("first.json")), "first.png", 1240, 480)
os._exit(0)
