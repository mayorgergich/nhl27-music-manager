#!/usr/bin/env python3
"""Read-only survey of NHL 27 music assets in a game dump (proof tool, phase 1).

usage: python3 -I audio_index.py --tools FROSTBITE_READERS --root GAME_FOLDER --index INDEX.tsv --match REGEX [--out DIR] [--limit N]
INDEX.tsv = the ebx/res list from fbindex.py. For every matching NewWaveAsset ebx: finds the audio chunks (16-byte ids that the chunk
tables know), reads each stream header, and with --out saves the raw streams for the decode test.
"""
import argparse, os, re, struct, sys

CODECS = {2: "PCM16BE", 4: "EA-XAS", 5: "EALayer3v1", 6: "EALayer3v2P", 7: "EALayer3v2S", 11: "MP3", 12: "Opus", 13: "ATRAC9", 14: "OpusMS", 15: "OpusMSu"}


def header(b, p=0):
    """EA SPS 'H' block: u24 size, codec, channels, rate, flags + sample count."""
    if len(b) < p + 12 or b[p] != 0x48:
        return None
    w = struct.unpack_from(">I", b, p + 8)[0]
    return dict(size=int.from_bytes(b[p + 1:p + 4], "big"), codec=b[p + 4] & 15, hi=b[p + 4] >> 4, ch=(b[p + 5] >> 2) + 1,
                rate=struct.unpack_from(">H", b, p + 6)[0], flags=w >> 28, samples=w & 0x0FFFFFFF)


def streams(b):
    p = 0
    while True:
        h = header(b, p)
        if not h:
            return
        q = p + h["size"]
        while q + 4 <= len(b):
            t, n = b[q], int.from_bytes(b[q + 1:q + 4], "big")
            if n < 4 or t not in (0x44, 0x45):
                break
            q += n
            if t == 0x45:
                break
        yield p, q - p, h
        if q <= p or q >= len(b):
            return
        p = q


def main():
    a = argparse.ArgumentParser()
    for n in ("tools", "root", "index", "match"):
        a.add_argument("--" + n, required=True)
    a.add_argument("--out"); a.add_argument("--limit", type=int, default=0)
    a = a.parse_args()
    sys.path.insert(0, a.tools)
    import fbtoc, fbcas, fblegacy
    cr = fbtoc.CasReader(fbtoc.Layout(a.root))
    cm = fblegacy.ChunkMap(a.root, 1)
    rx, seen, n = re.compile(a.match), {}, 0
    for line in open(a.index):
        f = line.rstrip("\n").split("\t")
        if f[4] == "ebx" and rx.search(f[5]):
            seen[f[5]] = f
    for name, f in sorted(seen.items()):
        if a.limit and n >= a.limit:
            break
        n += 1
        raw = cr.read(fbtoc.Loc(int(f[8]), int(f[9], 16), int(f[10]), int(f[11]), int(f[12])))
        ebx = fbcas.decompress(raw)
        ids, i = [], 0
        while i + 16 <= len(ebx):
            g = ebx[i:i + 16]
            if g not in ids and any(g) and cm.get(g):
                ids.append(g); i += 16
            else:
                i += 1
        print(f"{name}  ebx={len(ebx)}B chunks={len(ids)}")
        for g in ids:
            data = fbcas.decompress(cr.read(cm.get(g)[2]))
            for off, ln, h in streams(data):
                print(f"   {g.hex()} +{off} {ln}B {CODECS.get(h['codec'], h['codec'])} {h['ch']}ch {h['rate']}Hz {h['samples'] / max(1, h['rate']):.2f}s flags={h['flags']} hi={h['hi']}")
                if a.out:
                    os.makedirs(a.out, exist_ok=True)
                    open(os.path.join(a.out, f"{name.rsplit('/', 1)[-1]}.{off}.sps"), "wb").write(data[off:off + ln])


if __name__ == "__main__":
    main()
