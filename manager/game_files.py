"""Reads single songs from the player's own copy of the game (read-only), for the songs that stand in for one that is switched off.
The song list knows where each song lies: [file, where its first block begins, what to leave out there, length]."""
import os, struct
import packed

RATES = [11025, 12000, 16000, 22050, 24000, 32000, 44100, 48000, 44100, 48000, 64000, 88200, 96000, 128000, 176400, 192000]
FRAME_LOG2 = [6, 6, 7, 7, 7, 8, 8, 8, 6, 6, 7, 7, 7, 8, 8, 8]
CHANNELS = [1, 2, 2, 6, 8, 4]
BLOCK = 0x40000                 # the game's files are made of blocks of this size, each with a head of 8 bytes


def place(offset, inside):
    """Where a song begins: its block in the file, and its place in the block."""
    return offset + inside // BLOCK * (BLOCK + 8), inside % BLOCK


def read(root, where):
    """The compressed sound of one song. ValueError: not the version of the game that the list was made from."""
    name, at, skip, size = where
    out = bytearray()
    with packed.open_file(os.path.join(root, *name.split("/"))) as f:
        f.seek(at)
        while len(out) < skip + size:
            head = f.read(8)
            if len(head) < 8 or head[4] & 0x7F:         # music is stored as it is; anything else is not music
                raise ValueError("not a song")
            part = f.read((head[5] & 15) << 16 | int.from_bytes(head[6:8], "big"))
            if not part:
                raise ValueError("not a song")
            out += part
    if out[skip] != 0x48:
        raise ValueError("not a song")
    return bytes(out[skip:skip + size])


def config(c):
    v = int.from_bytes(c, "big")
    sr, ch, fb, sf = v >> 20 & 15, v >> 17 & 7, (v >> 5 & 2047) + 1, v >> 3 & 3
    return dict(rate=RATES[sr], ch=CHANNELS[ch], frame=1 << FRAME_LOG2[sr], bytes=fb << sf, per=1 << sf)


def split(b):
    """-> (configs, [superframe list per stream], samples)"""
    n = struct.unpack_from(">I", b, 8)[0] & 0x0FFFFFFF
    ch = (b[5] >> 2) + 1
    p = int.from_bytes(b[1:4], "big")
    cfg, out, first = [], [], True
    while b[p] == 0x44:
        size = int.from_bytes(b[p + 1:p + 4], "big")
        d = b[p + 8:p + size]
        q = 0
        if first:
            assert d[0] == 0 and d[1] == 0xFE, "no ATRAC9 config"
            q, got = 1, 0
            while got < ch:
                c = config(d[q:q + 4]); cfg.append((d[q:q + 4], c)); got += c["ch"]; q += 4
            out = [[] for _ in cfg]
            first = False
        step = 1 + sum(c["bytes"] for _, c in cfg)
        while q + step <= len(d):
            assert d[q] == 1, d[q]
            q += 1
            for i, (_, c) in enumerate(cfg):
                out[i].append(d[q:q + c["bytes"]]); q += c["bytes"]
        p += size
    return cfg, out, n


def riff(raw, c, frames, n):
    """RIFF/WAVE wrapper that FFmpeg knows as ATRAC9 (WAVEFORMATEXTENSIBLE)."""
    guid = bytes.fromhex("d242e147ba368d4d88fc61654f8c836c")
    spf = c["frame"] * c["per"]
    fmt = struct.pack("<HHIIHHHHI", 0xFFFE, c["ch"], c["rate"], c["rate"] * c["bytes"] // spf, c["bytes"], 0, 34, spf, 3 if c["ch"] == 2 else 4)
    fmt += guid + struct.pack("<I", 1) + raw + struct.pack("<I", 0)
    fact = struct.pack("<III", n, 0, 0)
    data = b"".join(frames)
    body = b"WAVEfmt " + struct.pack("<I", len(fmt)) + fmt + b"fact" + struct.pack("<I", 12) + fact + b"data" + struct.pack("<I", len(data)) + data
    return b"RIFF" + struct.pack("<I", len(body)) + body


def song(root, where):
    """One song as a WAV file for FFmpeg (its main layer, still compressed)."""
    cfg, layers, n = split(read(root, where))
    return riff(*cfg[0], layers[0], n)
