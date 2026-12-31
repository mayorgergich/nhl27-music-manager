#!/usr/bin/env python3
"""Can a song be recognised from the compressed frames the game hands to the decoder? (read-only, writes numbers only)
For every ATRAC9 music stream: how many superframes from the start until the run of frames is unique among all music.
usage: python3 -I recognise.py --tools READERS --root GAME --catalogue notes/music-catalogue.json"""
import argparse, collections, hashlib, json, os, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from audio_index import streams
from sps_atrac9 import split

FRAMES = 750   # 4 seconds


def main():
    a = argparse.ArgumentParser()
    for n in ("tools", "root", "catalogue"):
        a.add_argument("--" + n, required=True)
    a = a.parse_args(); sys.path.insert(0, a.tools)
    import fbtoc, fbcas, fblegacy
    cr, cm = fbtoc.CasReader(fbtoc.Layout(a.root)), fblegacy.ChunkMap(a.root, 1)
    waves = json.load(open(a.catalogue))["waves"]
    chunks = {s["chunk"]: n for n, v in waves.items() for s in v}
    pre, bad = {}, 0
    for g, name in chunks.items():
        d = fbcas.decompress(cr.read(cm.get(bytes.fromhex(g))[2]))
        for off, ln, h in streams(d):
            try:
                cfg, fr, n = split(d[off:off + ln])
            except Exception:
                bad += 1; continue
            for i, f in enumerate(fr):
                pre[(name, off, i)] = f[:FRAMES]
    print("sub-streams", len(pre), "unreadable", bad)
    whole = collections.defaultdict(list)
    for k, f in pre.items():
        whole[hashlib.md5(b"".join(f)).digest()].append(k)
    groups = [v for v in whole.values() if len(v) > 1]
    silent = [v for v in groups if len(set(pre[v[0]])) <= 3]
    print("distinct openings", len(whole), "| groups sharing the same first 4 s", len(groups), "of which constant/silent", len(silent))
    for v in groups[:0]:
        print("   ", len(v), "constant" if v in silent else "same audio", [x[0].split("/")[-1] + f"@{x[1]}#{x[2]}" for x in v][:3])
    where = lambda k: "/".join(k[0].split("/")[2:-1])
    pairs = collections.Counter(tuple(sorted({where(x) for x in v})) for v in groups)
    for p, c in pairs.most_common():
        print("   shared", c, p)
    # frames needed
    need, alive, h = {}, {v[0]: hashlib.md5() for v in whole.values()}, None
    for i in range(FRAMES):
        c = collections.Counter(); cur = {}
        for k, m in alive.items():
            if i < len(pre[k]):
                m.update(pre[k][i])
            cur[k] = m.digest(); c[cur[k]] += 1
        for k in [k for k in alive if c[cur[k]] == 1]:
            need[k] = i + 1; del alive[k]
        if not alive:
            break
    v = sorted(need.values())
    print("frames until unique: median", v[len(v) // 2], "95 %", v[int(len(v) * .95)], "max", v[-1], "| unresolved", len(alive))
    print("one frame = 5.33 ms; max =", round(v[-1] * 256 / 48000 * 1000), "ms")
    # frame seen anywhere: single-frame lookup, first 4 s only
    one = collections.Counter()
    for v in whole.values():
        for f in set(pre[v[0]]):
            one[f] += 1
    t = sum(one.values()); print("single frames found in more than one song:", sum(x for x in one.values() if x > 1), "of", t)


main()
