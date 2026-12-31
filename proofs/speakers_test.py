#!/usr/bin/env python3
"""Listening to a song: 3 s of a tone go to the speakers as the window does it. Run it with private_sound.sh, or it can be heard.
usage: python3 speakers_test.py"""
import array, math, os, sys, time
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "manager"))
from speakers import BUFFER, FRAME, RATE, Speakers
data = array.array("h", [v for i in range(RATE * 3) for v in [int(16000 * math.sin(i / 7))] * 2]).tobytes()
s = Speakers().start(); begin, longest = time.monotonic(), 0.0
while data or s.bytesFree() < s.bufferSize():
    n = min(s.bytesFree(), len(data)) // FRAME * FRAME
    if n:
        t = time.monotonic(); s.write(data[:n]); longest = max(longest, time.monotonic() - t); data = data[n:]
    time.sleep(.05)
took = time.monotonic() - begin; s.stop(); good = 2.8 < took < 3.6 and longest < .05
print("ok    " if good else "FAILED", f"3 s of sound took {took:.2f} s, the window waited at most {longest * 1000:.0f} ms"); sys.exit(not good)
