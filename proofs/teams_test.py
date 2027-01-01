#!/usr/bin/env python3
"""The teams of all leagues: the list from the player's game, and the settings of the team whose arena it is. Nothing can be heard. About 20 seconds.
usage: python3 teams_test.py --game GAME_FOLDER --songs songs.json"""
import argparse, json, os, sys, tempfile, threading, time
import struct
here = os.path.dirname(os.path.abspath(__file__)); a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); a.add_argument("--game", required=True); a.add_argument("--songs", required=True); a = a.parse_args()
sys.dont_write_bytecode = True; sys.path.insert(0, os.path.join(here, "..", "manager"))
import game_songs, music_manager, player, standin
from events import keys_of
from game_archive import Game as Files, GameError, rows
from standin import B, Game, ok

# --- the list
S = json.load(open(a.songs)); own = {}
for k in (k for s in S["songs"] for k in keys_of(s["places"])[:-1]):
    own.setdefault(k.split(":")[1], set()).add(k.split(":")[0])
own = {t for t, e in own.items() if len(e) > 1}
with Files(a.game) as g:
    T = game_songs.teams(g, own); db, meta = (g.read("gamemodes/database/t3db/nhl_game" + e) for e in (".db", "-meta.xml"))
    for what, args in (("no such table", (db, meta, "nothing", ("index",))), ("no such field", (db, meta, "stockleagues", ("nothing",))), ("no database", (b"XX" + db[2:60], meta, "stockleagues", ("name",)))):
        try:
            rows(*args); ok(False, what)
        except GameError:
            ok(True, f"{what}: said plainly")
by = {t["id"]: t for t in T}; leagues = list(dict.fromkeys(t["league"] for t in T)); keys = [t["key"] for t in T]
ok(len(T) > 300 and len(leagues) > 15 and leagues[0] == "NHL", f"{len(T)} teams in {len(leagues)} leagues, the NHL first")
ok(len(set(keys)) == len(keys) and len(by) == len(T), "every team has its own key and number")
nhl = [t for t in T if t["league"] == "NHL"]
ok(len(nhl) == 32 and {t["key"] for t in nhl} == own, "the 32 clubs of the NHL keep the keys that the settings have")
ok([next(t["name"] for t in nhl if t["key"] == k) for k in ("la", "lasvegas", "newyorkislanders", "newyorkrangers", "stlouis")] == ["Los Angeles Kings", "Vegas Golden Knights", "New York Islanders", "New York Rangers", "St. Louis Blues"], "also those whose songs have another name")
ok((by[187]["name"], by[239]["name"]) == ("Skelleftea AIK", "HC Davos"), "187 and 239 are the teams of the match in the log")
ok(all(t["name"] and "TXT_" not in t["league"] for t in T), "all have a name, and no league shows a key of the game")
ok(S.get("teams") == T, "the list of songs has them")

# --- the settings in the arena
player.backend = lambda: B; work = tempfile.mkdtemp(); path = work + "/goal.wav"; PORT = 27173
os.system(f"ffmpeg -nostdin -v error -f lavfi -i sine=frequency=500:duration=6 {path}")
song = lambda key, team=None: next(s["id"] for s in S["songs"] if (k := keys_of(s["places"])) and k[-1] == key and (team is None and len(k) == 1 or f"{key}:{team}" in k))
conf = {k: dict(source="song", path=path) for k in ("goal-home:187", "goal-home:tampabay", "team-intro:187", "goal-horn:187", "goal-home:36")}
json.dump(dict(port=PORT, songs=os.path.abspath(a.songs), volumes=2, events=conf), open(work + "/config.json", "w"))
m = music_manager.Manager(work + "/config.json", open(work + "/log.jsonl", "a")); m.scan(); threading.Thread(target=m.serve, daemon=True).start(); m.apply(events=conf); g = Game(PORT)
GOAL, LA, HORN, INTRO, TAMPA, MENU = song("goal-home"), song("goal-home", "la"), song("goal-horn"), song("team-intro"), song("team-intro", "tampabay"), song("menu")


def facts(home, away, kind=10, started=1):
    n = [kind, started, 0, -1, home, away, 0, 0, -1, -1, 51, 71, -1, -1, -1, -1, -1, -1, -1, 8, 8, 8, 8, 8]; g.send(4, *[x & 0xFFFFFFFF for x in n], *[0] * 56); time.sleep(.3)


def what(s):
    """The setting that decides about a song, and that the game was told a rule for it."""
    e = m.by_song.get(s); return e and e.key


def play(s):
    v = g.start(s); time.sleep(.4); g.end(v); time.sleep(.2); return v["own"]


time.sleep(1); facts(187, 239, 17); ok(m.home is None and what(GOAL) is None, "teams behind a menu are not a match")
facts(187, 239); ok(m.home == "187" and what(GOAL) == "goal-home:187", "before the first song of the match the home team is known: its goal song")
ok((what(INTRO), what(HORN)) == ("team-intro:187", "goal-horn:187"), "its intro and its horn too")
ok(play(INTRO) and m.home == "187", "the intro for clubs without one of their own: the team's file, and the arena stays")
ok(play(HORN) and play(GOAL), "horn and goal song are the team's files")
facts(239, 187); ok(m.home == "239" and what(GOAL) is None and not play(GOAL), "the same two in the other arena: the game's own")
play(MENU); facts(239, 187, 17, 0); ok(m.home is None, "back in the menu: no arena")
facts(36, 37); ok(m.home == "36" and what(GOAL) == "goal-home:36", "a team of the AHL")
facts(next(t["id"] for t in nhl if t["key"] == "tampabay"), 187); ok(m.home == "tampabay" and what(GOAL) == "goal-home:tampabay", "a club of the NHL has its settings under the old key")
play(TAMPA); ok(m.home == "tampabay" and "other-intro" not in open(work + "/log.jsonl").read(), "its own intro says the same")
facts(187, 239); play(TAMPA); ok(m.home == "187" and "other-intro" in open(work + "/log.jsonl").read(), "an intro of another club does not change the arena, and the log tells")
facts(0xFFFF, 1); play(MENU); play(TAMPA); ok(m.home == "tampabay", "a team that is not in the list: the songs tell, as before")
m.no_facts(); play(MENU); play(LA); ok(m.home == "la", "a game that says nothing: the songs tell")
print("\nall good" if not standin.failed else f"\n{len(standin.failed)} failed"); os._exit(bool(standin.failed))
