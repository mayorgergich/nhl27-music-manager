"""Read-only access to the archives of the player's own NHL 27 folder. Nothing here writes to it.
The folder has `Data` and, when the game was updated, `Patch`; each has a `layout.toc`, tables (*.toc) and archives (cas_NN.cas). What the patch has wins.
Older data files (lists, texts) lie in archive chunks that one file list names: `Game.read(name)`."""
import array, os, struct, sys, uuid, zlib
from xml.etree import ElementTree
import packed

SIGNED, SIGNATURE = b"\x00\xd1\xce\x01", 0x22C          # a table can have a signature in front
LAYERS = ("Data", "Patch")
FILE_LIST = "globals/chunkfilecollector"


NO_ZSTD = "Python 3.14 or the package zstandard is needed."


class GameError(Exception):
    """This folder or this version of the game cannot be read. The text is for the player."""


def unzstd(data):
    try:
        from compression import zstd            # Python 3.14
        return zstd.decompress(data)
    except ImportError:
        try:
            import zstandard                    # before that: a package
        except ImportError:
            raise GameError(NO_ZSTD) from None
        return zstandard.ZstdDecompressor().decompressobj().decompress(data)


def blocks(data):
    """The parts an asset is stored in: (kind of compression, sound or data as stored)."""
    p = 0
    while p + 8 <= len(data):
        _, kind, high, size = struct.unpack_from(">IBBH", data, p)
        size |= (high & 15) << 16
        yield kind & 0x7F, data[p + 8:p + 8 + size]
        p += 8 + size


def unpack(data):
    out = []
    for kind, part in blocks(data):
        if kind not in (0, 2, 15):
            raise GameError(f"This version of the game is packed in a way that is not known yet ({kind}).")
        out.append(part if kind == 0 else zlib.decompress(part) if kind == 2 else unzstd(part))
    return b"".join(out)


# --- layout.toc: a tree of named values

def _number(b, p):
    out = shift = 0
    while True:
        out |= (b[p] & 0x7F) << shift; shift += 7; p += 1
        if not b[p - 1] & 0x80:
            return out, p


def _value(b, p, kind):
    if kind in (1, 2):
        size, p = _number(b, p); end, items = p + size, []
        while p < end and b[p]:
            name, value, p = _entry(b, p); items.append((name, value))
        return [v for _, v in items] if kind == 1 else dict(items), end
    if kind == 6:
        return bool(b[p]), p + 1
    if kind in (7, 0x13):
        size, p = _number(b, p); raw = bytes(b[p:p + size])
        return raw.rstrip(b"\0").decode("utf-8", "replace") if kind == 7 else raw, p + size
    if kind in (8, 9, 11, 12):
        form = {8: "<i", 9: "<q", 11: "<f", 12: "<d"}[kind]
        return struct.unpack_from(form, b, p)[0], p + struct.calcsize(form)
    if kind == 15:
        return uuid.UUID(bytes_le=bytes(b[p:p + 16])), p + 16
    if kind == 16:
        return bytes(b[p:p + 20]), p + 20
    raise GameError("This version of the game has a layout that is not known yet.")


def _entry(b, p):
    tag, name, p = b[p], None, p + 1
    if not tag & 0x80:
        end = b.index(b"\0", p); name, p = b[p:end].decode("utf-8", "replace"), end + 1
    value, p = _value(b, p, tag & 31)
    return name, value, p


# --- tables

def table(path):
    with packed.open_file(path) as f:
        b = f.read()
    return b[SIGNATURE:] if b[:4] == SIGNED else b


def places(toc, at):
    """Where the parts of a bundle lie: (layer, folder, archive, offset, size). The first is the list of their names."""
    h = struct.unpack_from(">5I", toc, at)
    p, here, out = at + h[4], None, []
    for flag in toc[at + h[2]:at + h[2] + h[3]]:
        if flag & 0x80 or here is None:
            here = struct.unpack_from(">HIH", toc, p); p += 8
        out.append((*here, *struct.unpack_from(">II", toc, p))); p += 8
    return out


def names(listing):
    """(place in the bundle, "ebx" or "res", name) of the assets in a bundle."""
    b = listing[4:]
    magic, total, ebx, res, _, strings = struct.unpack_from("<6I", b, 0)
    if magic != 0x9D798ED6:
        raise GameError("This version of the game has bundles that are not known yet.")
    for i in range(ebx + res):
        at = strings + struct.unpack_from("<I", b, 32 + 20 * total + 8 * i)[0]
        yield i + 1, "ebx" if i < ebx else "res", b[at:b.index(b"\0", at)].decode("utf-8", "replace")


