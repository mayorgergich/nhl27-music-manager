#!/usr/bin/env python3
"""Make the song list from the player's own copy of the game (read-only). The list holds names, titles, lengths, checksums and where each song lies, no sound.
usage: python3 game_songs.py GAME_FOLDER [--out songs.json]
The window does the same with "Choose the game folder". Songs are told apart by their first compressed blocks (see docs/music-swap.md)."""
import argparse, collections, csv, hashlib, json, os, re, struct, sys, unicodedata, zlib
from xml.etree import ElementTree
import game_folder, packed
from events import keys_of
from game_archive import Game, GameError, blocks, rows, texts, unpack
from game_files import BLOCK, config, place

UPDATED = "The game was updated"
VERSION = 5                     # of the list. 3: with the teams, 4: with the players, 5: every NHL club, and what another mod changed
HORNS = "sound/sfx_fb/arena/goalhorn/nhl_audio_goalhorn_wave"
BUNDLES = [("levels/game/game", "levels/game/game"), ("contentsb", "sound/music_fb/")]      # everything that is heard in the game, and a few songs on their own
PREFIX = 750


def fnv(data, h=0xCBF29CE484222325):
    for b in data:
        h = (h ^ b) * 0x100000001B3 & 0xFFFFFFFFFFFFFFFF
    return h


def build(entries):
    """entries: (name, index in its asset, [layers], where each layer = (first blocks, block count, checksum of them))
    -> list of songs. The same sound stored twice, or cut to several lengths, is one song with several places."""
    songs, by_sound = [], {}
    for name, index, layers in entries:
        key = layers[0][2]
        s = by_sound.get(key)
        if s is None:
            s = by_sound[key] = dict(id=len(songs) + 1, layers=layers, places=[])
            songs.append(s)
        elif (len(layers), layers[0][1]) > (len(s["layers"]), s["layers"][0][1]):
            s["layers"] = layers
        s["places"].append((name, index))
    # A layer that several songs share (silence) says nothing about the song and gets no key. It still counts below: another song that
    # begins with the same silence needs a longer key.
    owner = collections.defaultdict(set)
    for s in songs:
        for l in s["layers"]:
            owner[l[2]].add(s["id"])
    use, shared = [], {}
    for s in songs:
        for i, l in enumerate(s["layers"]):
            if len(owner[l[2]]) == 1:
                use.append((s, i, l))
            else:
                shared[l[2]] = (None, i, l)
    use += shared.values()
    # Smallest number of first blocks that no other stream shares. Which horn it is does not matter: horns that begin alike share
    # one key, with the length of the longest, so that every horn is known at once.
    horn = [s is not None and "/goalhorn/" in s["places"][0][0] for s, _, _ in use]
    alive, need = list(range(len(use))), {}
    state = [hashlib.md5() for _ in use]
    for n in range(PREFIX):
        for k in alive:
            f = use[k][2][0]
            state[k].update(f[n] if n < len(f) else b"end")
        c = collections.Counter(state[k].digest() for k in alive)
        done = {k for k in alive if c[state[k].digest()] == 1}
        need.update({k: n + 1 for k in done})
        alike = collections.defaultdict(list)
        for k in alive:
            if k not in done:
                alike[state[k].digest()].append(k)
        for ks in alike.values():
            if all(horn[k] for k in ks):
                longest = max(ks, key=lambda k: use[k][2][1])
                need[longest] = n + 1
                done.update(ks)
        alive = [k for k in alive if k not in done]
        if not alive:
            break
    out = {s["id"]: dict(id=s["id"], places=[f"{p}#{i}" for p, i in s["places"]],
                         blocks=s["layers"][0][1], seconds=round(s["layers"][0][1] * 256 / 48000, 1), layers=len(s["layers"]), keys=[]) for s in songs}
    for k, (s, i, l) in enumerate(use):
        if s and k in need and need[k] <= l[1]:
            out[s["id"]]["keys"].append([f"{fnv(b''.join(l[0][:need[k]])):016x}", need[k], i])
    return list(out.values()), sum(1 for k in alive if use[k][0])


