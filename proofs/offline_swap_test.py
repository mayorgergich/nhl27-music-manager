#!/usr/bin/env python3
"""The whole way without the game: real song blocks -> Faceoff's decoder with the hook -> this helper -> the sound the game would get.
usage: python3 offline_swap_test.py --program music_swap_tests --songs songs.json --menu MENU.blk --goal GOAL.blk --stop STOPPAGE.blk --intro INTRO.blk --horn HORN.blk --work EMPTY_FOLDER
MENU.blk (one layer), GOAL.blk (four layers, Vancouver), STOPPAGE.blk and INTRO.blk (Tampa Bay) come from extract_blocks.py; HORN.blk is two horns as two streams. Needs numpy and ffmpeg. Takes about 40 seconds."""
import argparse, json, os, re, shutil, subprocess, sys, threading, time
import numpy as np

RATE, BLOCK = 48000, 256
HELPER = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "manager", "music_manager.py")
TONES = [("a tone.mp3", 440, 20, 0), ("b.flac", 660, 25, -8), ("c.ogg", 880, 15, 6), ("d.m4a", 1100, 12, 3), ("e.wav", 1320, 30, -4)]
failed = 0


def ok(good, text):
    global failed
    failed += not good
    print("ok    " if good else "FAILED", text)


def make_tones(d):
    os.makedirs(d)
    for name, f, sec, db in TONES:
        subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i", f"sine=frequency={f}:sample_rate=44100:duration={sec}",
                        "-af", f"volume={db}dB", "-ac", "2", os.path.join(d, name)], check=True)
    with open(os.path.join(d, "list.m3u8"), "w") as f:
        f.write("#EXTM3U\n#EXTINF:20,Test\n" + "\n".join(t[0] for t in TONES[:3]) + "\nmissing.mp3\n" + "\n".join(t[0] for t in TONES[3:]) + "\n")


def case(name, port, songs, speed, events, kill=0):
    os.makedirs(name)
    conf = dict(port=port, songs=os.path.abspath(a.songs), state=os.path.abspath(f"{name}/state"), events=events)
    json.dump(conf, open(f"conf-{name}.json", "w"))
    with open(f"{name}/helper.txt", "w") as out:
        helper = subprocess.Popen([sys.executable, HELPER, "--no-window", "--config", f"conf-{name}.json", "--once", "--log", f"{name}/events.jsonl"], stdout=out, stderr=out)
    for _ in range(80):
        if "ready" in open(f"{name}/helper.txt").read():
            break
        time.sleep(.25)
    with open(f"{name}/replay.txt", "w") as out:
        program = subprocess.Popen([a.program, "replay", songs, f"{name}/pcm", str(port), str(speed)], stdout=out, stderr=out)
        if kill:
            time.sleep(kill)
            helper.kill()
        codes[name] = program.wait(60)
    try:
        helper.wait(10)
    except subprocess.TimeoutExpired:
        helper.kill()
        codes[name] = "the helper did not stop"


def load(c, song, layer):
    return np.fromfile(f"{c}/pcm.{song}.{layer}.f32", "<f4").reshape(-1, 2)


def runs(x):
    """Which tone for how long: [(frequency, seconds), ...]"""
    out, n = [], RATE // 10
    for i in range(0, len(x) - n, n):
        w = x[i:i + n, 0]
        f = round(np.argmax(np.abs(np.fft.rfft(w * np.hanning(n)))) * 10 / 220) * 220 if np.abs(w).max() > 1e-3 else 0
        if out and out[-1][0] == f:
            out[-1][1] += .1
        else:
            out.append([f, .1])
    return [(f, round(s, 1)) for f, s in out if s > .15]


