#!/usr/bin/env python3
"""The seam between two songs after "next" was pressed, with sound made up by the test: old = 1, new = 2. Takes a second."""
import os, sys, time; sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "manager")); sys.dont_write_bytecode = True
import player
now = [100.0]; player.time.monotonic = lambda: now[0]
bad = 0
def run(name, plan, title_at, want_cut=0.0, wait=2.5):
    """plan: (seconds, value) after 'next' was pressed; value None = no data at all"""
    global bad
    p = player.PlayerSource("auto", lambda: None); p.level = type("Same", (), {"__call__": lambda self, b: b, "cut": lambda self: None, "weight": 0})(); p.state = dict(next=True, track="a")
    p.next_track(); p.skip = (p.skip[0], now[0], None); t0 = now[0]; p.last_block = now[0]
    for sec, v in plan:
        for _ in range(round(sec * 48000 / 256)):
            now[0] += 256 / 48000
            if p.skip and p.skip[1] and not p.skip[2] and now[0] - t0 >= title_at: p.skip = (p.skip[0], p.skip[1], now[0])
            if v is None: continue
            d = bytes([v, 0]) * 512
            for b in ([d] if p.skip is None else p._skipping(d, not v)) or (): p._take(b)
            p.last_block = now[0]
    s = p.stock[::2]; old, new = s.count(1) / 2 / 48000, s.count(2) / 2 / 48000; total = sum(x for x, v in plan if v == 2)
    good = p.skip is None and old == 0 and total - new <= want_cut + .01; bad += not good
    print("ok    " if good else "FAILED", f"{name}: rest of the old song {old:.3f} s, missing of the new one {total - new:.3f} s")
run("title first, old sound runs out, then a gap", [(.1, 1), (.12, None), (3, 2)], .02, .05)
run("sound first, title 0.15 s later", [(.05, 1), (.1, 0), (3, 2)], .3)
run("false gap early, old song goes on, then silence", [(.1, 1), (.1, None), (.6, 1), (.2, 0), (3, 2)], .75)
run("no gap at all, title a little early", [(.5, 1), (3, 2)], .35, .06)
run("no gap at all, title a little late", [(.5, 1), (3, 2)], .6, .32)
run("title at once, two seconds of loading", [(.03, 1), (2, None), (3, 2)], .01)
run("silence while loading, title at the end", [(.03, 1), (1.5, 0), (3, 2)], 1.4)
print(bad, "failed"); sys.exit(bad > 0)
