#!/usr/bin/env python3
"""Several songs of the game at the same time, all with the one music player: stoppage songs back to back, penalty and hype songs over them.
usage: python3 overlap_test.py --songs songs.json [--manager FOLDER]
Plays what the log of a game in Tampa Bay showed, with the stand-ins of standin.py: nothing can be heard. Takes about a minute."""
import argparse, json, os, sys, tempfile, threading, time
import numpy as np
here = os.path.dirname(os.path.abspath(__file__)); a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
a.add_argument("--songs", required=True); a.add_argument("--port", type=int, default=27164); a.add_argument("--manager", default=os.path.join(here, "..", "manager")); a = a.parse_args()
sys.path.insert(0, a.manager)
import music_manager, player, standin
from events import keys_of
from standin import B, Game, look, ok

S = json.load(open(a.songs))["songs"]; pick = lambda key, n=0: [s["id"] for s in S if keys_of(s["places"]) == [key]][n]
B.load = .8; player.backend = lambda: B; standin.INTRO.clear()
work = tempfile.mkdtemp()
json.dump(dict(port=a.port, songs=os.path.abspath(a.songs), events={k: {"source": "player"} for k in ("stoppage", "penalty-home", "penalty-away", "hype")}), open(work + "/config.json", "w"))
m = music_manager.Manager(work + "/config.json", open(work + "/log.jsonl", "a")); threading.Thread(target=m.serve, daemon=True).start()
g = Game(a.port); time.sleep(4)
wait = time.sleep
songs = lambda q: [p[1] for p in q if p[1] is not None]
silent = lambda q: round(sum(p[1] is None for p in q) * .08, 1)


def runs(q):
    """The songs in it, one after the other, without single windows in which two of them meet."""
    out = []
    for x, y in zip(songs(q), songs(q)[1:]):
        if x == y and (not out or out[-1] != x):
            out.append(x)
    return out


# 1: stoppage songs of the game that run to their end, one directly after the other
s1 = g.start(pick("stoppage")); wait(5); g.end(s1, True); wait(.25); s2 = g.start(pick("stoppage", 1)); wait(5)
q1, q2 = look(s1), look(s2); jump = q2[0][2] - q1[-1][2] if q1[-1][1] is not None and q2[0][1] is not None else 9
ok(runs(q1) == runs(q2) and len(runs(q1)) == 1 and silent(q2) == 0 and abs(jump) < .2, f"stoppage songs back to back: the player's song plays on, song {runs(q1)} {runs(q2)}, silence {silent(q2)} s, jump {jump:.2f} s")
# 2: a penalty over it. The stoppage song ends in between and the next one starts
p = g.start(pick("penalty-away")); wait(5); g.end(s2, True); wait(.25); s3 = g.start(pick("stoppage", 2)); wait(6); g.end(p); t = time.monotonic(); wait(6)
q2, qp, q3 = look(s2), look(p), look(s3); before, after = [x for x in q3 if x[0] < t - .1], [x for x in q3 if x[0] > t]; old, new = runs(q2)[0], runs(qp)
ok(len(new) == 1 and new[0] == old + 1 and silent(qp) < 3.3 and all(x[1] is not None for x in qp[45:]), f"penalty: a new song {new} after {old}, {silent(qp)} s until it is there, then to the end without a gap")
ok(not songs(before) and silent(after) < .3 and runs(after) == new, f"the stoppage song below waits, then the song goes on in it {runs(after)}, silence {silent(after)} s")
g.end(s3); wait(5)
# 3: the puck is in play, the stoppage song is paused; a hype song comes, and at the whistle the stoppage song goes on
s4 = g.start(pick("stoppage", 3)); wait(3); n4 = g.pause(s4); wait(6); h = g.start(pick("hype")); wait(4); g.end(h); wait(5); s4["paused"] = False; wait(4)
qh, q4 = look(h), look(s4, n4)
ok(runs(look(s3))[0] < runs(look(s4, 0, n4))[0] < runs(qh)[0] < runs(q4)[0] and silent(qh) < .3 and silent(q4) < .3 and len(runs(qh)) == len(runs(q4)) == 1, f"paused, hype, whistle: a new song each time {runs(look(s4, 0, n4))} {runs(qh)} {runs(q4)}, silence {silent(qh)} and {silent(q4)} s")
# 4: a hype song over a running stoppage song that is longer
h2 = g.start(pick("hype", 1)); wait(6); g.end(h2); t = time.monotonic(); wait(4); q4 = [x for x in look(s4) if x[0] > t]
ok(silent(q4) < .3 and runs(q4) == runs(look(h2)), f"the stoppage song outlives the hype song and gets the sound back {runs(q4)}, silence {silent(q4)} s")
# 5: a song of the game runs to its end and nothing follows: the next whistle has a new song
last = runs(q4)[-1]; g.end(s4, True); wait(6); s5 = g.start(pick("stoppage", 4)); wait(2); q5 = look(s5); ok(runs(q5) == [last + 1] and silent(q5) == 0, f"run to its end, nothing after it: the next whistle has a new song {runs(q5)} after {last}, silence {silent(q5)} s"); g.end(s5)
# 6: a new song over one that the game fades out at once: no longer wait than the player needs. (The pause before it: only then a stock lies ready)
wait(4); s6 = g.start(pick("stoppage", 5)); wait(4); p2 = g.start(pick("penalty-home")); wait(.3); g.end(s6); wait(5); g.end(p2); gap = next(i for i, (_, d) in enumerate(p2["heard"]) if any(d)) / 50
ok(runs(look(s6)) == [last + 2] and gap < 2.2, f"a new song over one that is gone at once: heard after {gap:.2f} s")
# all the time: never two at once, never silence while a song of the game runs
start, ticks = s1["t"], {}
for v in (s1, s2, p, s3, s4, h, h2, s5):
    for when, d in v["heard"]:
        ticks.setdefault(round((when - start) * 50), []).append(np.abs(np.frombuffer(d, "<i2")).max() > 300)
two, none = sum(sum(x) > 1 for x in ticks.values()) / 50, sum(not any(x) for x in ticks.values()) / 50
ok(two < .5 and none < 1.5, f"in {len(ticks) / 50:.0f} s of music: two songs at once {two:.2f} s, silence {none:.2f} s")
g.s.close(); wait(.5)
print(len(standin.failed), "failed"); os._exit(bool(standin.failed))