def song_ids(asset):
    """An asset with many songs has a column with the id of each: smallest, largest, where the values are, where the next column is,
    then the song of each value, and the values as distances from the smallest. -> {index: id}"""
    n = struct.unpack_from("<I", asset, 0xA8)[0]
    small = "B" if n <= 256 else "H"
    for p in range(0xB0, min(len(asset), 0x400) - 16, 4):
        lo, hi, at, end = struct.unpack_from("<4I", asset, p)
        if not (0 < lo < hi < 1 << 24 and at < end <= len(asset)):
            continue
        wide = "B" if hi - lo < 256 else "H" if hi - lo < 65536 else "I"
        if p + 16 + n * struct.calcsize(small) > at or at + n * struct.calcsize(wide) > len(asset):
            continue
        order, far = struct.unpack_from(f"<{n}{small}", asset, p + 16), struct.unpack_from(f"<{n}{wide}", asset, at)
        if sorted(order) == list(range(n)) and far[0] == 0 and far[-1] == hi - lo and list(far) == sorted(far):
            return {order[r]: lo + far[r] for r in range(n)}
    return {}


HYPE = dict(blasterjaxx=502738, bush=502735, dimitri=502736, pitbull=502737, wolfmother=502734, blackkeys=502717)       # the artist in the name -> id


def titles(songs, ids, table):
    """Title of each song: from the game's own table, else from its file name. ids: {asset: {index: id}}, table: {id: title}"""
    team = {}
    for s in songs:
        for p in s["places"]:
            asset, i = p.rsplit("#", 1); name = asset.rsplit("/", 1)[-1]
            t = table.get(ids.get(asset, {}).get(int(i)))
            if not t and (m := re.search(r"_(\d{6,7})(_offplay_edit)?$", name)):
                t = table.get(int(m[1]))
            if not t and (m := re.match(r"nhl_mus_fe_soundtrack_(?:hype|nashville_goal2_hype)_([a-z]+)_", name)):
                t = table.get(HYPE.get(m[1]))
            if not t and (m := re.match(r"(?:upm_[a-z0-9]+_\d+|wc_[a-z0-9]+_\d+|kyp_hyp)_(.+)", name)):
                t = re.sub(r"_(instrumental|main_track|main_mix|full|fullmix|vocal_version|vocal_lead|backing_vocals|lead_vocals|underscore|no_[a-z]+|alt|offplay_edit)(_.*)?$", "", m[1])
                t = " ".join(w.capitalize() for w in t.split("_"))
            if t:
                s["title"] = " ".join(t.split())
                break
        for p in s["places"]:
            if s.get("title") and (m := re.search(r"goalhome_([a-z]+)_licensed_wave#", p)):
                team[m[1]] = s["title"]
    for s in songs:                             # the menu has the same goal songs in full length
        for p in s["places"]:
            if not s.get("title") and (m := re.search(r"soundtrack_([a-z]+)_goal_full", p)) and m[1] in team:
                s["title"] = team[m[1]]


NO_CLUBS = (16, 17, 18, 19, 23, 35)         # leagues of the game that are none: custom teams, World of CHEL, mascots, 3 on 3, Pro-Am, HUT
CITIES = {"losangeles": "la", "vegas": "lasvegas"}      # where the name of a song and that of the club differ


# The keys of the NHL clubs in the settings. Fixed: a club stays in the list when another mod has changed its songs.
CLUBS = ("anaheim", "boston", "buffalo", "calgary", "carolina", "chicago", "colorado", "columbus", "dallas", "detroit", "edmonton", "florida", "la", "lasvegas", "minnesota", "montreal",
         "nashville", "newjersey", "newyorkislanders", "newyorkrangers", "ottawa", "philadelphia", "pittsburgh", "sanjose", "seattle", "stlouis", "tampabay", "toronto", "utah", "vancouver",
         "washington", "winnipeg")
NO_MUSIC = ("sound/music_fb/fe/nhl_mus_bap_jingle/nhl_mus_bap_jingle_wave",)       # not in the format of the music in the untouched game either


def changed(unknown, songs):
    """{line: how many of its sounds cannot be read}: another mod put something else there. unknown: {asset: number}. The untouched game has none."""
    out, known = collections.Counter(), set()
    for name, n in unknown.items():
        if name not in NO_MUSIC:
            out.update({k: n for k in keys_of([name])})
    for s in songs:
        known.update(keys_of(s["places"]))
    for club in CLUBS:                          # each has both in the untouched game
        for event in ("goal-home", "team-intro"):
            if f"{event}:{club}" not in known and f"{event}:{club}" not in out:
                out.update((f"{event}:{club}", event))
    return dict(out)


def plain(text):
    return "".join(c for c in unicodedata.normalize("NFKD", text).casefold() if c.isalnum())