class BundleNames:
    """The names of the bundles in a table. They are written in a code of their own, short for common letters."""

    def __init__(self, toc, h):
        self.raw, self.codes = None if h[11] & 4 else toc[h[8]:], {}
        if self.raw is not None:
            return
        words = array.array("I", toc[h[8]:h[8] + 4 * h[12]])
        if sys.byteorder == "little":
            words.byteswap()
        self.bits, self.tree = words.tobytes() + bytes(8), struct.unpack_from(f">{h[13]}i", toc, h[14])
        todo = [(len(self.tree) // 2 - 1, 0, 0)]
        while todo:
            node, code, size = todo.pop()
            if node < 0:
                self.codes[chr(-1 - node)] = (code, size)
            else:
                todo += [(self.tree[2 * node + b], code | b << size, size + 1) for b in (0, 1)]

    def starting(self, offsets, start):
        """[(number, name)] of the names that begin so. Only those are decoded."""
        if self.raw is not None:
            all_ = ((i, self.raw[o:self.raw.index(b"\0", o)].decode("latin-1")) for i, o in enumerate(offsets))
            return [(i, n) for i, n in all_ if n.startswith(start)]
        want = size = 0
        for c in start:
            code, n = self.codes.get(c, (0, 0))
            if not n:
                return []
            want, size = want | code << size, size + n
        mask, wide = (1 << size) - 1, size // 8 + 2
        return [(i, self.decode(o)) for i, o in enumerate(offsets) if int.from_bytes(self.bits[o >> 3:(o >> 3) + wide], "little") >> (o & 7) & mask == want]

    def decode(self, bit):
        out = []
        while True:
            node = len(self.tree) // 2 - 1
            while node >= 0:
                node = self.tree[2 * node + (self.bits[bit >> 3] >> (bit & 7) & 1)]; bit += 1
            if node == -1:
                return "".join(out)
            out.append(chr(-1 - node))


class Game:
    def __init__(self, root):
        self.root, self.folders, self.tables, self.open, self.last = root, {}, [], {}, (None, b"")
        if packed.is_packed(root) and not packed.can_unpack():
            raise GameError(NO_ZSTD)
        for layer, name in enumerate(LAYERS):
            path = os.path.join(root, name, "layout.toc")
            if packed.is_file(path):
                tree = _entry(table(path), 0)[1]
                self.folders.update({c["persistentIndex"] & 0xFFFFFFFF: c["name"] for c in tree["installManifest"]["installChunks"]})
                self.tables += [(layer, s["name"], os.path.join(root, name, *(s["name"] + ".toc").split("/"))) for s in tree["superBundles"]]
        self.tables = [t for t in self.tables if packed.is_file(t[2])]
        if not self.tables:
            raise GameError("This is not the folder of the game.")
        self.chunks, listed = {}, None          # id -> (layer, place)
        for layer, name, path in self.tables:
            b = table(path); h = struct.unpack_from(">15I", b, 0)
            if h[0] != 0x3C:
                raise GameError("This version of the game has tables that are not known yet.")
            for at in range(h[4], h[4] + 20 * h[5], 20):
                key = b[at:at + 16][::-1]
                if key not in self.chunks or layer >= self.chunks[key][0]:
                    self.chunks[key] = (layer, struct.unpack_from(">HIHII", b, h[6] + (struct.unpack_from(">I", b, at + 16)[0] & 0xFFFFFF) * 4))
            if name.endswith("/globals"):
                for i in range(h[2]):
                    parts = places(b, struct.unpack_from(">Q", b, h[1] + 16 * i + 8)[0])
                    for n, kind, asset in names(self.stored(parts[0])):
                        if kind == "ebx" and asset == FILE_LIST and (listed is None or layer >= listed[0]):
                            listed = (layer, parts[n])
        self.files = self.file_list(self.chunk(unpack(self.stored(listed[1]))[0x60:0x70])) if listed else {}

    @staticmethod
    def file_list(d):
        count, files = struct.unpack_from("<IQ", d, 0x0C); ids, strings, offsets = struct.unpack_from("<QQQ", d, 0x30); out = {}
        for i, o in enumerate(struct.unpack_from(f"<{count}I", d, offsets)):
            start, size, chunk = struct.unpack_from("<3I", d, files + 28 * i + 16)
            out[d[strings + o:d.index(b"\0", strings + o)].decode("utf-8", "replace")] = (d[ids + 16 * chunk:ids + 16 * chunk + 16], start, size)
        return out

    def archive(self, place):
        """The archive of a place, as a path in the game's folder."""
        return f"{LAYERS[place[0]]}/Ps5/{self.folders[place[1]]}/cas_{place[2]:02d}.cas"

    def stored(self, place):
        """What lies there, still packed."""
        name = self.archive(place)
        if name not in self.open:
            self.open[name] = packed.open_file(os.path.join(self.root, *name.split("/")))
        self.open[name].seek(place[3])
        return self.open[name].read(place[4])

    def chunk(self, key):
        if self.last[0] != key:
            if key not in self.chunks:
                raise GameError("A part of the game is missing.")
            self.last = key, unpack(self.stored(self.chunks[key][1]))
        return self.last[1]

    def read(self, name):
        """One of the older data files."""
        if name not in self.files:
            raise GameError(f"The game has no {name}.")
        key, start, size = self.files[name]
        return self.chunk(key)[start:start + size]

    def assets(self, bundles):
        """{(kind, name): place} of the assets in the bundles whose names begin so. bundles: [(table, beginning)]"""
        out = {}
        for layer, name, path in self.tables:
            for ending, start in bundles:
                if not name.endswith("/" + ending):
                    continue
                b = table(path); h = struct.unpack_from(">15I", b, 0); offsets = struct.unpack_from(f">{4 * h[2]}I", b, h[1])[::4]
                for i, _ in BundleNames(b, h).starting(offsets, name.split("/")[0].lower() + "/" + start):
                    parts = places(b, struct.unpack_from(">Q", b, h[1] + 16 * i + 8)[0])
                    for n, kind, asset in names(self.stored(parts[0])):
                        if (kind, asset) not in out or layer >= out[kind, asset][0]:
                            out[kind, asset] = (layer, parts[n])
        return {k: place for k, (_, place) in out.items()}

    def close(self):
        for f in self.open.values():
            f.close()
        self.open.clear()

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()


def rows(data, meta, table, fields):
    """[{field: value}] of a table in the game's database. `meta` is the file that gives the tables and fields their names. Texts and numbers from 0 on."""
    found = next((t for t in ElementTree.fromstring(meta).iter("table") if t.get("name") == table), None)
    if data[:2] != b"DB" or found is None:
        raise GameError("This version of the game has a database that is not known yet.")
    codes = {f.get("shortname").encode(): f.get("name") for f in found.iter("field") if f.get("name") in fields}
    tables = struct.unpack_from("<I", data, 16)[0]
    at = next(o for n, o in struct.iter_unpack("<4sI", data[24:24 + 8 * tables]) if n == found.get("shortname").encode()) + 28 + 8 * tables
    wide, most, count, n = struct.unpack_from("<4xI8xHH4xB", data, at)
    parts = [(codes[c], kind, bit, bits) for kind, bit, c, bits in struct.iter_unpack("<II4sI", data[at + 36:at + 36 + 16 * n]) if c in codes]
    if {p[0] for p in parts} != set(fields):
        raise GameError("This version of the game has a database that is not known yet.")
    out = []
    for i in range(count):
        r = data[(p := at + 36 + 16 * n + i * wide):p + wide]; number = int.from_bytes(r, "little")
        out.append({name: r[bit // 8:(bit + bits) // 8].split(b"\0")[0].decode("utf-8", "replace") if kind == 0 else number >> bit & (1 << bits) - 1 for name, kind, bit, bits in parts})
    return out


def texts(data, wanted):
    """{id: text} of a language file, for the ids in `wanted`. The letters are packed: each table has the tree for its own."""
    out, tables = {}, struct.unpack_from("<I", data, 16)[0]
    if data[:2] != b"DB":
        raise GameError("This version of the game has texts that are not known yet.")
    for i in range(tables):
        at = 28 + 8 * tables + struct.unpack_from("<I", data, 28 + 8 * i)[0]
        wide, most, count, fields = struct.unpack_from("<4xI8xHH4xB", data, at)
        first = at + 36 + 16 * fields; base = first + most * wide
        rows = [struct.unpack_from("<II", data, first + wide * n) for n in range(count)]
        if not rows:
            continue
        tree = data[base:base + min(map(min, rows))]

        def text(offset, prefix):
            p = base + offset + prefix; want = int.from_bytes(data[p - prefix:p], "big"); got, bit, node = bytearray(), 0, 0
            while len(got) < want:
                side = 4 * node + 2 * (data[p + (bit >> 3)] >> (7 - (bit & 7)) & 1); bit += 1
                node = tree[side]
                if not node:
                    got.append(tree[side + 1])
            return got.decode("utf-8", "replace")
        for key, value in rows:
            key = text(key, 1)
            if key in wanted:
                out[key] = text(value, 2)
    return out