def loudness(x):
    r = subprocess.run(["ffmpeg", "-nostdin", "-hide_banner", "-f", "f32le", "-ar", str(RATE), "-ac", "2", "-i", "-", "-af", "ebur128=framelog=quiet", "-f", "null", "-"],
                       input=x.tobytes(), capture_output=True)
    return float(re.findall(r"I:\s+(-?[\d.]+) LUFS", r.stderr.decode())[-1])


def late(c):
    return sum(json.loads(l).get("missing", 0) for l in open(f"{c}/events.jsonl"))


p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
for n in ("program", "songs", "menu", "goal", "stop", "intro", "horn", "work"):
    p.add_argument("--" + n, required=True)
a = p.parse_args()
for n in ("program", "songs", "menu", "goal", "stop", "intro", "horn"):
    setattr(a, n, os.path.abspath(getattr(a, n)))
if os.path.isdir(a.work) and os.listdir(a.work):
    sys.exit("the work folder must be empty")
os.makedirs(a.work, exist_ok=True); os.chdir(a.work)
# the replay program separates songs with ',' and '@'
shutil.copy(a.menu, "menu.blk"); shutil.copy(a.goal, "goal.blk")
for n in ("stop", "intro", "horn"):
    shutil.copy(getattr(a, n), n + ".blk")
make_tones("tones")
tone = os.path.abspath("tones")
def file(name, **more): return dict(source="list" if name.endswith("m3u8") else "song", path=f"{tone}/{name}", **more)
cut, codes = lambda n: ",".join(["menu.blk@1000"] * n), {}
open("tones/one.m3u8", "w").write("a tone.mp3\n")
jobs = [("playlist", 27141, "menu.blk", 6, {"menu": file("list.m3u8")}),
        ("goal", 27142, "goal.blk", 4, {"goal-home:vancouver": file("e.wav"), "goal-home": file("b.flac")}),
        ("carry", 27143, cut(3), 3, {"menu": file("one.m3u8")}),
        ("fresh", 27144, cut(3), 3, {"menu": file("list.m3u8", go_on=False)}),
        ("third", 27145, cut(6), 6, {"menu": file("e.wav", share=0.34)}),
        ("alone", 27146, "goal.blk@3000", 6, {"menu": file("e.wav"), "goal-home:boston": file("e.wav")}),
        ("gone", 27147, "menu.blk@3000", 3, {"menu": file("one.m3u8")}, 4),
        ("normal", 27148, "menu.blk@6000", 1, {"menu": file("list.m3u8")}),
        ("start", 27149, cut(2), 3, {"menu": file("step.wav", start=5)}),
        ("team", 27140, "stop.blk@800,intro.blk@800,stop.blk@800,menu.blk@800,stop.blk@800", 3, {"stoppage": file("a tone.mp3"), "stoppage:tampabay": file("c.ogg"),
                 "stoppage:boston": file("d.m4a"), "team-intro": file("e.wav"), "team-intro:tampabay": {"source": "game"}}),
        ("horn", 27139, "horn.blk", 3, {"goal-horn": file("b.flac")}),
        ("silent", 27150, "menu.blk@1000,goal.blk@1000", 6, {"menu": {"source": "silent"}, "goal-home": {"source": "game"}})]
subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-i", "tones/a tone.mp3", "-i", "tones/c.ogg", "-filter_complex", "[0]atrim=0:5[x];[x][1]concat=v=0:a=1", "tones/step.wav"], check=True)
threads = [threading.Thread(target=case, args=j) for j in jobs]
for t in threads:
    t.start()
os.makedirs("game")
with open("game/replay.txt", "w") as out:
    codes["game"] = subprocess.run([a.program, "replay", "menu.blk,goal.blk,intro.blk@800", "game/pcm", "1", "0"], stdout=out, stderr=out).returncode
for t in threads:
    t.join()