def teams(game):
    """[{id, key, name, league}] of all teams, league by league as the game has them. id: the number the game has for a team. key: the one in the
    settings; for the NHL clubs it is the name in their songs, else the number."""
    folder = "gamemodes/database/t3db/nhl_game"
    data, meta = game.read(folder + ".db"), game.read(folder + "-meta.xml")
    leagues = {r["leagueid"]: r for r in rows(data, meta, "stockleagues", ("leagueid", "orderid", "name"))}
    text, out = texts(game.read("loc/eng_us.db"), {r["name"] for r in leagues.values()}), []
    for r in rows(data, meta, "exhibitionteams", ("index", "teamname", "league", "active")):
        league = leagues.get(r["league"])
        if not r["active"] or not r["teamname"] or league is None or r["league"] in NO_CLUBS:
            continue
        # the game writes the o of Malmo with a Russian letter: nobody would find it
        name, where, order, key = r["teamname"].strip().replace("\u04e7", "\u00f6"), text.get(league["name"], league["name"]).replace("\u00ae", "").strip(), league["orderid"], str(r["index"])
        if r["league"] == 0:
            full = plain(name); full = next((v + full[len(k):] for k, v in CITIES.items() if full.startswith(k)), full)
            key = max((o for o in CLUBS if full.startswith(o)), key=len, default=None)
            if key is None:                     # the all-star teams of the divisions
                key, where, order = str(r["index"]), where + " All-Stars", 21.5
        out.append((order, where, plain(name), dict(id=r["index"], key=key, name=name.split(" - ")[0], league=where)))
    return [t[3] for t in sorted(out, key=lambda t: t[:3])]


def players(game, clubs):
    """[name, team] of everybody in the game's own rosters. The team is "" for those without one in the list."""
    folder = "gamemodes/database/t3db/nhl_game"; team = {t["id"]: t["name"] for t in clubs}; out = {}
    for r in rows(game.read(folder + ".db"), game.read(folder + "-meta.xml"), "exhibitionplayerbiotable", ("firstname", "lastname", "team")):
        if r["firstname"] and r["lastname"]:
            where = out.setdefault(f"{r['firstname']} {r['lastname']}", [])     # some share their name, and then the song too
            if (t := team.get(r["team"] - 1)) and t not in where:               # 0: no team
                where.append(t)
    return sorted(([name, ", ".join(where)] for name, where in out.items()), key=lambda p: plain(p[0]))


def game_version(root):
    """Number and version of the game in a folder, "" when it does not say."""
    try:
        with packed.open_file(os.path.join(root, "sce_sys", "param.json")) as f:
            d = json.loads(f.read())
        return f"{d['titleId']} {d['contentVersion']}"
    except (OSError, ValueError, KeyError):
        return ""


def find_game(path):
    """The folder of the game: the one that was chosen, one in it, or one above it. None: there is none."""
    is_game = lambda p: any(packed.is_file(os.path.join(p, d, "layout.toc")) for d in ("Data", "Patch"))
    return next((p for p in game_folder.around(path) if is_game(p)), None)


def streams(d):
    """The songs in a chunk, one behind the other: (place, length)."""
    p = 0
    while p + 12 <= len(d) and d[p] == 0x48:
        q = p + int.from_bytes(d[p + 1:p + 4], "big")
        while q + 4 <= len(d) and d[q] in (0x44, 0x45) and (n := int.from_bytes(d[q + 1:q + 4], "big")) >= 4:
            q += n
            if d[q - n] == 0x45:
                break
        yield p, q - p
        if q <= p:
            return
        p = q


def opening(d, p):
    """(layers, blocks in each, their first blocks) of the song at p. None: not in the format of the music."""
    channels, codec = (d[p + 5] >> 2) + 1, d[p + 4] & 15
    p += int.from_bytes(d[p + 1:p + 4], "big")
    if codec != 13 or d[p:p + 1] != b"D" or d[p + 8:p + 10] != b"\x00\xfe":
        return None
    layers, q = [], p + 9
    while sum(c["ch"] for c in layers) < channels:
        layers.append(config(d[q:q + 4])); q += 4
    if any(c["bytes"] != 128 or c["frame"] * c["per"] != 256 for c in layers):
        return None
    step, count, first = 1 + 128 * len(layers), 0, [[] for _ in layers]
    while d[p:p + 1] == b"D":
        size = int.from_bytes(d[p + 1:p + 4], "big"); here = (p + size - q) // step
        for i in range(min(here, PREFIX - count)):
            for n, f in enumerate(first):
                at = q + i * step + 1 + 128 * n; f.append(d[at:at + 128])
        count += here; p += size; q = p + 8
    return len(layers), count, first


