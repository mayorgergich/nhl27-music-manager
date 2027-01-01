#!/usr/bin/env python3
"""Songs end softly before the puck is dropped and are silent while it is in play; finer moments (power play, tying goal ...) have their own music.
usage: python3 moments_test.py --songs songs.json [--manager FOLDER]
Seven parts side by side with the stand-ins of standin.py: nothing can be heard. About 45 seconds. Needs FFmpeg."""
import argparse, json, os, struct, subprocess, sys, tempfile, threading, time, wave
here = os.path.dirname(os.path.abspath(__file__)); a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
a.add_argument("--songs", required=True); a.add_argument("--port", type=int, default=27205); a.add_argument("--manager", default=os.path.join(here, "..", "manager")); a.add_argument("--part", type=int, help=argparse.SUPPRESS); a = a.parse_args()
PARTS = 7
if not a.part:
    runs = [subprocess.Popen([sys.executable, __file__, "--songs", a.songs, "--manager", a.manager, "--port", str(a.port + n), "--part", str(n + 1)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) for n in range(PARTS)]
    out = [r.communicate()[0] for r in runs]; lines = [x for o in out for x in o.splitlines() if x.startswith(("ok  ", "FAILED", "Traceback")) or "Error" in x]
    bad = sum(not x.startswith("ok  ") for x in lines) + sum(r.returncode != 0 for r in runs); print(*lines, f"{bad} failed", sep="\n"); sys.exit(bad > 0)
sys.path.insert(0, a.manager)
import numpy as np
import game_patch, music_manager as M, player, standin
from events import keys_of
from standin import B, Game, look, music, ok

S = json.load(open(a.songs))["songs"]; pick = lambda key, n=0: [s["id"] for s in S if keys_of(s["places"]) == [key]][n]
M.LEAD, M.LEAD_PERIOD, M.LEAD_FIRST, M.SETTLE = 3.0, 5.0, 5.0, 1.0           # quicker than the real game
B.load = .3; player.backend = lambda: B; standin.INTRO.clear(); work = tempfile.mkdtemp(); wait = time.sleep


def file(song, **more):
    with wave.open(f"{work}/{song}.wav", "wb") as f:
        f.setnchannels(2); f.setsampwidth(2); f.setframerate(48000); f.writeframes((np.clip(music(song, 0, 48000 * 40), -1, 1) * 32767).astype("<i2").tobytes())
    return {"source": "song", "path": f"{work}/{song}.wav", **more}


standin.LEVEL[:] = [-12] * 12
EVENTS = [{"goal-home": file(2), "stoppage": file(4)},
          {"goal-home": file(2, fade_out=0), "penalty-home": file(4), "win": file(6, fade_in=2)},
          {"stoppage": file(2), "power-play": file(4), "last-minutes": {"source": "silent"}},
          {"power-play": file(4)},
          {"goal-home": file(2), "goal-tying": file(4), "goal-lead": file(6), "goal-power-play": file(8), "goal-away-tying": file(1), "goal-away-lead": file(3), "goal-away": file(5)},
          {"stoppage": {"source": "player"}, "power-play": file(4)},
          {"team-intro": file(2), "stoppage": file(4, under_horn=1)}][a.part - 1]
json.dump(dict(port=a.port, songs=os.path.abspath(a.songs), events=EVENTS, volumes=2), open(work + "/config.json", "w"))
m = M.Manager(work + "/config.json", open(work + "/log.jsonl", "a")); threading.Thread(target=m.serve, daemon=True).start()


class Match(Game):
    """Also takes other sound for a song that runs (TAKE), and tells the moments and events of the match."""
    now = {}

    def get(self, n):
        d = super().get(n)
        if n == 5:
            self.kind = d[4]
        elif getattr(self, "kind", 0) == 7 and n == 8:
            voice, act = struct.unpack("<II", d)
            if v := self.voices.get(voice):
                v["own"], v["silent"] = act == 1, act == 2
        return d

    def tell(self, **now):
        self.now = {**self.now, **now}
        self.send(M.MOMENTS, *[(self.now.get(n.split("_", 1)[1], 0) if not isinstance(self.now.get(n.split("_", 1)[1]), list) else self.now[n.split("_", 1)[1]][row]) & 0xFFFFFFFF for n, row, _ in game_patch.MOMENTS])

    def event(self, what):
        self.send(M.HAPPENS, what, *[0] * 8)

    def score(self, us, them):
        self.send(M.FACTS, *[1, 0, 0, 1, 5, 6, us, them], *[0xffffffff] * 2, *[0] * 2, 0xffffffff, 0xffffffff, *[0] * 74)

    def line_up(self):
        self.event(M.LINE_UP)

    def drop(self):
        self.event(M.PUCK_DROPPED); self.tell(IsClockRunning=1)

    def whistle(self):
        self.tell(IsClockRunning=0); self.event(M.WHISTLE)

    def resume(self, v):
        with self.lock:
            v["heard"].clear(); v["paused"] = False


g = Match(a.port); wait(1); g.tell(Clock=1200, PeriodNumber=0, Strength=[5, 5]); wait(.5)
loud = lambda v, frm, sec: round(float(np.median([p[3] for p in look(v, frm, sec)])), 1)
song = lambda v, frm=0.0, sec=1.0: sorted({p[1] for p in look(v, frm, sec)}, key=str)
H, W, P, WIN = pick("goal-home"), pick("stoppage"), pick("penalty-home"), pick("win")


def played():
    """The clock has run: what comes is not the first face-off."""
    g.drop(); wait(.2); g.whistle(); wait(.2)


if a.part == 1:
    g.line_up(); v = g.start(H); wait(5.6); x = [loud(v, t, .3) for t in (2.5, 3.9, 4.5)]
    ok(abs(x[0] - x[1]) > 1 and x[1] > x[2] + 3 and song(v, 5.1, .4) == [None], f"the first face-off has a longer lead; the goal song fades out and is over when the puck is dropped {x}")
    g.drop(); g.end(v); wait(.3); g.whistle(); wait(.2)
    v = g.start(H); wait(1); g.line_up(); wait(3.3); x = [loud(v, t, .25) for t in (1.5, 2.7, 3.2, 3.6)]
    ok(x[0] > x[1] > x[2] > x[3] and song(v, 4.05, .2) == [None], f"the goal song, 3 s after the line-up: softer and softer, then silence {x}")
    g.drop(); g.end(v); wait(.4); g.whistle()
    w = g.start(W); wait(1); g.line_up(); wait(1); t = len(w["heard"]) / 50; g.drop(); wait(.6)
    ok(song(w, t + .2, .35) == [None], f"the puck comes early, the song is off at once: {song(w, t - .5, .4)} {song(w, t + .2, .35)}")
    g.pause(w); wait(1); g.resume(w); g.whistle(); wait(1.2); n = look(w, .1, .5)
    ok(n[0][1] == 4 and n[0][2] < 1, f"the next whistle has its song again, from the beginning: {n[0][1:3]}")
    g.line_up(); wait(3.4); q = look(w, 1.3); ok(q[-1][1] is None, "and that ends before the next puck too")
    g.drop(); wait(.3); g.whistle(); wait(.9); n = look(w, len(w["heard"]) / 50 - .5); ok(n and n[0][1] == 4, f"a whistle right after the puck: music at once {n and n[0][1:3]}")
    g.line_up(); wait(3.1); g.end(w, True); g.drop(); w = g.start(W); wait(.9); q = look(w, .2, .6); ok(all(p[1] is None for p in q), f"another song that the game begins at the puck is silent: {sorted({str(p[1]) for p in q})}")
    wait(.5); g.whistle(); t = len(w["heard"]) / 50; wait(1.2); n = look(w, t + .5, .4); ok(n and n[0][1] == 4, "and is heard at the whistle")
    g.event(M.BEGINS); g.line_up(); wait(3.4); q = look(w, len(w["heard"]) / 50 - .4); ok(q[-1][1] == 4, "the next period: again the longer lead"); wait(1.9); q = look(w, len(w["heard"]) / 50 - .3); ok(q[-1][1] is None, "and over at the puck")
    g.drop(); wait(.3); g.whistle(); wait(.3)
    g.line_up(); wait(3.2); g.drop(); wait(.3); g.end(w); wait(.2); w = g.start(W); wait(2); g.whistle(); t = len(w["heard"]) / 50; wait(1.2); n = look(w, t + .4, .5)
    ok(n and n[0][1] == 4 and n[0][2] < 1, f"a song that the game began while the puck was in play has its beginning at the whistle: {n and n[0][1:3]}")
elif a.part == 2:
    played(); v = g.start(H); wait(1); g.line_up(); wait(3.4); x = [loud(v, t, .25) for t in (1.5, 2.7, 3.4)]
    ok(max(x) - min(x) < 1.5 and song(v, 4.1, .2) == [None], f"fade-out 0: as loud as before until the puck, then silence {x}")
    g.drop(); g.end(v); g.whistle(); v = g.start(P, total=round(3 * 48000 / 256)); wait(3.1); x = [loud(v, t, .25) for t in (1, 1.9, 2.6)]
    ok(x[0] > x[1] + 1 > x[2] + 3, f"the game's own penalty song is over after 3 s, ours fades out with it {x}"); g.end(v, True)
    v = g.start(WIN); wait(3); x = [loud(v, t, .25) for t in (.1, .9, 2.3)]; ok(x[0] + 6 < x[1] < x[2] - 2, f"fade-in of two seconds {x}")
elif a.part in (3, 4, 6):
    first = {3: 2, 4: None}.get(a.part)
    played(); w = g.start(W); wait(1.5); x = song(w, .5, .8)
    ok((not w["own"]) if a.part == 4 else x == [2] if a.part == 3 else w["own"] and None not in x, f"even strength: {'the game itself' if a.part == 4 else x}")
    g.line_up(); wait(3.2); g.drop(); wait(.3); g.pause(w); wait(1.2)
    g.tell(IsClockRunning=0, OnPowerPlay=[1, 0], Strength=[5, 4]); g.event(M.WHISTLE); wait(.3); g.resume(w); wait(1.5); x = song(w, .3, 1)
    ok(w["own"] and x == [4], f"a power play, the same song of the game: now with its own music {x}")
    g.line_up(); wait(3.2); g.drop(); wait(.3); g.pause(w); g.tell(OnPowerPlay=[0, 0], Strength=[5, 5]); wait(1.2); g.whistle(); g.resume(w); wait(2); x = song(w, .9, 1) if w["own"] else None
    ok(not w["own"] if a.part == 4 else x == [2] if a.part == 3 else w["own"] and None not in x and x != [4], f"it is over: {'the game itself again' if a.part == 4 else x}")
    if a.part == 3:
        g.line_up(); wait(3.2); g.drop(); wait(.3); g.pause(w); g.tell(PeriodNumber=2, Clock=100); wait(1.3); g.whistle(); g.resume(w); wait(.6)
        ok(w["silent"], "the last two minutes are set to silence"); v = g.start(W); ok(v["silent"], "for a new song too")
elif a.part == 5:
    def goal(us, them, pp=(0, 0)):
        g.tell(OnPowerPlay=list(pp)); g.drop(); wait(.3); g.tell(IsClockRunning=0, OnPowerPlay=[0, 0]); g.score(us, them); wait(.6); v = g.start(H); wait(1.2); x = song(v, .2, .8); g.end(v); return x
    g.score(0, 0); wait(.3)
    x = [goal(1, 0), goal(3, 1), goal(2, 2), goal(4, 2, (1, 0)), goal(5, 2, (0, 1))]
    ok(x == [[6], [2], [4], [8], [2]], f"in front, two ahead, tied, in a power play, short-handed without a line of its own: {x}")
    A = pick("goal-away")
    def against(us, them):
        g.drop(); wait(.3); g.tell(IsClockRunning=0); g.score(us, them); wait(.6); v = g.start(A); wait(1.2); x = song(v, .2, .8); g.end(v); return x
    g.score(1, 0); wait(.3); x = [against(1, 1), against(1, 2), against(1, 3)]
    ok(x == [[1], [3], [5]], f"against: tied, they are in front, two ahead: {x}")
elif a.part == 7:
    HORN = pick("goal-horn"); I = pick("team-intro"); g.tell(Clock=1200)
    for low in (None, .35, 1):
        if low is not None:
            m.apply(None, {**m.conf["events"], "team-intro": file(2, under_horn=low)}); wait(.3)
        v = g.start(I); wait(1.5); h = g.start(HORN, total=round(1.5 * 48000 / 256)); wait(3); x = loud(v, 2, .5) - loud(v, .5, .8); g.end(h, True); g.end(v); wait(.2)
        want = 20 * np.log10(low or .7); ok(abs(x - want) < 1, f"the intro while the horn sounds, {'as usual' if low is None else low}: {x:.1f} dB")
print(len(standin.failed), "failed"); sys.stdout.flush(); os._exit(bool(standin.failed))
