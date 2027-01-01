"""The reader for packed games (packed.py) on a small made-up packed game. Needs no game. Also runs under Wine.
usage: python3 packed_test.py [--manager FOLDER]"""
import os, struct, sys, tempfile, unittest.mock as mock
sys.dont_write_bytecode = True
sys.path.insert(0, sys.argv[2] if sys.argv[1:2] == ["--manager"] else os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "manager"))
import game_archive, game_folder, game_patch, game_songs, packed
from compression import zstd

P, failed = packed.PIECE, 0


def ok(good, text):
    global failed
    failed += not good
    print("ok  " if good else "FAILED", text)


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
    files = {"Data/layout.toc": b"table" * 9, "Data/Ps5/a/cas_01.cas": bytes(range(256)) * 3000, "Patch/noise": os.urandom(P + 77), "empty": b"",
             "sce_sys/param.json": b'{"titleId": "PPSA00000", "contentVersion": "01.000.000", "titleName": "NHL 27"}'}
    pack(d, files)
    os.makedirs(at("Patch")); open(at("Patch", "own"), "wb").write(b"on the disk")
    for name, data in files.items():
        with packed.open_file(at(*name.split("/"))) as f:
            ok(f.read() == data and packed.is_file(at(*name.split("/"))), f"{name}: {len(data)} bytes")
    with packed.open_file(at("Data", "Ps5", "a", "cas_01.cas")) as f:
        big = files["Data/Ps5/a/cas_01.cas"]
        ok(all((f.seek(p), f.read(n))[1] == big[p:p + n] for p, n in ((0, 8), (P - 3, 9), (P, P), (2 * P - 1, 2), (len(big) - 5, 99), (len(big), 5))), "parts of a file, also over the end of a piece")
    ok(packed.open_file(at("Patch", "own")).read() == b"on the disk", "a file that is not packed")
    open(at("Patch", "noise"), "wb").write(b"newer")
    ok(packed.open_file(at("Patch", "noise")).read() == b"newer", "a file on the disk wins")
    ok(error(lambda: packed.open_file(at("Data", "nothing"))) == "FileNotFoundError" and not packed.is_file(at("Data", "nothing")), "a file that is nowhere")
    ok(all(os.path.normpath(game_songs.find_game(x) or "") == os.path.normpath(d) for x in (d, at("Patch"), d + "/", d.replace(os.sep, "/"))), "the game is found from its folder and from one in it, also with / on Windows")
    ok(game_songs.game_version(d) == "PPSA00000 01.000.000" and game_patch.about(d) == ("PPSA00000", "01.000.000"), "its version, also when param.json is packed")
    w = game_folder.why_not_read
    ok(w(d, "A part of the game could not be read.") == game_folder.PACKED and w(d, "No music was found in this version of the game.").startswith("No music"), "only damage is called damage, another version is not")
    with mock.patch("packed.can_unpack", lambda: False):
        try: game_archive.Game(d); said = ""
        except game_archive.GameError as e: said = str(e)
    ok(said == game_archive.NO_ZSTD, "an older Python without zstandard is named")
    real = open
    def shut(p, *x, **y):
        if str(p).endswith("ampr_zstd-000.pak"): raise PermissionError(13, "Access is denied", p)
        return real(p, *x, **y)
    with mock.patch("builtins.open", shut): ok(w(d, "A part of the game could not be read.") == game_folder.CLOSED, "a pak that may not be opened")
    os.truncate(at("ampr_zstd-000.pak"), 70); ok(error(lambda: packed.open_file(at("Data", "layout.toc")).read()) is not None, "a pak with its end missing")
    os.remove(at("ampr_zstd-000.pak")); ok(error(lambda: packed.open_file(at("Data", "layout.toc")).read()) is not None, "a pak that is missing")
    open(at("ampr_zstd.index"), "wb").write(b"no index" * 50); ok(not packed.is_file(at("Data", "layout.toc")) and game_folder.why(d) == game_folder.PACKED, "a damaged index")
print(failed, "failed")
sys.exit(failed > 0)
