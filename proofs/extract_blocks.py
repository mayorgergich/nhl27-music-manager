#!/usr/bin/env python3
"""Write the compressed blocks of one song from the player's own game for `music_swap_tests replay` (offline proof, keep the result private).
usage: python3 -I extract_blocks.py --tools READERS --root GAME --catalogue notes/music-catalogue.json --song PLACE#INDEX --out FILE"""
import argparse, json, os, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from audio_index import streams
from sps_atrac9 import split

a = argparse.ArgumentParser()
for n in ("tools", "root", "catalogue", "song", "out"):
    a.add_argument("--" + n, required=True)
a = a.parse_args(); sys.path.insert(0, a.tools)
import fbtoc, fbcas, fblegacy
cr, cm = fbtoc.CasReader(fbtoc.Layout(a.root)), fblegacy.ChunkMap(a.root, 1)
name, index = a.song.rsplit("#", 1)
parts = [d[off:off + ln] for chunk in dict.fromkeys(s["chunk"] for s in json.load(open(a.catalogue))["waves"][name])
         for d in [fbcas.decompress(cr.read(cm.get(bytes.fromhex(chunk))[2]))] for off, ln, _ in streams(d)]
cfg, layers, _ = split(parts[int(index)])
with open(a.out, "wb") as f:
    f.write(struct.pack("<II", len(layers), len(layers[0])))
    for (raw, _), l in zip(cfg, layers):
        f.write(raw + b"".join(l))
print(len(layers), "layers", len(layers[0]), "blocks")
