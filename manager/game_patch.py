#!/usr/bin/env python3
"""The patch file that brings the player's music into NHL 27 with the official Faceoff (its option --game-patch).
It is made on the player's computer from their own copy of the game, which is only read: this file knows the names of the functions that the
game imports and looks up where they are, so it can fit other versions of the game too. The code that goes into the game is ours: hook/music.c.
usage: python3 game_patch.py GAME_FOLDER OUT.json [--port 27127]"""
import argparse, hashlib, json, mmap, os, re, struct, sys
import packed

HERE = os.path.dirname(os.path.abspath(__file__))
IMPORTS = [                     # the order is that of the calls in hook/music.c
    ("sceAjmInitialize", "dl+4eHSzUu4"), ("sceAjmInstanceCreate", "AxoDrINp4J8"), ("sceAjmInstanceDestroy", "RbLbuKv8zho"),
    ("sceAjmBatchJobDecodeSingle", "5LLWbpP5xi8"), ("sceAjmBatchJobInitialize", "ezM2OhNxzck"),
    ("scePthreadCreate", "6UgtwV+0zb4"), ("sceKernelUsleep", "1jfXLRVzisc"), ("sceKernelGetProcessTime", "4J2sUJmuHZQ"),
    ("sceNetSocket", "Q4qBuN-c0ZM"), ("sceNetConnect", "OXXX4mUk3uk"), ("sceNetSetsockopt", "2mKX2Spso7I"), ("sceNetSend", "beRjXBn-z+o"),
    ("sceNetRecv", "9wO9XrMsNhc"), ("sceNetShutdown", "TSM6whtekok"), ("sceNetSocketClose", "45ggEzakPJQ")]
CALLS = ["w_initialize", "w_create", "w_destroy", "w_decode", "w_job_init"]        # ours, in place of the first five
GAME, PAGE = 0x900000000, 0x4000            # where Faceoff puts the game's program
# The song pop-up: the look at the seconds that are left, and the call that shows the text. The answer tells where the numbers lie.
CHECK = re.compile(rb"\x8b\x43\x54\x85\xc0\x7e.\x3b\x43\x68\x0f\x85", re.S)
SHOW = re.compile(rb"\x8b\x73\x54\x48\x8b\x53\x58\x48\x8b\x4b\x60\x48\x89\xdf(\xe8....)\x8b\x43\x54\x89\x43\x68\xe9", re.S)


# The facts of the match: the tables that the game names itself, and the entries we read; the order is that in hook/music.c.
TABLES = ["Arena", "Game", "Team", "User", "Player"]
FACTS = ["Arena_Id", "Arena_AudioArenaId", "Arena_FullName", "Game_GameType", "Game_IsGameStarted", "Game_IsGoalReview", "Game_LastScorerPlayerIndex",
         "Team_Id", "Team_AbbrName", "Team_FullName", "Team_Score", "Team_LastGoalPlayerIndex", "User_PlayerIndex", "User_ControllerLockPlayerIndex",
         "Player_Id", "Player_TeamIndex", "Player_JerseyNum", "Player_FirstName", "Player_LastName"]
NAMED = re.compile(rb"\x48\x8d[\x35\x3d](....)", re.S)                          # a name is taken from the program
KEPT = re.compile(rb"\x48\x89\x05(....)", re.S)                                 # a table is written down
ENTRY = re.compile(rb"\x48\xc7(?:[\x80-\x83\x85-\x87](....)|[\x40-\x43\x45-\x47](.))\0\0\0\0", re.S)     # an entry begins with an empty number
TICK = re.compile(rb"(\xe8....)\x48\x85\xc0\x74.\x48\x8d\x35(....)\x48\x89\xc7\xe8....\x48\x85\xc0\x74.\x48\x89\xc3\xe8", re.S)


class PatchError(Exception):
    """Said to the player as it is."""


