#!/usr/bin/env python3
"""The manager with a stand-in game and a stand-in player, both in this program: no sound system, nothing can be heard.
usage: python3 handover_test.py --songs songs.json
Plays what the log of a real evening showed: menu songs that overlap, the way into a match, whistles, and back. In a song of the
stand-in player the pitch rises with time, so the place in the song can be read from what the game got. Takes about a minute."""
import argparse, json, os, sys, tempfile, threading, time
import numpy as np
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "manager"))
import music_manager, player, standin
from events import keys_of
from standin import B, Game, INTRO, LEVEL, look, ok

a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
a.add_argument("--songs", required=True); a.add_argument("--port", type=int, default=27163); a = a.parse_args()
S = json.load(open(a.songs))["songs"]; pick = lambda key, n=0: [s["id"] for s in S if keys_of(s["places"])[-1:] == [key] and len(keys_of(s["places"])) == 1][n]
player.backend = lambda: B
work = tempfile.mkdtemp(); own = {"source": "player"}
json.dump(dict(port=a.port, songs=os.path.abspath(a.songs), events={**{k: own for k in ("menu", "bap-menu", "stoppage")}, "win": {**own, "volume": .5}}, volumes=2), open(work + "/config.json", "w"))
m = music_manager.Manager(work + "/config.json", open(work + "/log.jsonl", "a")); threading.Thread(target=m.serve, daemon=True).start()
g = Game(a.port); time.sleep(3.5)

# menu: the next song starts while the last one still fades out, twice, and with only a second between the last two
v1 = g.start(pick("menu")); time.sleep(4); v2 = g.start(pick("bap-menu")); time.sleep(.6); g.end(v1); time.sleep(4); v3 = g.start(pick("menu", 5)); time.sleep(1); v4 = g.start(pick("menu", 6)); time.sleep(.5); g.end(v2); g.end(v3); time.sleep(3)
ok(all(v["own"] for v in (v1, v2, v3, v4)), f"menu songs that overlap: all from the player {[v['own'] for v in (v1, v2, v3, v4)]}")
jumps = []
for old, new in ((v1, v2), (v2, v3), (v3, v4)):
    n = [x for x in look(new, 0, 1.0) if x[1] is not None]; o = [x for x in look(old) if x[1] is not None and x[0] <= new["t"]]
    jumps.append((round(n[0][0] - new["t"], 2), round(float((n[0][2] - o[-1][2]) - (n[0][0] - o[-1][0])), 2)) if n and o else None)
ok(all(j and j[0] < .15 and abs(j[1]) < .15 for j in jumps), f"and the song goes on in them: (silence, jump) in seconds {jumps}")
ok(not any(x[1] is None for v, end in ((v2, v3["t"]), (v3, v4["t"]), (v4, 1e9)) for x in look(v, .2) if x[0] < end), "without a gap later on")

# into a match: the menu song fades out over the broadcast music
b = g.start(pick("broadcast")); time.sleep(.5); g.end(v4); last = look(v4)[-3][1]; time.sleep(5); g.end(b)
w1 = g.start(pick("stoppage")); time.sleep(4); cut = g.pause(w1); time.sleep(9)
w1["paused"] = False; time.sleep(3); cut2 = g.pause(w1); time.sleep(4); w1["paused"] = False; time.sleep(4); g.end(w1); time.sleep(.3)      # 9 and 4 s of play
w2 = g.start(pick("stoppage", 3)); time.sleep(6); w3 = g.start(pick("stoppage", 4)); time.sleep(.3); g.end(w2); time.sleep(5); g.end(w3); time.sleep(6)
x = g.start(pick("win")); time.sleep(3); v5 = g.start(pick("menu", 8)); time.sleep(.5); g.end(x); time.sleep(2)
m.apply(events={**m.conf["events"], "menu": {**own, "volume": 1.5}}); turned = len(v5["heard"]) / 50; time.sleep(3); g.end(v5)
parts = [look(w1, 0, cut - .1), look(w1, cut, cut2 - cut - .1), look(w1, cut2), look(w2), look(w3), look(x, 0, 2.9)]
songs = [sorted({p[1] for p in q if p[1] is not None}) for q in parts]
ok(all(len(q) == 1 for q in songs) and [last] + [q[0] for q in songs] == list(range(last, last + 7)), f"menu song {last}, then a new song at every whistle and at the win, the first whistle too {songs}")
first = [next((p for p in q if p[1] is not None), (0, None, 99, 0)) for q in parts]; begin = [INTRO.get(q[0], (0,))[0] for q in songs]; ok(all(-.07 < p[2] - b < .5 for p, b in zip(first, begin)), f"each from where its music begins, at {begin} s (without a pause between two songs up to half a second is left out on purpose) {[round(float(p[2]), 2) for p in first]} s")
# The first whistle: song 1 is 11 dB below the one before, so it still passes for a quiet beginning and does not lie ready: up to 80 ms late.
quiet = [round(sum(p[1] is None for p in q) * .08, 1) for q in parts]; ok(quiet[0] <= .1 and quiet[1] == quiet[5] == 0 and quiet[2] < .2 and max(quiet) < 2.5, f"silence at the start only when the next whistle comes at once {quiet} s, at {[[round(i * .08, 2) for i, p in enumerate(q) if p[1] is None][:3] for q in parts]} s, the test itself was late by up to {1000 * g.late:.0f} ms")
level = [[round(float(np.mean([p[3] for p in q if p[1] is not None][i:i + 10])), 1) for i in (0, 12, 24)] for q in parts]
ok(all(abs(y + (7.5 if i < 5 else 13.5)) < 1.5 for i, q in enumerate(level) for y in q), f"all equally loud from the first moment, also after a quiet beginning, songs of {[LEVEL[q[0]] for q in songs]} dB, the win at 50 %: {level}")
y = look(v5, 0, 1.0); ok(v5["own"] and [p[1] for p in y if p[1] is not None][0] == songs[5][0], "back in the menu the song goes on")
y = look(v5, 0); n = int(turned / .08); before, after = [round(float(np.mean([p[3] for p in q])), 1) for q in (y[12:n], y[n + 15:])]
ok(abs(before + 11.8) < 1.5 and abs(after + 8.3) < 1 and max(abs((q[2] - p[2]) - (q[0] - p[0])) for p, q in zip(y[2:], y[3:])) < .1, f"volume turned to 150 % while a song runs: {before} -> {after} dB, the song goes on without a jump")
two = [s["id"] for s in S if len(keys_of(s["places"])) == 2 and any("music_fb/fe/" in p for p in s["places"]) and any("goalhome" in p for p in s["places"])]
q = g.start(two[0]); time.sleep(.5); g.end(q); h = g.start(pick("goal-horn")); time.sleep(.5); q2 = g.start(two[0]); time.sleep(.3); g.end(h); g.end(q2)
ok(len(two) == 2 and q["own"] and not q2["own"], f"{len(two)} goal songs are menu songs too: the player's in the menu, a goal song after the horn")
g.s.close(); time.sleep(.5)
print(len(standin.failed), "failed"); os._exit(bool(standin.failed))
