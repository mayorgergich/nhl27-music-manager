#!/usr/bin/env python3
"""Moments in which the game plays several songs at once, all with the one music player: the TV highlights, the introduction of a match, a goal.
One song goes through all of it; a match begins with a new one, and that plays until the puck is dropped.
usage: python3 highlights_test.py --songs songs.json [--manager FOLDER]
Plays what the logs of four intermissions, two goals and an introduction showed, with the stand-ins of standin.py: nothing can be heard.
Seven parts side by side, on seven ports from --port on. Takes about 40 seconds."""
import argparse, json, os, subprocess, sys, tempfile, threading, time
here = os.path.dirname(os.path.abspath(__file__)); a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
a.add_argument("--songs", required=True); a.add_argument("--port", type=int, default=27165); a.add_argument("--manager", default=os.path.join(here, "..", "manager")); a.add_argument("--part", type=int, help=argparse.SUPPRESS); a = a.parse_args()
if not a.part:
    runs = [subprocess.Popen([sys.executable, __file__, "--songs", a.songs, "--manager", a.manager, "--port", str(a.port + n), "--part", str(n + 1)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) for n in range(7)]
    lines = [x for r in runs for x in r.communicate()[0].splitlines() if x.startswith(("ok  ", "FAILED", "Traceback")) or "Error" in x]
    bad = sum(not x.startswith("ok  ") for x in lines) + sum(r.returncode != 0 for r in runs); print(*lines, f"{bad} failed", sep="\n"); sys.exit(bad > 0)
sys.path.insert(0, a.manager)
import numpy as np
import music_manager, player, standin
from events import keys_of
from standin import B, Game, look, ok

S = json.load(open(a.songs))["songs"]; pick = lambda key, n=0: [s["id"] for s in S if keys_of(s["places"]) == [key]][n]
place = lambda name: next(s["id"] for s in S if any("broadcast/highlights" in p and name in p for p in s["places"]))
LOOP, ENDING, INTRO = place("regular_highlight_loop"), place("ending_stereo#1"), next(s["id"] for s in S if any("broadcast_intro_regular" in p for p in s["places"]))
HORN = pick("goal-horn"); TAMPA, HOME = [next(s["id"] for s in S if keys_of(s["places"]) == [k + ":tampabay", k]) for k in ("team-intro", "goal-home")]
B.load = .8 if a.part < 4 else 2.0; player.backend = lambda: B; standin.INTRO.clear()
own = {k: {"source": "player"} for k in ("stoppage", "intermission", "hype", "highlights", *(("menu", "team-intro") if a.part > 3 else ()), *(("goal-home",) if a.part == 5 else ("broadcast",) if a.part > 3 else ()))}
work = tempfile.mkdtemp()
if a.part == 4:
    for name, f, sec in (("horn", 600, 1.5), ("goal", 900, 2.5)):
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i", f"sine=frequency={f}:sample_rate=48000:duration={sec}", "-ac", "2", f"{work}/{name}.wav"], check=True)
    own.update({k: {"source": "song", "path": f"{work}/{f}.wav"} for k, f in (("goal-horn:tampabay", "horn"), ("goal-home", "goal"))})
json.dump(dict(port=a.port, songs=os.path.abspath(a.songs), events=own, volumes=2), open(work + "/config.json", "w"))
m = music_manager.Manager(work + "/config.json", open(work + "/log.jsonl", "a")); threading.Thread(target=m.serve, daemon=True).start()
g = Game(a.port); time.sleep(4); wait = time.sleep


def songs(q):
    """The songs in it, one after the other, without single windows in which two of them meet."""
    out, q = [], [p[1] for p in q if p[1] is not None]
    for x, y in zip(q, q[1:]):
        if x == y and (not out or out[-1] != x):
            out.append(x)
    return out


def tone(v):
    """A file in the game: (its pitch, how long it is heard)."""
    x = np.frombuffer(b"".join(d for _, d in v["heard"]), "<i2").reshape(-1, 2)[:, 0].astype(float); n = np.flatnonzero(abs(x) > 300)
    return (0, 0) if not len(n) else (int(round(np.argmax(abs(np.fft.rfft(x[n[0]:n[-1]]))) * 48000 / (n[-1] - n[0]), -1)), round(float(n[-1] - n[0]) / 48000, 1))


def dips(h, v, one):
    """dB of the music in one song of the game, against the horn's begin: before it (or a while after it), while it sounds."""
    level = lambda x, y: round(float(np.mean([p[3] for p in look(v) if p[1] == one and x <= p[0] - h["t"] < y])), 1)
    return level


silent = lambda q: round(sum(p[1] is None for p in q) * .08, 1)
since = lambda v, t: [p for p in look(v) if p[0] >= t]


def seam(old, new):
    """Seconds by which the song jumps from one song of the game to the next."""
    n = next(p for p in look(new) if p[1] is not None); o = [p for p in look(old) if p[1] == n[1] and p[0] <= new["t"] + .1]
    return round(float((n[2] - o[-1][2]) - (n[0] - o[-1][0])), 2) if o else None


if a.part == 1:
    ok(m.keys[LOOP] == m.keys[ENDING] == ["highlights"] and m.keys[INTRO] == ["broadcast"], "the highlight theme has a line of its own, the intro of the match stays with Broadcast")
    # 1: the intermission: a whistle, two seconds, the intermission song, and the theme over it; then the hype song
    s = g.start(pick("stoppage")); wait(4); g.end(s); wait(2); i = g.start(pick("intermission")); wait(.6); h1 = g.start(LOOP); wait(2.7); h2 = g.start(ENDING); wait(.9); g.end(h1); wait(2.8)
    y = g.start(pick("hype")); wait(.6); g.end(h2); wait(1.4); g.end(i); wait(5); g.end(y); wait(4)
    one = songs(look(s)); new = songs(look(h2)); ok(new == [one[0] + 1] and songs(look(h1)) == new, f"intermission: a new song {new} after {one}, and the theme has it too: {songs(look(h1))} {songs(look(h2))}")
    q1, q2 = look(h1), since(h2, h2["t"] + .1); ok(silent(q1) < 1.5 and silent(q2) == 0 and abs(seam(h1, h2)) < .15, f"heard in the theme: silence {silent(q1)} s until the new song is there, then {silent(q2)} s, jump {seam(h1, h2)} s")
    ok(songs(look(y))[-1:] == [new[0] + 1], f"the hype song after it is a new one {songs(look(y))}, silence {silent(look(y))} s")
    # 2: the intermission: the theme comes first
    h1 = g.start(LOOP); wait(1.9); i = g.start(pick("intermission", 1)); wait(1.7); h2 = g.start(ENDING); wait(.1); g.end(h1); wait(3); t = time.monotonic(); g.end(h2); wait(3); g.end(i); wait(4)
    first, then, back = songs(look(h1)), songs(look(h2)), [p for p in look(i) if p[0] > t]
    ok(first == [new[0] + 2] and silent(look(h1)) < .2 and then == first, f"the theme first: a new song at once {first}, and it stays {then}")
    ok(songs(back) == then[-1:] and silent(back) < .3, f"after the theme the song goes on in the intermission {songs(back)}, silence {silent(back)} s")
elif a.part == 2:
    # 3: after a goal: hype, theme, a stoppage song below, the end of the theme
    y = g.start(pick("hype", 1)); wait(3); h1 = g.start(LOOP); wait(1.9); s = g.start(pick("stoppage", 1)); wait(3); h2 = g.start(ENDING); wait(.1); g.end(h1); wait(2); g.end(y); wait(.5); t = time.monotonic(); g.end(h2); wait(3); g.end(s); wait(4)
    last = songs(look(y)); under = [p for p in look(s) if p[0] > t]
    ok(len(last) == 1 and songs(look(h1)) == songs(look(h2)) == songs(under) == last and silent(look(h1)) + silent(since(h2, h2["t"] + .1)) == 0 and silent(under) < .3, f"over a hype song: one song all the way {last} {songs(look(h1))} {songs(look(h2))} {songs(under)}, jumps {seam(y, h1)} and {seam(h1, h2)} s, silence below afterwards {silent(under)} s")
    # 4: the theme alone, and a whistle after it
    h1 = g.start(LOOP); wait(3); g.end(h1); wait(4); s = g.start(pick("stoppage", 2)); wait(2); g.end(s); x, z = songs(look(h1)), songs(look(s)); ok(x == [last[0] + 1] and z == [x[0] + 1] and silent(look(s)) == 0, f"the theme alone has a new song {x}, the whistle after it the next one {z}")
    wait(4)
    # 5: the theme on silent: the intermission song is not disturbed. (It is 13 dB below the one before: up to 80 ms late, see handover_test.py)
    m.apply(events={**own, "highlights": {"source": "silent"}}); wait(1); i = g.start(pick("intermission", 2)); wait(1); rule = g.rules.get(LOOP, (0,))[0]; h1 = g.start(LOOP); wait(3); g.end(h1); wait(1); g.end(i); q = look(i)
    ok(rule == 2 and len(songs(q)) == 1 and silent(q) <= .1, f"the theme on silent: the intermission song plays through {songs(q)}, silence {silent(q)} s at {[round(i * .08, 2) for i, p in enumerate(q) if p[1] is None][:4]}")
elif a.part == 3:
    # 6: the intermission: theme, the song of the arena below, and three seconds before the end of the loop the game makes it ready once more
    h1 = g.start(LOOP); wait(1.9); s = g.start(pick("intermission")); wait(4); r = g.start(LOOP); wait(.1); g.pause(r); wait(2.8); h2 = g.start(ENDING); wait(.02); g.end(h1); wait(.1); g.end(r); wait(3); t = time.monotonic(); g.end(h2); wait(3)
    under = [p for p in look(s) if p[0] > t]; q = [p for p in look(h1) if p[0] > r["t"]]
    ok(silent(look(h1)) == 0 and songs(look(h1)) == songs(look(h2)) == songs(under) and len(songs(under)) == 1, f"the loop made ready once more: no silence in the theme ({silent(look(h1))} s), one song {songs(look(h1))} {songs(look(h2))} {songs(under)}")
    off = [round(float(p[2] - p[0] + r["t"]), 3) for p in q if p[1] is not None]; back = round(off[-3] - off[2], 3) if len(off) > 9 else 9; ok(abs(back) < .06 and abs(seam(h1, h2)) < .1, f"the song goes on without a jump, by {back} s when it comes back and {seam(h1, h2)} s into the end of the theme"); g.end(s); wait(5)
    # 7: the same, but the loop really starts again: the song goes on in it and not in the arena song
    h1 = g.start(LOOP); wait(1.9); s = g.start(pick("intermission", 1)); wait(3); r = g.start(LOOP); wait(.1); g.pause(r); wait(2.8); r["paused"] = False; n = len(r["heard"]); wait(.02); g.end(h1); wait(4); again = look(r, n / 50); arena = [p for p in look(s) if p[0] > r["heard"][n][0] + .3]; g.end(r); wait(1); g.end(s)
    ok(silent(look(h1)) == 0 and silent(again) < .2 and songs(again) == songs(look(h1)) and not songs(arena), f"the loop starts again: the song goes on in it {songs(look(h1))} {songs(again)}, silence {silent(look(h1))} and {silent(again)} s, none of it in the arena {songs(arena)}")
elif a.part == 4:
    # 8: the introduction in Tampa Bay: menu, broadcast, a stoppage song below, the horn, the intro of the team, puck drop. The horn is a file for Tampa Bay
    def introduction(n):
        v = g.start(pick("menu", n)); wait(3); b = g.start(INTRO); wait(.03); s = g.start(pick("stoppage", n)); wait(.36); g.end(v); wait(5); h = g.start(HORN); wait(.67); i = g.start(TAMPA); wait(.94); g.end(b); wait(2.4); g.end(h); wait(1); t = time.monotonic(); g.end(i); wait(2.5)
        n = g.pause(s); wait(5); s["paused"] = False; wait(1.5); g.end(s); return v, b, h, i, [p for p in look(s, 0, n) if p[0] > t], look(s, n)
    v, b, h, i, under, whistle = introduction(0); one = songs(look(v)); new = [one[0] + 1]; q = look(b); first = next((p for p in q if p[1] == new[0]), (99, 0, 99, 0)); late = first[0] - b["t"]
    ok(len(one) == 1 and songs(q) == one + new and songs(look(i)) == songs(under) == new, f"introduction: after the menu {one} a new song {songs(q)}, in the intro of the team {songs(look(i))} and on until the puck is dropped {songs(under)}")
    ok(late < 4.5 and first[2] < .5 and silent(q) < 1, f"it comes {late:.1f} s after the start of the match, from its beginning ({first[2]:.1f} s), silence {silent(q)} s until then")
    level = [round(float(np.mean([p[3] for p in q if p[1] == one[0] and x <= p[0] - b["t"] < x + .5])), 1) for x in (.2, 2.0)]; ok(level[1] < level[0] - 6, f"the menu's song fades out below: {level} dB")
    x = [silent(since(i, i["t"] + .1)), silent(under)]; ok(max(x) < .2 and abs(seam(b, i)) < .15, f"then without silence {x} s and without a jump {seam(b, i)} s"); ok(songs(whistle) == [new[0] + 1] and silent(whistle) < .2, f"the first whistle has the next song {songs(whistle)}")
    d, e = dips(h, b, new[0]), dips(h, i, new[0]); x = [d(-1, -.1), d(.35, .65), e(1, 3.7), round(float(np.mean([p[3] for p in under if p[1] == new[0]])), 1)]
    ok(x[3] < 0 and x[1] < x[0] - 2.5 and x[2] < x[3] - 2.5, f"the music dips while the game's horn sounds, and comes back when the game cuts the horn: {x} dB")
    learned = json.load(open(work + "/config.json"))["horns"]; ok(not h["own"] and learned == {m.places[HORN]: "tampabay"}, f"the first time the horn is the game's own, then it is known whose it is {learned}")
    # 9: a goal: horn and goal song are files, each heard once; the whistle after it has a new song of the player
    wait(3); h = g.start(pick("goal-horn", 1)); wait(3); j = g.start(HOME); wait(1.5); g.end(h); wait(2); g.end(j); s = g.start(pick("stoppage", 3)); wait(1.5); g.end(s)
    x, y, z = tone(h), tone(j), songs(look(s)); ok(x == (600, 1.5) and y == (900, 2.5) and z == [new[0] + 2], f"goal: the horn {x[0]} Hz for {x[1]} s, the goal song {y[0]} Hz for {y[1]} s, then the player's next song {z}"); wait(3)
    # 10: the next match in the same arena: the horn of Tampa Bay sounds over the new song
    v, b, h, i, under, whistle = introduction(2); one = songs(look(v)); new = [one[0] + 1]
    ok(tone(h) == (600, 1.5) and songs(look(b)) == one + new and songs(look(i)) == songs(under) == new and silent(look(b)) < 2.2 and songs(whistle) == [new[0] + 1], f"the next introduction: the horn {tone(h)} sounds over the new song {songs(look(b))} {songs(look(i))} {songs(under)}, whistle {songs(whistle)}, silence {silent(look(b))} s")
    d, e = dips(h, b, new[0]), dips(h, i, new[0]); x = [d(-1, -.1), d(.35, .65), e(.85, 1.4), e(2.6, 3.9)]
    ok(x[1] < x[0] - 2.5 and x[2] < x[3] - 2.5 and abs(seam(b, i)) < .15, f"the music dips for the horn from a file as long as that is, 1.5 s: {x} dB, jump {seam(b, i)} s")
elif a.part == 5:
    # 11: the same without a setting for Broadcast, and with the game's own horn: the tune has the song of the intro, see opening_test.py
    v = g.start(pick("menu")); wait(4); b = g.start(INTRO); wait(.4); g.end(v); wait(5); h = g.start(HORN); wait(.6); i = g.start(TAMPA); wait(1); g.end(b); wait(2); g.end(h); g.end(i); wait(5); s = g.start(pick("stoppage")); wait(2); g.end(s); wait(5); i2 = g.start(TAMPA); wait(2); g.end(i2)
    x = [songs(look(k)) for k in (v, i, s, i2)]; n = x[0][0]; ok(x == [[n], [n + 1], [n + 1], [n + 2]], f"Broadcast without a setting, the game's own horn: a new song for the intro, it goes on until the puck is dropped, then a new one {x}")
    q = [silent(look(k)) for k in (i, s, i2)]; ok(max(q) <= .1 and songs(look(b))[-1:] == [n + 1] and not h["own"], f"each without silence {q} s, and the tune before the intro has the same song {songs(look(b))}")
    j = g.start(HOME); wait(.3); g.end(j); ok(not j["own"] and "goal-home" not in m.conf["events"], "the player is not offered for a goal: the game's own goal song")
    # 12: a match straight after the last menu song has ended (its rest lies ready in the game), and whistle songs that run to their end one after the other
    v = g.start(pick("menu", 3)); wait(3); g.end(v); wait(1); b = g.start(INTRO); g.end(b); s = g.start(pick("stoppage", 4)); wait(6); g.end(s, True); wait(.3); s2 = g.start(pick("stoppage", 5)); wait(2); n = g.pause(s2); wait(5); s2["paused"] = False; wait(1.5); g.end(s2)
    x = songs(look(v)); y, z, w = songs(look(s)), songs(look(s2, 0, n)), songs(look(s2, n)); ok(len(x) == 1 and y in ([x[0], x[0] + 1], [x[0] + 1]) and z == y[-1:] and w == [z[0] + 1], f"menu {x}, first whistle songs {y} {z}, after the puck drop {w}")
elif a.part == 6:
    # 13: the introduction: nothing below, ten seconds without a song after the intro, then one that ends when the puck is dropped
    v = g.start(pick("menu")); wait(3); b = g.start(INTRO); wait(.4); g.end(v); wait(4); i = g.start(TAMPA); wait(.9); g.end(b); wait(4); g.end(i); wait(9.8); s = g.start(pick("stoppage")); wait(3); g.end(s); wait(6); s2 = g.start(pick("stoppage", 1)); wait(2); g.end(s2)
    one = songs(look(v)); new = [one[0] + 1]; x = [songs(look(k)) for k in (b, i, s, s2)]; ok(len(one) == 1 and x == [one + new, new, new, [new[0] + 1]], f"menu {one}, broadcast {x[0]}, intro {x[1]}, the song before the puck drop {x[2]}, the next whistle {x[3]}")
    q = [silent(look(k)) for k in (b, i, s, s2)]; ok(max(q) < .3 and abs(seam(i, s) + 9.8) < .4, f"silence {q} s; after ten seconds without a song it goes on where it was ({seam(i, s) + 9.8:.2f} s)")
    # 14: a penalty before the first whistle, over a song that goes on below
    wait(4); v = g.start(pick("menu", 1)); wait(3); b = g.start(INTRO); s = g.start(pick("stoppage", 2)); wait(.4); g.end(v); wait(4); g.end(b); wait(2); y = g.start(pick("hype")); wait(2); g.end(y); wait(1.5); t = time.monotonic(); x = songs([p for p in look(s) if p[0] < t]); own_ = m.opening; g.end(s); one = songs(look(b))[-1:]
    ok(x == one and songs(look(y)) == one and own_, f"a hype song before the puck drop: the same song goes on {one} {songs(look(y))} {x}")
else:
    # 15: the game: the match is left after the puck drop, and the game goes on with whistle songs below the menu, one after the other
    def new_match(n):
        b = g.start(INTRO); wait(.05); s = g.start(pick("stoppage", n)); wait(.4); return b, s
    v = g.start(pick("menu")); wait(3); b, s = new_match(0); g.end(v); wait(5); g.end(b); wait(1); g.pause(s); wait(5)
    m1 = g.start(pick("menu", 1)); s["paused"] = False; wait(4); g.end(s, True); wait(.3); s2 = g.start(pick("stoppage", 1)); wait(4); g.end(s2, True); wait(.3); s3 = g.start(pick("stoppage", 2)); wait(3)
    g.end(m1, True); wait(.3); m2 = g.start(pick("menu", 2)); wait(3); g.end(s3, True); wait(.3); s4 = g.start(pick("stoppage", 3)); wait(3)
    new = songs(look(b))[-1]; x = [songs(look(k)) for k in (m1, m2)]; q = [silent(look(k)) for k in (m1, m2)]
    ok(len(x[0]) == 1 and x[1] == x[0] and max(q) < .3, f"a match that was left: the menu has the player's song {x} without silence {q} s"); ok(not any(songs(look(k)) for k in (s2, s3, s4)), f"the whistle songs below it do not take it {[songs(look(k)) for k in (s2, s3, s4)]}")
    # 16: the next match straight from there: a new song until the puck is dropped, then the next one
    b, s = new_match(4); g.end(m2); wait(.2); g.end(s4); wait(5); g.end(b); wait(3); n = g.pause(s); wait(5); s["paused"] = False; wait(1.5); g.end(s)
    y = songs(look(b)); n1, n2 = songs(look(s, 0, n)), songs(look(s, n)); ok(y == [x[1][0], x[1][0] + 1] and n1 == y[-1:] and n2 == [y[-1] + 1], f"the next match begins with a new song {y}, it goes on until the puck is dropped {n1}, the first whistle has the next one {n2}")
    # 17: a menu in the middle of a match: when it is closed, the whistle songs are heard again
    wait(3); s = g.start(pick("stoppage", 5)); wait(3); m = g.start(pick("menu", 3)); wait(3); g.end(m); t = time.monotonic(); wait(5); back = [p for p in look(s) if p[0] > t]; first = next((p[0] - t for p in back if p[1] is not None), 99)
    ok(songs(look(m)) and silent(look(m)) < .3 and songs(back) and first < 2.5, f"a menu in a match {songs(look(m))}; closed, the whistle song is heard again after {first:.1f} s {songs(back)}"); g.end(s); wait(1)
g.s.close(); wait(.5)
print(len(standin.failed), "failed"); os._exit(bool(standin.failed))
