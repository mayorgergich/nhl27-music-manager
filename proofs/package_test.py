#!/usr/bin/env python3
"""The finished package with a stand-in game: does a file of the player's come out, does silence, does a line without a setting stay with the game?
usage: python3 package_test.py --work EMPTY_FOLDER --songs songs.json [--no-ffmpeg] -- THE PACKAGE AND ITS OPTIONS   ({config} is the settings file, under Wine as Z:\\...)"""
import argparse, json, math, os, struct, subprocess, sys, time, wave
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import numpy as np
from standin import Game, failed, ok
a = argparse.ArgumentParser(); a.add_argument("--work", required=True); a.add_argument("--songs", required=True); a.add_argument("--port", type=int, default=27951); a.add_argument("--no-ffmpeg", action="store_true"); a.add_argument("command", nargs="+"); a = a.parse_args()
work = os.path.join(os.path.abspath(a.work), "Musik für mich"); os.makedirs(work); songs = json.load(open(a.songs))
with wave.open(work + "/tone.wav", "wb") as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(48000); w.writeframes(b"".join(struct.pack("<hh", *[int(12000 * math.sin(i * 2 * math.pi * 1000 / 48000))] * 2) for i in range(48000 * 20)))
json.dump(songs, open(work + "/songs.json", "w")); json.dump(dict(port=a.port, volumes=2, events={"menu": dict(source="song", path="tone.wav"), "stoppage": dict(source="silent")}), open(work + "/config.json", "w"))
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "manager")); from music_manager import keys_of
place = {}
for s in songs["songs"]:
    k = keys_of(s["places"]); place.setdefault(k[-1] if len(k) == 1 else None, s["id"])
wine = any("wine" in c for c in a.command); conf = work + "/config.json"; conf = "Z:" + conf.replace("/", "\\") if wine else conf
p = subprocess.Popen([c.replace("{config}", conf) for c in a.command], stdout=open(work + "/out.txt", "w"), stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL)
try:
    end = time.monotonic() + 40; import socket
    while time.monotonic() < end and p.poll() is None and "ready, waiting" not in open(work + "/out.txt", errors="replace").read():
        time.sleep(.2)
    g = Game(a.port); end = time.monotonic() + 15
    while time.monotonic() < end and not (g.rules and (a.no_ffmpeg or g.cues)):
        time.sleep(.1)
    r = lambda e: g.rules.get(place[e], (0, 0))[0]
    ok(r("stoppage") == 2, "silence: the game is told to be silent"); ok(r("menu-theme") == 0, "a line without a setting stays with the game")
    if a.no_ffmpeg:
        ok(r("menu") == 0, "without FFmpeg a file is not played, and the game's own song stays")
    else:
        v = g.start(place["menu"]); time.sleep(4); g.end(v); x = np.frombuffer(b"".join(d for _, d in v["heard"][25:175]), "<i2").reshape(-1, 2)[:, 0] / 32768
        f = np.argmax(np.abs(np.fft.rfft(x))) * 48000 / max(1, len(x)); db = 10 * np.log10(np.mean(x ** 2) + 1e-9); ok(v["own"] and abs(f - 1000) < 5 and db > -30 and v["missing"] < 4800, f"the file is heard: {f:.0f} Hz, {db:.0f} dB, {v['missing'] / 48:.0f} ms missing")
finally:
    p.terminate()
    try: p.wait(8)
    except subprocess.TimeoutExpired: p.kill()
print(f"{len(failed)} failed"); sys.exit(bool(failed))
