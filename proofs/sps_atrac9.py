#!/usr/bin/env python3
"""Decode an EA SPS / ATRAC9 stream with ffmpeg: usage python3 -I sps_atrac9.py IN.sps OUT_PREFIX  (one WAV per stereo pair)."""
import os, subprocess, sys
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "manager"))
from game_files import config, riff, split

if __name__ == "__main__":
    cfg, streams, n = split(open(sys.argv[1], "rb").read())
    for i, ((raw, c), fr) in enumerate(zip(cfg, streams)):
        kbps = c["bytes"] * 8 * c["rate"] / (c["frame"] * c["per"]) / 1000
        print(f"stream {i}: config {raw.hex()} {c} {kbps:.0f} kbit/s superframes={len(fr)} samples={n}")
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "wav", "-i", "pipe:0", f"{sys.argv[2]}.{i}.wav"], input=riff(raw, c, fr, n), check=True)
