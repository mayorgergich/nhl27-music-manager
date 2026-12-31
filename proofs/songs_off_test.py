#!/usr/bin/env python3
"""Songs that are switched off: the game's own and those in a folder. Stand-in game and player in this program: nothing can be heard.
usage: python3 songs_off_test.py --songs songs.json [--port N] [--manager FOLDER] [--part N]
The song list must know where the game is (game_songs.py). The parts run side by side, each on its own port. Takes about 20 seconds."""
import argparse, json, os, subprocess, sys, tempfile, threading, time
HERE = os.path.dirname(os.path.abspath(__file__)); a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
a.add_argument("--songs", required=True); a.add_argument("--port", type=int, default=27840); a.add_argument("--manager", default=os.path.join(HERE, "..", "manager")); a.add_argument("--part", type=int); a = a.parse_args()
if a.part is None:
    runs = [subprocess.Popen([sys.executable, "-B", __file__, "--songs", a.songs, "--manager", a.manager, "--port", str(a.port + n), "--part", str(n)], stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True) for n in range(1, 6)]
    out = [r.communicate()[0] for r in runs]; print("".join(out), end=""); bad = sum(o.count("FAILED") for o in out) + sum(r.returncode != 0 and "FAILED" not in o for r, o in zip(runs, out))
    print(bad, "failed"); sys.exit(bad > 0)
sys.path[:0] = [HERE, a.manager]
import numpy as np
import music_manager, player, sources, standin
from events import keys_of
from standin import B, Game, look, ok
info = json.load(open(a.songs)); S = info["songs"]; by = {s["id"]: s for s in S}
line = lambda key: [s for s in S if keys_of(s["places"]) == [key]]
player.backend = lambda: B
work = tempfile.mkdtemp(); wait = time.sleep; events, off = {}, []
stop = line("stoppage"); A, C = stop[3], stop[50]; name = lambda s: s["places"][0]
if a.part == 1:
    off = [name(A), name(C)]
elif a.part == 2:
    horn = [s for s in S if "goalhorn" in name(s)][490]; off = [name(horn)] + [name(s) for s in line("intermission")] + [name(line("penalty-away")[0])]
elif a.part == 3:
    events, off = {"stoppage": {"source": "player"}, "hype": {"source": "player", "share": .5}}, [name(A), name(line("hype")[0])]
elif a.part == 4:
    os.makedirs(work + "/folder"); events = {"stoppage": {"source": "list", "path": work + "/folder"}}
    for f in (500, 700, 900):
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i", f"sine=frequency={f}:sample_rate=48000:duration=30", "-ac", "2", f"{work}/folder/{f}.wav"], check=True)
    off = [f"{work}/folder/700.wav"]
elif a.part == 5:
    json.dump({**info, "root": work + "/not there"}, open(work + "/songs.json", "w")); off = [name(A)]
json.dump(dict(port=a.port, songs=work + "/songs.json" if a.part == 5 else os.path.abspath(a.songs), events=events, off=off, volumes=2), open(work + "/config.json", "w"))
m = music_manager.Manager(work + "/config.json", open(work + "/log.jsonl", "a")); threading.Thread(target=m.serve, daemon=True).start(); sound = lambda v: b"".join(d for _, d in v["heard"])


def which(v, songs):
    """Which song of the game was heard, sample for sample?"""
    x = sound(v); n = len(x) - len(x) % 4
    for s in sorted(songs, key=lambda s: s.get("title", name(s).rsplit("/", 1)[-1]) not in v.get("said", [])):       # first the one that the manager says it is
        p = sources.decode(None, "anull", data=sources.game_files.song(info["root"], s["data"])); y = p.stdout.read(n); p.kill(); p.wait()
        if n > 48000 and x[:len(y)] == y and any(y):
            return s
    return None


def tones(v):
    """[(pitch, seconds)]"""
    x = np.frombuffer(sound(v), "<i2").reshape(-1, 2)[:, 0].astype(float); out = []
    for i in range(0, len(x) - 4799, 4800):
        w = x[i:i + 4800]; f = int(round(np.argmax(abs(np.fft.rfft(w * np.hanning(4800)))) * 10, -2)) if abs(w).max() > 100 else 0
        if out and out[-1][0] == f:
            out[-1][1] = round(out[-1][1] + .1, 1)
        else:
            out.append([f, .1])
    return [tuple(o) for o in out if o[1] > .15]


