#!/usr/bin/env python3
"""The music player as a source, without the game and without a sound from the speakers (Linux).
usage: python3 offline_player_test.py --program music_swap_tests --songs songs.json --menu MENU.blk --goal GOAL.blk --stop STOPPAGE.blk --work EMPTY_FOLDER
Each case runs in its own private sound system (private_sound.sh) with a stand-in player and a second program that also makes sound.
Needs numpy, ffmpeg, mpv, dbus-python and PyGObject. Takes about 50 seconds."""
import argparse, json, os, re, shutil, signal, subprocess, sys, threading, time
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
RATE, BLOCK = 48000, 256
failed = 0


def ok(good, text):
    global failed
    failed += not good
    print("ok    " if good else "FAILED", text)


def inside(name, port, songs):
    """Runs in the private sound system. Case names: stream, held, killed, whistle"""
    p = lambda *c, out="other.txt": subprocess.Popen(c, stdout=open(out, "w"), stderr=subprocess.STDOUT)
    where = lambda: {s["properties"].get("media.name", "?").split(" ")[0]: next(k["name"] for k in json.loads(sh("pactl", "-f", "json", "list", "sinks")) if k["index"] == s["sink"])
                     for s in json.loads(sh("pactl", "-f", "json", "list", "sink-inputs"))}
    sh = lambda *c: subprocess.run(c, capture_output=True, text=True).stdout
    status = lambda: sh("busctl", "--user", "call", "org.mpris.MediaPlayer2.standin", "/org/mpris/MediaPlayer2", "org.freedesktop.DBus.Properties", "GetAll", "s", "org.mpris.MediaPlayer2.Player").split('PlaybackStatus" s "')[1].split('"')[0]
    rec = time.time()
    speakers = p("parec", "--raw", "--format=float32le", "--rate=48000", "--channels=2", "--latency-msec=20", "-d", "speakers.monitor", out="speakers.f32")
    other = p("mpv", "--no-config", "--no-video", "--really-quiet", "--ao=pulse", "--loop", "../tones/other.wav")
    if name == "whistle":
        os.environ["STANDIN_DEVICE"] = "speakers"
    player = p(sys.executable, f"{HERE}/stand_in_player.py", "Standin", *[f"../tones/{'long' if name == 'whistle' else '.'}/{f}.wav" for f in (440, 660, 880)], out="player.txt")
    time.sleep(1.5)
    if name == "stream":                        # a player that has its own output, not the default one
        sh("pactl", "load-module", "module-null-sink", "sink_name=radio")
        for _ in range(20):
            time.sleep(.2)
            if "radio" in where().values():
                break
            sh("pactl", "move-sink-input", next(str(s["index"]) for s in json.loads(sh("pactl", "-f", "json", "list", "sink-inputs")) if "440" in s["properties"].get("media.name", "")), "radio")
        time.sleep(.5)
    report = dict(before=where(), rec=rec, t0=time.time())
    json.dump(dict(port=port, songs=os.path.abspath("../songs.json"), events={"menu": {"source": "player"}, **({"stoppage": {"source": "player"}} if name == "whistle" else {}), "goal-home": {"source": "song", "path": "../tones/1320.wav"}}), open("config.json", "w"))
    manager = p(sys.executable, f"{HERE}/../manager/music_manager.py", "--no-window", "--once", "--config", "config.json", "--log", "events.jsonl", out="manager.txt")
    for _ in range(80):
        if "ready" in open("manager.txt").read():
            break
        time.sleep(.1)
    game = p(a.program, "replay", songs, "pcm", str(port), "1", out="replay.txt")
    time.sleep(9)
    report.update(during=where(), t1=time.time())
    if name == "held":
        sh("busctl", "--user", "call", "org.mpris.MediaPlayer2.standin", "/org/mpris/MediaPlayer2", "org.mpris.MediaPlayer2.Player", "Pause")
    if name == "killed":
        time.sleep(2)
        manager.send_signal(signal.SIGKILL)
        time.sleep(2)
        report["killed"] = where()
    report["game"] = game.wait(80)
    report["t2"] = time.time()
    if name != "killed":
        report["manager"] = manager.wait(10)
    time.sleep(1)
    report.update(after=where(), status=status(), sinks=sh("pactl", "list", "short", "sinks").count("\n"), remembered="nhl27" in "".join(open(os.path.join(d, f)).read() for d, _, fs in os.walk(os.environ["XDG_STATE_HOME"]) for f in fs))
    for x in (player, other, speakers):
        x.terminate()
    json.dump(report, open("report.json", "w"), indent=1)


