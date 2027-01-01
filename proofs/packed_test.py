"""The reader for packed games (packed.py) on a small made-up packed game. Needs no game. python3 packed_test.py"""
import os, struct, sys, tempfile
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "manager"))
import packed
from compression import zstd

P, failed = packed.PIECE, 0


def ok(good, text):
    global failed
    failed += not good
    print("ok  " if good else "FAIL", text)


def pack(folder, files):
    """Writes ampr_zstd.index and two paks: pieces that get smaller are compressed, the others stored as they are."""
    paks, table, pieces = [bytearray(b"AMPRZDT1" + bytes(56)) for _ in range(2)], [], []
    for name, data in files.items():
        table.append((packed._key(name), len(data), len(pieces)))
        for at in range(0, len(data), P):
            part = data[at:at + P]
            small = zstd.compress(part.ljust(P, b"\0"))
            stored, n = (small, 1) if len(small) < len(part) else (part, 0)
            pak = len(pieces) % 2
            pieces.append(n << 62 | len(stored) - 1 << 44 | pak << 32 | len(paks[pak]))
            paks[pak] += stored
    head = bytearray(0x80)
    head[:8] = b"AMPRZPK1"
    struct.pack_into("<I", head, 0x14, 2)
    struct.pack_into("<4Q", head, 0x28, len(table), len(pieces), 0x80, 0x80 + 32 * len(table))
    with open(os.path.join(folder, "ampr_zstd.index"), "wb") as f:
        f.write(head + b"".join(struct.pack("<QQIIQ", *t, 0, 0) for t in sorted(table)) + struct.pack(f"<{len(pieces)}Q", *pieces))
    for i, b in enumerate(paks):
        with open(os.path.join(folder, f"ampr_zstd-{i:03d}.pak"), "wb") as f:
            f.write(b)


def error(step):
    try:
        step()
    except OSError as e:
        return type(e).__name__
    return None


with tempfile.TemporaryDirectory() as d:
    at = lambda *n: os.path.join(d, *n)
    files = {"Data/layout.toc": b"table" * 9, "Data/Ps5/a/cas_01.cas": bytes(range(256)) * 3000, "Patch/noise": os.urandom(P + 77), "empty": b""}
    pack(d, files)
    os.makedirs(at("Patch")); open(at("Patch", "own"), "wb").write(b"on the disk")
    for name, data in files.items():
        with packed.open_file(at(*name.split("/"))) as f:
            ok(f.read() == data and packed.is_file(at(*name.split("/"))) and packed.stamp(at(*name.split("/")))[0] == len(data), f"{name}: {len(data)} bytes")
    with packed.open_file(at("Data", "Ps5", "a", "cas_01.cas")) as f:
        big = files["Data/Ps5/a/cas_01.cas"]
        ok(all((f.seek(p), f.read(n))[1] == big[p:p + n] for p, n in ((0, 8), (P - 3, 9), (P, P), (2 * P - 1, 2), (len(big) - 5, 99), (len(big), 5))), "parts of a file, also over the end of a piece")
    ok(packed.open_file(at("Patch", "own")).read() == b"on the disk", "a file that is not packed")
    open(at("Patch", "noise"), "wb").write(b"newer")
    ok(packed.open_file(at("Patch", "noise")).read() == b"newer", "a file on the disk wins")
    ok(error(lambda: packed.open_file(at("Data", "nothing"))) == "FileNotFoundError" and not packed.is_file(at("Data", "nothing")), "a file that is nowhere")
    os.truncate(at("ampr_zstd-000.pak"), 70); ok(error(lambda: packed.open_file(at("Data", "layout.toc")).read()) is not None, "a pak with its end missing")
    os.remove(at("ampr_zstd-000.pak")); ok(error(lambda: packed.open_file(at("Data", "layout.toc")).read()) is not None, "a pak that is missing")
    open(at("ampr_zstd.index"), "wb").write(b"no index" * 50); ok(not packed.is_file(at("Data", "layout.toc")), "a damaged index")
print(failed, "failed")
sys.exit(failed > 0)
