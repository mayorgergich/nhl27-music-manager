"""Files of a packed game, read as if they lay in its folder. Nothing is unpacked to the disk and nothing is changed.

A packed game keeps most files in ampr_zstd-000.pak, -001.pak ... and lists them in ampr_zstd.index. A file that lies in the
folder itself always wins, as in Faceoff. The layout (little-endian):
  index   "AMPRZPK1", at 0x14 number of paks (u32), at 0x28 number of files, 0x30 of pieces, 0x38 place of the file table,
          0x40 place of the piece table (u64 each)
  file    32 bytes: FNV-1a-64 of the path in the game ("Data/layout.toc"), size (u64 each), its first piece (u32)
  piece   u64: bit 62 zstd, bits 44-61 stored size - 1, bits 32-43 number of the pak, bits 0-31 place in the pak
A piece is 256 KiB of the file, the last one is shorter or filled up."""
import functools, io, os, struct

INDEX, PIECE = "ampr_zstd.index", 1 << 18


@functools.cache
def _unzstd():
    try:
        from compression import zstd                    # Python 3.14
        return zstd.decompress
    except ImportError:
        import zstandard                                # older Python
        return lambda b: zstandard.ZstdDecompressor().decompressobj().decompress(b)


def _key(name):
    h = 14695981039346656037
    for c in name.encode("utf-8"):
        h = (h ^ c) * 1099511628211 & 0xFFFFFFFFFFFFFFFF
    return h


class _Index:
    def __init__(self, path):
        with open(path, "rb") as f:
            b = f.read()
        bad = OSError("the list of packed files (ampr_zstd.index) cannot be read")
        if len(b) < 0x80 or b[:8] != b"AMPRZPK1":
            raise bad
        files, pieces, at, self.pieces_at = struct.unpack_from("<4Q", b, 0x28)
        if at + 32 * files > len(b) or self.pieces_at + 8 * pieces > len(b):
            raise bad
        self.folder, self.b, self.pieces = os.path.dirname(path), b, pieces
        self.files = {key: (size, first) for key, size, first, _, _ in struct.iter_unpack("<QQIIQ", b[at:at + 32 * files])}

    def piece(self, number, paks):
        if number >= self.pieces:
            raise OSError("the list of packed files is damaged")
        word = struct.unpack_from("<Q", self.b, self.pieces_at + 8 * number)[0]
        pak, size = word >> 32 & 0xFFF, (word >> 44 & 0x3FFFF) + 1
        if pak not in paks:
            paks[pak] = open(os.path.join(self.folder, f"ampr_zstd-{pak:03d}.pak"), "rb")
        paks[pak].seek(word & 0xFFFFFFFF)
        data = paks[pak].read(size)
        if len(data) != size:
            raise OSError(f"ampr_zstd-{pak:03d}.pak is incomplete")
        try:
            return _unzstd()(data) if word >> 62 & 1 else data
        except Exception as e:                          # the error's class depends on the Python version
            raise OSError(f"ampr_zstd-{pak:03d}.pak is damaged") from e


class _File(io.RawIOBase):
    def __init__(self, index, size, first):
        self.index, self.size, self.first, self.at, self.paks, self.last = index, size, first, 0, {}, (None, b"")

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.at

    def seek(self, offset, whence=0):
        self.at = max(0, offset + (0, self.at, self.size)[whence])
        return self.at

    def read(self, count=-1):
        end = self.size if count is None or count < 0 else min(self.size, self.at + count)
        out = []
        while self.at < end:
            number, skip = divmod(self.at, PIECE)
            if self.last[0] != number:
                self.last = number, self.index.piece(self.first + number, self.paks)
            part = self.last[1][skip:skip + end - self.at]
            if len(part) < min(PIECE - skip, end - self.at):
                raise OSError("a packed file is damaged")
            out.append(part)
            self.at += len(part)
        return b"".join(out)

    def readall(self):
        return self.read()

    def readinto(self, buffer):
        part = self.read(len(buffer))
        buffer[:len(part)] = part
        return len(part)

    def close(self):
        for f in self.paks.values():
            f.close()
        self.paks, self.last = {}, (None, b"")
        super().close()


@functools.lru_cache(4)
def _load(path, _size, _time):
    return _Index(path)


def _find(path):
    """(index, size, first piece, index file) of a file that is only in the paks, or None."""
    path = os.path.abspath(path)
    folder, name = os.path.split(path)
    while name:
        index = os.path.join(folder, INDEX)
        try:
            st = os.stat(index)
        except OSError:
            up, part = os.path.split(folder)
            if up == folder:
                return None
            folder, name = up, part + "/" + name
            continue
        found = _load(index, st.st_size, st.st_mtime_ns)
        at = found.files.get(_key(name))
        return at and (found, *at, index)
    return None


def is_packed(folder):
    return os.path.isfile(os.path.join(folder, INDEX))


def is_file(path):
    if os.path.isfile(path):
        return True
    try:
        return _find(path) is not None
    except OSError:
        return False


def open_file(path):
    """open(path, "rb"), also for a file in the paks."""
    try:
        return open(path, "rb")
    except FileNotFoundError:
        at = _find(path)
        if at is None:
            raise
        return _File(*at[:3])


def stamp(path):
    """(size, time of the last change). A packed file has the time of the list."""
    try:
        st = os.stat(path)
        return st.st_size, st.st_mtime_ns
    except FileNotFoundError:
        at = _find(path)
        if at is None:
            raise
        return at[1], os.stat(at[3]).st_mtime_ns