ok(all(v == 0 for v in codes.values()), f"every block decoded in all cases {codes}")
x = load("playlist", 0, 0); r = runs(x)
ok([f for f, _ in r] == [t[1] for t in TONES] and all(abs(s - w) < .4 for (_, s), w in zip(r, [20, 25, 15, 12, 6.6])), f"playlist in order {r}")
lv = [loudness(x[int(s * RATE):int((s + 5) * RATE)]) for s in (5, 30, 50, 64, 73)]
ok(max(lv) - min(lv) <= 1 and abs(np.mean(lv) + 9.5) <= 1, f"five files with different volume, equally loud {lv} LUFS")
ok(np.abs(x).max() <= .95, f"no clipping, peak {np.abs(x).max():.2f}")
g = [load("goal", 0, i) for i in range(4)]
r = runs(g[0]); ok([f for f, _ in r] == [1320, 0] and abs(r[0][1] - 30) < .4 and all(np.abs(l).max() < 1e-6 for l in g[1:]), f"goal song of one team: the file once {r}, nothing audible on the other layers")
c = np.concatenate([load("carry", i, 0) for i in range(3)])[:, 0].astype(float); n = 2 * np.pi * 440 * np.arange(len(c)) / RATE
m = np.stack([np.sin(n), np.cos(n)], 1); q = np.linalg.lstsq(m[2400:], c[2400:], rcond=None)[0]; e = np.abs(c - m @ q)[2400:].max() / np.hypot(*q)
ok(e < .03, f"three songs that were cut: the own track goes on without a jump (worst {e:.4f})")
r = [runs(load("fresh", i, 0)) for i in range(3)]
ok([[f for f, _ in s] for s in r] == [[440], [660], [880]], "or a new track at every start")
game, gl = load("game", 0, 0), [load("game", 1, i) for i in range(4)]
own = [not np.array_equal(load("third", i, 0), game[:1000 * BLOCK]) for i in range(6)]
ok(own == [False, False, True] * 2, "every third song is own, the others are the game's bit for bit")
ok(all(np.array_equal(load("alone", 0, i), gl[i][:3000 * BLOCK]) for i in range(4)), "a goal song of another team: all layers are the game's bit for bit")
b = (load("gone", 0, 0).reshape(-1, BLOCK, 2) == game[:3000 * BLOCK].reshape(-1, BLOCK, 2)).all(axis=(1, 2)); s = int(np.argmax(b[2:])) + 2
ok(100 < s < 2900 and not b[2:s].any() and b[s:].all(), f"helper killed in the middle of a song: from block {s} on the game's song is back")
r = [runs(load("start", i, 0)) for i in range(2)]
ok([[f for f, _ in s] for s in r] == [[880], [880]], f"one song from its fifth second on, every time {r}")
ok(not load("silent", 0, 0)[BLOCK:].any() and all(np.array_equal(load("silent", 1, i), gl[i][:1000 * BLOCK]) for i in range(4)), "silence at one event, the game's own at another")
r = runs(load("normal", 0, 0))
ok([f for f, _ in r] == [440, 660] and abs(r[0][1] - 20) < .3, f"at normal speed, over the end of a track {r}")
l = {c: late(c) for c in ("normal", "playlist", "goal", "carry", "fresh", "third")}
ok(not any(l.values()), f"no sound came too late, also when played up to 6 times faster {l}")
r = [[f for f, _ in runs(load("team", i, 0)[BLOCK * 60:])] for i in (0, 2, 4)]
ok(r == [[440], [880], [440]], f"stoppage music of a team: only in its arena, from its intro song until the menu {r}")
ok(np.array_equal(load("team", 1, 0), load("game", 2, 0)) and np.array_equal(load("team", 3, 0), game[:800 * BLOCK]), "a team can keep the game's own song")
h = [load("horn", 0, i)[BLOCK * 60:] for i in (0, 1)]; h.sort(key=lambda x: -np.abs(x).max())
ok([f for f, _ in runs(h[0])] == [660] and not h[1].any(), "two horns over each other: one own sound, once")
print(failed, "failed"); sys.exit(failed > 0)