def make(root, progress=lambda part: None):
    """The song list of the game in this folder, and facts about it. progress: called with 0 to 1."""
    try:
        return _make(root, progress)
    except (AssertionError, IndexError, KeyError, OSError, ValueError, struct.error, zlib.error) as e:
        raise GameError("A part of the game could not be read.") from e


def _make(root, progress):
    with Game(root) as game:
        assets = game.assets(BUNDLES)
        waves = {}                              # name -> the chunks it names, in their order
        for (kind, name), where in sorted(assets.items()):
            if kind == "ebx" and (name.startswith("sound/music_fb/") or name == HORNS):
                b, found, i = unpack(game.stored(where)), {}, 0
                while i + 16 <= len(b):
                    known = b[i:i + 16] in game.chunks
                    if known:
                        found[b[i:i + 16]] = game.chunks[b[i:i + 16]][1]
                    i += 16 if known else 1
                waves[name] = list(found.values())
        total, done = sum(c[4] for w in waves.values() for c in w) or 1, 0
        entries, where, unknown = [], {}, collections.Counter()
        for name, chunks in waves.items():
            index = 0
            for c in chunks:
                raw = game.stored(c); parts = list(blocks(raw)); done += c[4]; progress(.95 * done / total)
                if any(kind for kind, _ in parts) or any(len(p) != BLOCK for _, p in parts[:-1]):
                    unknown[name] += 1; index += 1                # not stored as it is: no music
                    continue
                d = b"".join(p for _, p in parts); found = list(streams(d))
                if not found and name == HORNS:
                    unknown[name] += 1; index += 1
                for at, size in found:
                    song = opening(d, at)
                    if song is None:
                        unknown[name] += 1; index += 1                # it keeps its number, so that the ones after it have theirs
                        continue
                    layers, count, first = song
                    entries.append((name, index, [(f, count, hashlib.md5(b"".join(f)).hexdigest()) for f in first]))
                    where[f"{name}#{index}"] = (layers, count, [game.archive(c), *place(c[3], at), size])
                    index += 1
        if not entries:
            raise GameError("No music was found in this version of the game.")
        songs, open_ = build(entries)
        for s in songs:
            s["data"] = max((where[p] for p in s["places"]), key=lambda w: w[:2])[2]
        try:
            ids = {name: song_ids(unpack(game.stored(p))) for (kind, name), p in assets.items() if kind == "res" and name.endswith("_wave") and "/be/cz" in name}
            rows = {int(r["audioid"]): r["name"][1:] for r in csv.DictReader(game.read("gamemodes/creation_zone_csv/songs.csv").decode("cp1252").splitlines()) if int(r["audioid"]) > 0}
            text = texts(game.read("loc/eng_us.db"), set(rows.values()))
            titles(songs, ids, {i: text[n] for i, n in rows.items() if n in text})
        except (GameError, KeyError, ValueError, struct.error):
            titles(songs, {}, {})               # the list works without titles too
        try:
            clubs = teams(game)
        except (GameError, KeyError, StopIteration, ValueError, struct.error, ElementTree.ParseError):
            clubs = []                          # and without the teams: the window then has those of the songs
        try:
            men = players(game, clubs)
        except (GameError, KeyError, StopIteration, ValueError, struct.error, ElementTree.ParseError):
            men = []                            # names can be typed
        progress(1)
    return dict(version=VERSION, game=game_version(root), root=os.path.abspath(root), teams=clubs, players=men, changed=changed(unknown, songs), songs=songs), dict(streams=len(entries), skipped=sum(unknown.values()), alike=open_)


def save(info, path):
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    with open(path + ".tmp", "w", encoding="utf-8") as f:
        json.dump(info, f, indent=0)
    os.replace(path + ".tmp", path)


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("folder"); a.add_argument("--out", default="songs.json"); a = a.parse_args()
    root = find_game(a.folder)
    if not root:
        sys.exit(game_folder.why(a.folder))
    try:
        info, facts = make(root, lambda x: print(f"\r{x:4.0%}", end="", file=sys.stderr, flush=True))
    except GameError as e:
        sys.exit(f"\n{game_folder.why_not_read(root, str(e))}")
    save(info, a.out); songs = info["songs"]
    print(f"\r{info['game']}: {len(songs)} songs from {facts['streams']} places, {len(info['teams'])} teams,", sum("title" in s for s in songs), "with a title; not usable", facts["skipped"], "; not told apart", facts["alike"])
    print(dict(collections.Counter((keys_of(s["places"]) or ["no line"])[-1] for s in songs)))


if __name__ == "__main__":
    main()
