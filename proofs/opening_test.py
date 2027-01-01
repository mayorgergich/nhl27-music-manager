#!/usr/bin/env python3
"""The song of a team intro begins with the tune that the game plays before it, and goes on in the intro.
usage: python3 opening_test.py --songs songs.json [--manager FOLDER]
Plays the beginning of matches as the logs of 17 games showed them, with the stand-ins of standin.py: nothing can be heard.
Six parts side by side, on six ports from --port on. Takes about 30 seconds. Needs FFmpeg."""
import argparse, json, os, subprocess, sys, tempfile, threading, time, wave
here = os.path.dirname(os.path.abspath(__file__)); a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
a.add_argument("--songs", required=True); a.add_argument("--port", type=int, default=27185); a.add_argument("--manager", default=os.path.join(here, "..", "manager")); a.add_argument("--part", type=int, help=argparse.SUPPRESS); a = a.parse_args()
if not a.part:
    runs = [subprocess.Popen([sys.executable, __file__, "--songs", a.songs, "--manager", a.manager, "--port", str(a.port + n), "--part", str(n + 1)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) for n in range(6)]
    lines = [x for r in runs for x in r.communicate()[0].splitlines() if x.startswith(("ok  ", "FAILED", "Traceback")) or "Error" in x]
    bad = sum(not x.startswith("ok  ") for x in lines) + sum(r.returncode != 0 for r in runs); print(*lines, f"{bad} failed", sep="\n"); sys.exit(bad > 0)
sys.path.insert(0, a.manager)
import numpy as np
import music_manager, player, standin
from events import keys_of
from standin import B, Game, look, music, ok

info = json.load(open(a.songs)); S = info["songs"]; pick = lambda key, n=0: [s["id"] for s in S if keys_of(s["places"]) == [key]][n]
TUNE, TUNE2 = [next(s["id"] for s in S if any("broadcast_intro_" + n in p for p in s["places"])) for n in ("regular", "nemesis")]
TAMPA = next(s["id"] for s in S if keys_of(s["places"]) == ["team-intro:tampabay", "team-intro"]); ALL = pick("team-intro")
number = {t["key"]: t["id"] for t in info.get("teams", [])}
B.load = .8; player.backend = lambda: B; standin.INTRO.clear(); work = tempfile.mkdtemp(); wait = time.sleep


def file(song):
    """An audio file in which the place can be heard, like in the songs of the stand-in player."""
    with wave.open(f"{work}/{song}.wav", "wb") as f:
        f.setnchannels(2); f.setsampwidth(2); f.setframerate(48000); f.writeframes((np.clip(music(song, 0, 48000 * 40), -1, 1) * 32767).astype("<i2").tobytes())
    return {"source": "song", "path": f"{work}/{song}.wav"}


own = [{"team-intro": file(2)}, {"team-intro": file(2), "team-intro:tampabay": file(4), "team-intro:boston": {"source": "game"}}, {"team-intro": {"source": "player"}, "stoppage": {"source": "player"}, "menu": {"source": "player"}},
       {"team-intro": file(2), "broadcast": file(4)}, {"team-intro": file(2), "team-intro:tampabay": file(4)}, {"team-intro": file(2)}][a.part - 1]
json.dump(dict(port=a.port, songs=os.path.abspath(a.songs), events=own, volumes=2), open(work + "/config.json", "w"))
m = music_manager.Manager(work + "/config.json", open(work + "/log.jsonl", "a")); threading.Thread(target=m.serve, daemon=True).start()
g = Game(a.port); wait(3)


def facts(team, kind=1):
    """The match as the game tells it: its home team."""
    g.send(music_manager.FACTS, *[kind, 0, 0, 0xffffffff, number[team], number["boston" if team != "boston" else "utah"], *[0] * 5, 0, 0xffffffff, 0xffffffff, *[0] * 74]); wait(1)


def heard(v):
    """(songs in it, place in the song where it begins, seconds of silence)"""
    q = look(v); n = [p for p in q if p[1] is not None]
    return sorted({p[1] for p in n if sum(x[1] == p[1] for x in n) > 2}), round(float(n[0][2] - (n[0][0] - v["t"])), 1) if n else None, round(sum(p[1] is None for p in q) * .08, 1)


def begin(tune, intro, long=4.0, over=.9, gap=0.0):
    """A match begins: the tune, and the intro just before the end of it, or a while after it."""
    b = g.start(tune); wait(long)
    if gap:
        g.end(b, True); wait(gap); i = g.start(intro)
    else:
        i = g.start(intro); wait(over); g.end(b, True)
    wait(3); g.end(i); wait(.3)
    return b, i


def menu():
    v = g.start(pick("menu")); wait(1); g.end(v); wait(.5)


level = lambda v: float(np.mean([p[3] for p in look(v) if p[1] is not None]))
if a.part == 1:
    menu(); b, i = begin(TUNE, ALL); x, y = heard(b), heard(i)
    ok(x[0] == [2] and abs(x[1]) < .2 and x[2] == 0, f"a file for the intro: it begins with the tune before it {x}"); ok(y[0] == [2] and abs(y[1] - 4) < .25 and y[2] <= .1, f"and goes on in the intro {y}")
    d = level(i) - level(b); ok(2 < d < 6, f"each as loud as its own line: the intro {d:.1f} dB above the tune")
    menu(); b, i = begin(TUNE2, TAMPA, 3, gap=1.5); x, y = heard(b), heard(i)
    ok(x[0] == y[0] == [2] and abs(x[1]) < .2 and abs(y[1] - 3) < .25 and y[2] <= .1, f"the next match begins with its beginning {x}; the tune is over before the intro: the song goes on there {y}")
    menu(); b = g.start(TUNE); wait(2); g.end(b, True); wait(.5); menu(); b, i = begin(TUNE, ALL, 2); x, y = heard(b), heard(i)
    ok(abs(x[1]) < .2 and abs(y[1] - 2) < .25, f"a match that was left before the intro: the next one has the beginning again {x} {y}")
    i = g.start(ALL); wait(1.5); g.end(i); y = heard(i); ok(y[0] == [2] and abs(y[1]) < .2, f"an intro without the tune: from the beginning {y}")
elif a.part == 2:
    facts("tampabay"); b, i = begin(TUNE, TAMPA); x, y = heard(b), heard(i); ok(x[0] == y[0] == [4] and abs(x[1]) < .2 and abs(y[1] - 4) < .25, f"a team with an intro of its own: its song from the tune on {x} {y}")
    facts("tampabay", 17); menu(); facts("boston"); b = g.start(TUNE); wait(.5); g.end(b); ok(not b["own"], "a team that keeps the game's own intro: the tune is the game's own too")
    facts("boston", 17); menu(); facts("utah"); b, i = begin(TUNE, pick("team-intro"), 3); x, y = heard(b), heard(i); ok(x[0] == y[0] == [2] and abs(y[1] - 3) < .25, f"every other team: the song for all teams {x} {y}")
elif a.part == 3:
    v = g.start(pick("menu")); wait(2.5); b = g.start(TUNE); wait(.03); s = g.start(pick("stoppage")); wait(.4); g.end(v); wait(4.5); i = g.start(ALL); wait(.9); g.end(b, True); wait(2); g.end(i); g.end(s); wait(.3); x, y = heard(b), heard(i)
    ok(x[0] and y[0] == x[0][-1:] and y[2] <= .1, f"the music player: a new song in the tune {x}, and the same one in the intro {y}")
elif a.part == 4:
    b, i = begin(TUNE, ALL); x, y = heard(b), heard(i); ok(x[0] == [4] and y[0] == [2] and abs(y[1]) < .2, f"a setting for Broadcast counts for the tune {x}, and the intro begins with its own song {y}")
    m.apply(events={"team-intro": {"source": "silent"}}); wait(1); b = g.start(TUNE); wait(.5); g.end(b); ok(not b["own"] and not b["silent"], "a silent intro leaves the tune alone")
    m.apply(events={"team-intro": file(3)}); wait(1); menu(); b, i = begin(TUNE, ALL); x, y = heard(b), heard(i); ok(x[0] == y[0] == [3] and abs(y[1] - 4) < .25, f"a new setting in the middle of it all {x} {y}")
    m.apply(events={"team-intro": {**file(3), "volume": .5}}); wait(1); menu(); b2, i2 = begin(TUNE, ALL); d = [round(level(p) - level(q), 1) for p, q in ((b, b2), (i, i2))]; ok(min(d) > 4, f"the volume of the intro counts in both: {d} dB lower")
    m.apply(events={}); wait(1); b = g.start(TUNE); wait(.5); g.end(b); ok(not b["own"], "without a setting the tune is the game's own")
elif a.part == 6:
    def freeze(v, sec):
        """The whole game stands still: it asks for no sound."""
        g.pause(v); wait(sec); v["paused"] = False
    b = g.start(TUNE); wait(2); freeze(b, 3.2); wait(2); i = g.start(ALL); wait(.9); g.end(b, True); wait(2); freeze(i, 3.5); wait(3); g.end(i); wait(.3)
    q = [p for v in (b, i) for p in look(v) if p[1] is not None]; back = [round(float(x[2] - y[2]), 1) for x, y in zip(q, q[1:]) if y[2] < x[2] - .3 and y[0] > x[0]]
    ok(heard(b)[0] == heard(i)[0] == [2] and q[-1][2] > 8 and not back[1:] and max(back, default=0) < 1.2, f"the game freezes for three seconds in the tune and in the intro: the song goes on to {q[-1][2]:.1f} s, steps back {back}")
elif a.part == 5:
    b = g.start(TUNE); wait(2); i = g.start(TAMPA); wait(2); g.end(b); g.end(i); wait(.3); y = heard(i); ok(not b["own"] and y[0] == [4] and abs(y[1]) < .2, f"the game does not say who is at home, and a team has its own intro: the tune stays the game's own, the intro is right {y}")
print("late", round(g.late, 2)); g.s.close(); wait(.3)
print(len(standin.failed), "failed"); os._exit(bool(standin.failed))
