#!/usr/bin/env python3
"""The song for a goal of the player's own man, with the stand-ins of standin.py: nothing can be heard. Takes about 25 seconds.
usage: python3 my_goal_test.py --songs songs.json"""
import argparse, json, os, subprocess, sys, tempfile, threading, time
import numpy as np
here = os.path.dirname(os.path.abspath(__file__)); a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter); a.add_argument("--songs", required=True); a = a.parse_args()
sys.dont_write_bytecode = True; sys.path.insert(0, os.path.join(here, "..", "manager"))
import music_manager, player, standin
from events import keys_of
from standin import B, Game, ok

S = json.load(open(a.songs))["songs"]; pick = lambda key: next(s["id"] for s in S if keys_of(s["places"])[-1:] == [key])
GOAL = next(s["id"] for s in S if keys_of(s["places"]) == ["goal-home:tampabay", "goal-home"]); player.backend = lambda: B; music_manager.OWN_MAN = 1.5
NAMES = {None: "the game's own", 600: "the team's", 900: "the player's", 0: "nothing"}


def tone(v):
    if not v["own"]:
        return None
    x = np.frombuffer(b"".join(d for _, d in v["heard"][10:60]), "<i2")[::2]; f = np.argmax(np.abs(np.fft.rfft(x))) * 48000 / max(1, len(x)); return round(f / 100) * 100


def world(port, team):
    work = tempfile.mkdtemp(); own = {"my-goal": {"source": "song", "path": work + "/mine.wav"}, **({"goal-home": {"source": "song", "path": work + "/team.wav"}} if team else {})}
    for n, f in (("mine", 900), ("team", 600)):
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i", f"sine=frequency={f}:duration=6", f"{work}/{n}.wav"], check=True)
    json.dump(dict(port=port, songs=os.path.abspath(a.songs), volumes=2, events=own), open(work + "/config.json", "w"))
    m = music_manager.Manager(work + "/config.json", open(work + "/log.jsonl", "a")); m.scan(); threading.Thread(target=m.serve, daemon=True).start(); m.apply(events=own)
    return m, Game(port)


def facts(g, scorer, score, user, teams=(5, 6), locked=-1):
    n = [1, 1, 0, scorer, *teams, *score, -1, -1, 7, 7, user, locked, -1, -1, -1, -1, -1, 8, 8, 8, 8, 8]; g.send(4, *[x & 0xFFFFFFFF for x in n], *[0] * 56)


def goal(g, horn=None):
    h = g.start(pick("goal-horn")); time.sleep(.6); v = g.start(GOAL); time.sleep(1.4); g.end(v); g.end(h); time.sleep(.4); return tone(v)


def one(port, team):
    other = 600 if team else None; w = "" if team else ", without a team goal song"; m, g = world(port, team); time.sleep(1.5); out = []
    def see(want, text): f = goal(g); out.append((f == want, f"{text}{w}: {NAMES.get(f, f)}"))
    see(other, "the game says nothing about the match")
    facts(g, -1, (0, 0), 47); time.sleep(1.8); facts(g, 3, (0, 1), 47); see(other, "Be a Pro, a team-mate scores")
    facts(g, 47, (0, 2), 47); see(900, "the own man scores"); facts(g, 47, (0, 3), 47); see(900, "the own man scores again")
    facts(g, 47, (0, 3), -1); facts(g, 4, (0, 4), 47); see(other, "then a team-mate"); facts(g, 47, (0, 5), -1); see(900, "the own man, already on the bench")
    facts(g, -1, (0, 0), 47, (8, 9)); see(other, "the next match, nobody has scored")
    facts(g, -1, (0, 0), 41); time.sleep(.2); facts(g, 41, (0, 1), 41); see(other, "no Be a Pro: the player has just changed to this man")
    facts(g, -1, (0, 0), -1, (187, 239), 57); facts(g, 57, (0, 1), -1, (187, 239), 57); see(900, "as in the real game: locked to one man, and that one scores")
    facts(g, 47, (0, 2), 47, (187, 239), 57); see(other, "locked to one man, another one scores")
    results.extend(out)


results = []; T = [threading.Thread(target=one, args=x) for x in ((27171, True), (27172, False))]; [t.start() for t in T]; [t.join() for t in T]
ok(len(results) == 20, "all cases were played"); [ok(*r) for r in results]
print("\nall good" if not standin.failed else f"\n{len(standin.failed)} failed"); os._exit(bool(standin.failed))