g = Game(a.port); wait(3)
start = g.start; g.start = lambda s: (v := start(s), v.update(said=(wait(.1), [e.source.name for e in m.events.values() if e.source])[1]))[0]
if a.part == 1:
    v = g.start(A["id"]); wait(4); now = m.playing; g.end(v); wait(.5); u = g.start(C["id"]); wait(3); g.end(u); x, y = which(v, stop), which(u, stop)
    ok(x and y and x is not y and not {name(x), name(y)} & set(off), f"a stoppage song that is off: another one of the game's instead, {m.title(x) if x else None}, then {m.title(y) if y else None}, sample for sample")
    ok(now and now[1] == (x or {}).get("title", now[1]) and v["missing"] == 0, f"the window shows it: {now}, and it came without a gap")
    w = g.start(stop[7]["id"]); wait(.3); g.end(w); ok(not w["own"], "a song that is on is the game's own")
    m.apply(off=[name(C)]); wait(.5); w = g.start(A["id"]); wait(.3); g.end(w); z = g.start(C["id"]); wait(.3); g.end(z); ok(not w["own"] and z["own"], "switched on again: the game's own, the other one stays off")
    m.apply(off=[]); wait(.5); z = g.start(C["id"]); wait(.3); g.end(z); ok(not z["own"] and not any(k.endswith("!") for k in m.events), "all on again: nothing is left of it")
    ok(json.load(open(work + "/config.json"))["off"] == [], "and saved")
elif a.part == 2:
    v = g.start(horn["id"]); wait(1); g.end(v); w = g.start(line("goal-horn")[3]["id"]); wait(.3); g.end(w); ok(v["silent"] and not w["silent"] and not w["own"], "a horn that is off is silent, another horn is the game's")
    v = g.start(line("intermission")[0]["id"]); wait(1); g.end(v); ok(v["silent"], "all songs of a line are off: silence")
    p = line("penalty-away"); v = g.start(p[0]["id"]); wait(3); g.end(v); x = which(dict(v, heard=v["heard"][:60]), p[1:]); ok(x is not None and x is not p[0], f"a penalty song that is off: {m.title(x) if x else None} instead")
elif a.part == 3:
    v = g.start(A["id"]); wait(2); g.end(v); ok({p[1] for p in look(v)} == {0}, "music player on this line: its song, also in place of one that is off")
    h = line("hype"); r = []
    for n in range(4):
        v = g.start(h[0]["id"]); wait(1.5); g.end(v); r.append("player" if (q := {p[1] for p in look(v)} - {None}) and q <= {1, 2, 3, 4, 5, 6} and which(v, h[1:]) is None else "other" if which(v, h[1:]) else "game" if not v["own"] else "?"); wait(1)
    ok(r.count("other") == 2 and r.count("player") == 2 and r[0] != r[1] != r[2], f"every 2nd hype song is the player's; the turn of the game's song that is off goes to another one {r}")
    m.player.close(); m.player.alive = lambda: False; m.send_rules(); wait(.3); v = g.start(A["id"]); wait(2); g.end(v); w = g.start(stop[7]["id"]); wait(.3); g.end(w); x = which(v, stop)
    ok(x and x is not A and not w["own"], f"the player is gone: the game's songs again, but not the one that is off: {m.title(x) if x else None}")
elif a.part == 4:
    heard = []
    for n in range(4):
        v = g.start(stop[n]["id"]); wait(1.2); g.end(v); heard += [f for f, _ in tones(v)]; wait(.3)
    ok(heard == [500, 900, 500, 900], f"folder with one of three songs off: {heard}")
    v = g.start(stop[5]["id"]); wait(2); now = tones(v)[-1][0]; other = ({500, 900} - {now}).pop(); m.apply(off=[f"{work}/folder/{now}.wav"]); wait(3.5); g.end(v); t = tones(v)
    ok([f for f, _ in t] in ([now, other], [now, 700]) and t[0][1] < 3.6, f"the song that is running is switched off: the next one within about a second {t}")
    m.apply(off=[f"{work}/folder/{f}.wav" for f in (500, 700, 900)]); wait(.5); v = g.start(stop[6]["id"]); wait(.3); g.end(v); ok(not v["own"] and m.problems.get("stoppage") == "all songs are off", f"all off: the game's own song, and the window says so: {m.problems}")
    m.apply(off=[]); wait(.8); v = g.start(stop[6]["id"]); wait(1); g.end(v); ok(v["own"] and tones(v)[0][0] in (500, 700, 900), "on again")
else:
    v = g.start(A["id"]); wait(1); g.end(v); w = g.start(C["id"]); wait(.3); g.end(w); ok(v["silent"] and not w["silent"] and "game folder" in m.problems.get("stoppage", ""), f"game folder not found: silence, and the window says so: {m.problems}")
sys.stdout.flush(); os._exit(bool(standin.failed))
