#!/usr/bin/env python3
"""Write matching ebx/res assets to a folder (read-only on the game): --tools --root --index --match --out"""
import argparse, os, re, sys
a = argparse.ArgumentParser()
for n in ("tools", "root", "index", "match", "out"): a.add_argument("--" + n, required=True)
a = a.parse_args(); sys.path.insert(0, a.tools)
import fbtoc, fbcas
cr = fbtoc.CasReader(fbtoc.Layout(a.root)); rx = re.compile(a.match); seen = {}
for line in open(a.index):
    f = line.rstrip("\n").split("\t")
    if f[4] in ("ebx", "res") and rx.search(f[5]): seen[f[4], f[5]] = f
os.makedirs(a.out, exist_ok=True)
for (k, n), f in sorted(seen.items()):
    d = fbcas.decompress(cr.read(fbtoc.Loc(int(f[8]), int(f[9], 16), int(f[10]), int(f[11]), int(f[12]))))
    open(os.path.join(a.out, n.replace("/", "__") + "." + k), "wb").write(d)
    print(k, len(d), n)
