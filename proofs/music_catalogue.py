#!/usr/bin/env python3
"""Catalogue of NHL 27 music and goal horns (read-only): every wave with its streams, and what each playlist / music asset points at.
usage: python3 -I music_catalogue.py --tools READERS --root GAME --index INDEX.tsv --out OUT.json
Only facts are written (names, lengths, codec, ids); no audio leaves the game folder."""
import argparse, json, os, re, struct, sys
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from audio_index import streams, CODECS


def sections(b):
    p, out = 12, {}
    while p + 8 <= len(b):
        n = struct.unpack_from("<I", b, p + 4)[0]
        out[b[p:p + 4]] = b[p + 8:p + 8 + n]
        p += 8 + n + (n & 1)
    return out


def efix(b):
    """-> (own partition id, [imported partition ids in list order], [import index per pointer])"""
    e = sections(b)[b"EFIX"]
    own, p = e[:16], 16
    u = lambda: struct.unpack_from("<I", e, p)[0]
    n = u(); p += 4 + 16 * n      # type ids
    n = u(); p += 4 + 4 * n       # type signatures
    p += 4                        # exported instances
    n = u(); p += 4 + 4 * n       # instance offsets
    n = u(); p += 4 + 4 * n       # pointer offsets
    n = u(); p += 4 + 4 * n       # resource reference offsets
    n = u(); p += 4
    imp = [e[p + 32 * i:p + 32 * i + 16] for i in range(n)]
    return own, imp


def main():
    a = argparse.ArgumentParser()
    for n in ("tools", "root", "index", "out"):
        a.add_argument("--" + n, required=True)
    a = a.parse_args(); sys.path.insert(0, a.tools)
    import fbtoc, fbcas, fblegacy
    cr, cm = fbtoc.CasReader(fbtoc.Layout(a.root)), fblegacy.ChunkMap(a.root, 1)
    rows = {}
    for line in open(a.index):
        f = line.rstrip("\n").split("\t")
        if f[4] == "ebx" and (f[5].startswith("sound/music_fb/") or f[5] == "sound/sfx_fb/arena/goalhorn/nhl_audio_goalhorn_wave"):
            rows[f[5]] = f
    names, data = {}, {}
    for n, f in rows.items():
        b = fbcas.decompress(cr.read(fbtoc.Loc(int(f[8]), int(f[9], 16), int(f[10]), int(f[11]), int(f[12]))))
        try:
            own, imp = efix(b)
        except Exception as e:
            print("efix", n, e); continue
        names[own] = n; data[n] = (b, imp)
    waves, lists = {}, {}
    for n, (b, imp) in sorted(data.items()):
        ids, i = [], 0
        while i + 16 <= len(b):
            g = b[i:i + 16]
            if any(g) and g not in ids and cm.get(g):
                ids.append(g); i += 16
            else:
                i += 1
        s = []
        for g in ids:
            loc = cm.get(g)[2]
            d = fbcas.decompress(cr.read(loc))
            for off, ln, h in streams(d):
                s.append(dict(chunk=g.hex(), off=off, bytes=ln, codec=CODECS.get(h["codec"], str(h["codec"])), ch=h["ch"], rate=h["rate"], sec=round(h["samples"] / h["rate"], 2)))
        if s:
            waves[n] = s
        t = [names[x] for x in imp if x in names]
        if t:
            lists[n] = t
    json.dump(dict(waves=waves, refs=lists), open(a.out, "w"), indent=1)
    print(len(waves), "waves with audio,", sum(len(v) for v in waves.values()), "streams,", len(lists), "assets with references")


if __name__ == "__main__":
    main()