class Program:
    """The game's program, unpacked as Faceoff wants it: an ELF file, on its own or in its container."""

    def __init__(self, path):
        with open(path, "rb") as f:
            self.m = mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ)
        m, elf, inside = self.m, 0, {}
        if m[:4] != b"\x7fELF":
            if m[:4] not in (b"\x54\x14\xf5\xee", b"\x4f\x15\x3d\x1d"):
                raise PatchError("eboot.bin cannot be read")
            count, = struct.unpack_from("<H", m, 0x18)
            for i in range(count):
                kind, at, _, _ = struct.unpack_from("<4Q", m, 0x20 + 32 * i)
                if kind & 0x800:
                    inside[kind >> 20 & 0xFFF] = at
            elf = 0x20 + 32 * count
            if m[elf:elf + 4] != b"\x7fELF":
                raise PatchError("eboot.bin cannot be read")
        head, = struct.unpack_from("<Q", m, elf + 32); count, = struct.unpack_from("<H", m, elf + 56)
        self.parts, self.dynamic, self.code = [], None, None
        for i in range(count):
            kind, flags, at, address, _, size, _, _ = struct.unpack_from("<2I6Q", m, elf + head + 56 * i)
            if kind == 1 and size:
                self.parts.append((address, size, inside.get(i, at) if inside else at))
                if flags & 1 and self.code is None:
                    self.code = self.parts[-1]
            elif kind == 2:
                self.dynamic = address, size
        if not self.code or not self.dynamic:
            raise PatchError("eboot.bin cannot be read")

    def at(self, address):
        for start, size, place in self.parts:
            if start <= address < start + size:
                return place + address - start
        raise PatchError("eboot.bin cannot be read")

    def address(self, place):
        for start, size, at in self.parts:
            if at <= place < at + size:
                return start + place - at
        raise PatchError("eboot.bin cannot be read")

    def text(self, address):
        a = self.at(address)
        return self.m[a:self.m.find(b"\0", a)].decode("latin1")

    def imports(self):
        """{NID of a function: where the game keeps its address}"""
        tags = {}
        for i in range(self.dynamic[1] // 16):
            tag, value = struct.unpack_from("<2Q", self.m, self.at(self.dynamic[0]) + 16 * i)
            tags.setdefault(tag, value)
        try:
            texts, symbols, table, size = tags[5], self.at(tags[6]), self.at(tags[0x17]), tags[2]
        except KeyError:
            raise PatchError("eboot.bin cannot be read") from None
        out = {}
        for i in range(size // 24):
            slot, info, _ = struct.unpack_from("<QQq", self.m, table + 24 * i)
            if info & 0xFFFFFFFF == 7:
                out[self.text(texts + struct.unpack_from("<I", self.m, symbols + 24 * (info >> 32))[0]).split("#")[0]] = slot
        return out


def facts(p, view, start):
    """Where the facts of the match are, or None: (addresses of the tables, places of the entries, the call that is made every frame)."""
    names = {}
    for name in ["NHL::GameData::" + t for t in TABLES] + FACTS + ["Magma_MusicContext"]:
        word = b"\0" + name.encode() + b"\0"; at = p.m.find(word)
        if at < 0 or p.m.find(word, at + 1) >= 0:
            return None
        names[p.address(at + 1)] = name
    used = {}
    for hit in NAMED.finditer(view):
        name = names.get(start + hit.end() + struct.unpack("<i", hit[1])[0])
        if name:
            used.setdefault(name, []).append(hit.start())
    ticks = [h for h in TICK.finditer(view) if names.get(start + h.end(2) + struct.unpack("<i", h[2])[0]) == "Magma_MusicContext"]
    if len(ticks) != 1:
        return None
    tables, entries, near = [], [], []
    for t in TABLES:
        # The name goes to the search. The table before it is written down first, so its own place is the next one after the call.
        # Other parts of the game keep the same tables for themselves; the set of the sound is the one next to the music's code.
        found = []
        for at in used.get("NHL::GameData::" + t, []):
            code = bytes(view[at:at + 0x140]); call = code.find(b"\xe8"); kept = KEPT.search(code, call + 5)
            if call >= 0 and kept:
                found.append((abs(at - ticks[0].start()), at, start + at + kept.end() + struct.unpack("<i", kept[1])[0]))
        if not found:
            return None
        near.append(min(found)[1]); tables.append(min(found)[2])
    if max(near) - min(near) > 0x4000 or max(tables) - min(tables) > 0x400 or len(set(tables)) != len(tables):
        return None
    for name in FACTS:
        found = set()
        for at in used.get(name, []):
            code = bytes(view[at:at + 0x180]); hit = ENTRY.search(code)
            if hit:
                place = struct.unpack("<i", hit[1])[0] if hit[1] else hit[2][0]
                if place > 0 and place % 0x30 == 0x10:
                    found.add(place + 8)
        if len(found) != 1:
            return None
        entries += found
    call = ticks[0][1]; at = start + ticks[0].start()
    return dict(tables=tables, entries=entries, tick=(at, bytes(call)), original=at + 5 + struct.unpack_from("<i", call, 1)[0])


def places(path):
    try:
        return look(path)
    except (struct.error, ValueError, IndexError):      # cut off, or no program at all
        raise PatchError("eboot.bin cannot be read") from None


def look(path):
    """What the patch needs to know of a game: slots of the 15 imports, the jumps to the first five of them, the pop-up (None: not found, it keeps the game's text)."""
    p = Program(path)
    start, size, place = p.code; view = memoryview(p.m)[place:place + size]
    try:
        slots = p.imports(); missing = [name for name, nid in IMPORTS if nid not in slots]
        if missing:
            raise PatchError("This version of NHL 27 is not supported yet")
        slots = [slots[nid] for _, nid in IMPORTS]; want, jumps = set(slots[:len(CALLS)]), {}
        for hit in re.finditer(rb"\xff\x25", view):
            at = hit.start()
            if at + 6 <= size and (slot := start + at + 6 + struct.unpack_from("<i", view, at + 2)[0]) in want:
                jumps.setdefault(slot, []).append((start + at, bytes(view[at:at + 6])))
        if any(len(jumps.get(s, [])) != 1 for s in want):
            raise PatchError("This version of NHL 27 is not supported yet")
        check, show = ([h for h in re.finditer(x, view)] for x in (CHECK, SHOW)); popup = None
        if len(check) == len(show) == 1 and 0 < show[0].start() - check[0].start() < 0x4000:
            a, b = check[0].start(), show[0].start(1); call = bytes(view[b:b + 5])
            popup = dict(check=(start + a, bytes(view[a:a + 5])), show=(start + b, call), original=start + b + 5 + struct.unpack_from("<i", call, 1)[0])
        return dict(slots=slots, jumps=[jumps[s][0] for s in slots[:len(CALLS)]], popup=popup, facts=facts(p, view, start))
    finally:
        view.release(); p.m.close()


def about(root):
    """(title, version) of a game folder, as Faceoff compares them."""
    try:
        with packed.open_file(os.path.join(root, "sce_sys", "param.json")) as f:
            d = json.loads(f.read())
        return str(d["titleId"]), str(d.get("contentVersion") or d["appVersion"])
    except (OSError, ValueError, KeyError, TypeError):
        raise PatchError("The version of the game cannot be read") from None


def stamp(root, port):
    """Changes when the game, our code or the port does."""
    try:
        st = os.stat(os.path.join(root, "eboot.bin"))
    except OSError:
        raise PatchError("eboot.bin is missing in the game folder") from None
    with open(os.path.join(HERE, "game_code.json"), "rb") as f:
        code = hashlib.sha256(f.read()).hexdigest()[:16]
    return [*about(root), st.st_size, st.st_mtime_ns, code, port]


def make(root, port):
    with open(os.path.join(HERE, "game_code.json"), encoding="utf-8") as f:
        ours = json.load(f)
    title, version = about(root); mark = stamp(root, port); found = places(os.path.join(root, "eboot.bin"))
    code, symbols, cave = bytearray.fromhex(ours["code"]), ours["symbols"], ours["address"] - GAME
    struct.pack_into("<15Q", code, symbols["game_imports"], *(GAME + s for s in found["slots"]))
    struct.pack_into("<H", code, symbols["music_port"], port)

    def branch(at, old, name, op):
        return dict(offset="%x" % at, off=old.hex(), on=(bytes([op]) + struct.pack("<i", cave + symbols[name] - at - 5) + b"\x90" * (len(old) - 5)).hex())
    memory = [branch(*jump, name, 0xE9) for jump, name in zip(found["jumps"], CALLS)]
    if found["popup"]:
        struct.pack_into("<Q", code, symbols["popup_original"], GAME + found["popup"]["original"])
        memory += [branch(*found["popup"]["check"], "popup_check", 0xE8), branch(*found["popup"]["show"], "popup_show", 0xE8)]
    if found["facts"]:
        f = found["facts"]; struct.pack_into("<5Q", code, symbols["fact_tables"], *(GAME + t for t in f["tables"]))
        struct.pack_into(f"<{len(FACTS)}I", code, symbols["fact_at"], *f["entries"]); struct.pack_into("<Q", code, symbols["tick_original"], GAME + f["original"])
        memory.append(branch(*f["tick"], "facts_tick", 0xE8))
    for i in range(0, len(code), 1024):
        memory.append(dict(offset="%x" % (cave + i), off="00" * len(code[i:i + 1024]), on=code[i:i + 1024].hex()))
    for i in range((len(code) + PAGE - 1) // PAGE * PAGE, ours["memory"], PAGE):      # empty memory for the sound: a byte in every page of it
        memory.append(dict(offset="%x" % (cave + i), off="00", on="00"))
    return dict(id=title, version=version, process="eboot.bin", made_for=mark, popup=bool(found["popup"]),
                mods=[dict(name="Music Manager", type="checkbox", enabled=True, memory=memory)])


def update(root, path, port):
    """Makes the patch file, unless the one that is there fits. Returns whether the pop-up can show the player's titles."""
    want = stamp(root, port)
    try:
        with open(path, encoding="utf-8") as f:
            d = json.load(f)
        if d["made_for"] == want and d["mods"][0]["memory"]:
            return d["popup"]
    except (OSError, ValueError, KeyError, IndexError, TypeError):
        pass
    d = make(root, port); tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(d, f)
    os.replace(tmp, path)
    return d["popup"]


if __name__ == "__main__":
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("folder"); a.add_argument("out"); a.add_argument("--port", type=int, default=27127); a = a.parse_args()
    try:
        popup = update(a.folder, a.out, a.port)
    except PatchError as e:
        sys.exit(str(e))
    print("ready" if popup else "ready, the song pop-up keeps the game's own text")