def tone(w):
    return round(np.argmax(np.abs(np.fft.rfft(w[:, 0] * np.hanning(len(w))))) * RATE / len(w) / 220) * 220 if np.abs(w).max() > 1e-3 else 0


def runs(x, n=RATE // 20):
    out = []
    for i in range(0, len(x) - n + 1, n):
        t = tone(x[i:i + n])
        if out and out[-1][0] == t:
            out[-1][1] += n / RATE
        else:
            out.append([t, n / RATE])
    return [(t, round(s, 2)) for t, s in out]


p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
for n in ("program", "songs", "menu", "goal", "stop", "work"):
    p.add_argument("--" + n, required=True)
p.add_argument("--port", type=int, default=27151, help="first of four")
p.add_argument("--inside", nargs=3, help=argparse.SUPPRESS)
a = p.parse_args()
for n in ("program", "songs", "menu", "goal", "stop", "work"):
    setattr(a, n, os.path.abspath(getattr(a, n)))
if a.inside:
    os.chdir(os.path.join(a.work, a.inside[0]))
    os.environ["PWD"] = os.getcwd()             # mpv looks for files from there
    inside(a.inside[0], int(a.inside[1]), a.inside[2]); sys.exit()
if os.path.isdir(a.work) and os.listdir(a.work):
    sys.exit("the work folder must be empty")
os.makedirs(a.work + "/tones/long"); os.chdir(a.work)
shutil.copy(a.menu, "menu.blk"); shutil.copy(a.goal, "goal.blk"); shutil.copy(a.stop, "stop.blk"); shutil.copy(a.songs, "songs.json")
for f, sec, db, name in ((440, 10, 4, "440"), (660, 10, 4, "660"), (880, 10, 4, "880"), (1320, 20, 0, "1320"), (1100, 30, 0, "other"), (440, 60, 4, "long/440"), (660, 60, 4, "long/660"), (880, 60, 4, "long/880")):
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-f", "lavfi", "-i", f"sine=frequency={f}:sample_rate=48000:duration={sec}", "-af", f"volume={db}dB", "-ac", "2", f"tones/{name}.wav"], check=True)
M, G, O = "../menu.blk", "../goal.blk", "../stop.blk"
# a goal first: the player gets a few seconds to get ready, as it does while the game starts
CASES = [("stream", a.port + 0, f"{G}@900,{M}@3000,{G}@1200,{M}@3000"), ("held", a.port + 1, f"{G}@900,{M}@2000,{M}@600,{M}@1000"), ("killed", a.port + 2, f"{G}@900,{M}@2600"),
         ("whistle", a.port + 3, f"{G}@900,{O}@800+6000+800+6000+500,{O}@900")]


def case(name, port, songs):
    os.makedirs(name)
    subprocess.run([f"{HERE}/private_sound.sh", f"{name}/private", sys.executable, __file__, *[x for n in ("program", "songs", "menu", "goal", "stop", "work") for x in ("--" + n, getattr(a, n))],
                    "--inside", name, str(port), songs], stdout=open(f"{name}/private.txt", "w"), stderr=subprocess.STDOUT, timeout=110)


t = [threading.Thread(target=case, args=c) for c in CASES]
[x.start() for x in t]; [x.join() for x in t]
load = lambda c, s, l=0: np.fromfile(f"{c}/pcm.{s}.{l}.f32", "<f4").reshape(-1, 2)
rep = {c[0]: json.load(open(f"{c[0]}/report.json")) for c in CASES}
ev = lambda c: [json.loads(l) for l in open(f"{c}/events.jsonl")]

r = rep["stream"]
ok(sorted(r["before"].values()) == ["radio", "speakers"], f"before the game: the player has its own output {r['before']}")
ok(sorted(r["during"].values()) == ["nhl27_music_manager", "speakers"], f"during the game only the player is taken {r['during']}")
x = np.concatenate([load("stream", 1)[BLOCK:], load("stream", 3)[BLOCK:]]); q = runs(x)
ok(all(f in (440, 660, 880) for f, _ in q), f"menu music is the player's {q}")
ok(all(abs(s - 10) <= .1 for _, s in q[1:-1]), "over the change of songs and a goal in between: nothing lost, nothing twice, no gap")
ok({f for f, _ in runs(load("stream", 2)[BLOCK * 3:])} == {1320}, "the goal song is the file")
late = [e["missing"] for e in ev("stream") if e["event"] == "end"]; ok(not any(late), f"no sound came too late {late}")
lv = 20 * np.log10(np.sqrt(np.mean(x[3 * RATE:] ** 2))); ok(abs(lv + 11.8) < 1 and np.abs(x).max() < .95, f"as loud as the game's music ({lv:.1f} dB, files -11.8), peak {np.abs(x).max():.2f}")
s = np.fromfile("stream/speakers.f32", "<f4"); s = s[:len(s) // 2 * 2].reshape(-1, 2)
w = s[int((r["t1"] - r["t0"] + 1.5) * RATE):int((r["t2"] - r["t0"]) * RATE)]; f = np.abs(np.fft.rfft(w[:, 0])); at = lambda h: f[int((h - 5) * len(w) / RATE):int((h + 5) * len(w) / RATE)].max()
ok(at(1100) > 1000 * max(at(440), at(660), at(880)), "on the speakers: the other program, nothing of the player")
ok(r["status"] == "Paused" and sorted(r["after"].values()) == ["radio", "speakers"] and r["sinks"] == 2 and not r["remembered"], f"after the game: player paused, back on its own output, nothing left over {r['after']}")
k = [e for e in ev("held") if e["event"] == "start"]
ok([e["action"] for e in k] == [1, 1, 0, 0], f"the person pauses the player: the game's own music is back {[e['action'] for e in k]}")
r = rep["killed"]; ok(set(r["killed"].values()) == {"speakers"} and r["sinks"] == 1, "manager killed in the middle: the player is on the speakers again")
w = [load("whistle", 1)[:800 * BLOCK], load("whistle", 1)[800 * BLOCK:1600 * BLOCK], load("whistle", 1)[1600 * BLOCK:], load("whistle", 2)]
q = [runs(x[BLOCK * 60:]) for x in w]; print("      whistles:", q, [e["event"] for e in ev("whistle")])
heard = [[r for r in x if r[0] and r[1] > .05] for x in q]; ok(all(len(x) == 1 for x in heard) and [x[0][0] for x in heard][1:] == [{440: 660, 660: 880, 880: 440}[x[0][0]] for x in heard][:-1], "a new song at every whistle, also when the game only paused its own")
k = [load("whistle", 1)[n * BLOCK:] for n in (800, 1600)] + [w[3][np.argmax(np.abs(w[3][:, 0]) > 1e-3):]]; k = [tone(x[:1000]) for x in k]; ok(k == [x[0][0] for x in heard[1:]], f"and it is there with the whistle, no rest of the old one {k}")
r = rep["whistle"]; s = np.fromfile("whistle/speakers.f32", "<f4"); s = s[:len(s) // 2 * 2].reshape(-1, 2)[int((r["t0"] - r["rec"] + 3) * RATE):int((r["t2"] - r["rec"]) * RATE), 0]
n = RATE // 50; t = np.arange(n) / RATE; w = s[:len(s) // n * n].reshape(-1, n); at = lambda f: np.abs(w @ np.exp(-2j * np.pi * f * t)) / n * 2       # windows of 20 ms: whole periods of 1100, 440 ... only nearly
own = np.max([at(f) for f in (440, 660, 880)], axis=0); base = np.median(own); opened = open("whistle/player.txt").read().count("play"); leak = int((own > base + .05).sum()) * 20
ok(opened >= 3 and leak <= 60 * opened, f"a player that opens a new stream after every pause ({opened} times): {leak} ms of it on the speakers in all")
late = [e["missing"] / RATE for e in ev("whistle") if e["event"] == "end"]
ok(max(late[:-1]) < .02 and 0 < late[-1] < 3.5, f"only the song right after another one waits for the player ({late[-1]:.1f} s)")
z = [l.split(" ", 2) for l in open("whistle/replay.txt") if l.startswith("popup ")]; z = [x[2].strip() for x in z]; print("      pop-up:", z)
want = ["1320 |"] + [f"{t}.wav | Test" for t in (660, 880, 440, 660)]; ok([x for x in z if x != "|"] == want, "the pop-up names the song that can be heard, a new one at every whistle")
print(failed, "failed"); sys.exit(failed > 0)
