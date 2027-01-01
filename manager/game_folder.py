"""What is wrong with a folder in which no game was found: one short line for the window. Only names are looked at, nothing is changed."""
import os, re
import faceoff

NOTHING = "No NHL 27 in this folder. Choose the one with the folders Data and Patch in it."
PACKED = "This packed game is incomplete: ampr_zstd files are missing or damaged. Copy it again."
NO_TABLE = "This copy of the game is incomplete: no layout.toc in Data or Patch. Copy or unpack it again."
INCOMPLETE = "This copy of the game is incomplete. Copy or unpack it again."
FACEOFF = "This is the folder of Faceoff. Choose the folder of the game."
PACKAGE = "There is only a package (.pkg) here, which cannot be read. Choose the folder of an unpacked game."
ARCHIVE = "The game is still in an archive. Unpack it, then choose its folder."
CLOSED = "This folder cannot be opened. Check the drive and your permissions for it."
DAMAGE = ("This is not the folder of the game.", "A part of the game could not be read.", "A part of the game is missing.")       # what game_archive and game_songs say then

PAK = re.compile(r"ampr_zstd(\.index|-\d+\.pak)", re.I)
ZIP = re.compile(r".+\.(zip|rar|7z|r\d\d|(zip|7z)\.\d{3})", re.I)


def around(path):
    """Where a game is looked for: (the folder itself, those in it, up to three above it)."""
    try:
        inside = sorted(e.path for e in os.scandir(path) if e.is_dir())
    except OSError:
        inside = []
    above = [os.path.abspath(path)]
    while os.path.dirname(above[-1]) != above[-1] and len(above) < 4:
        above.append(os.path.dirname(above[-1]))
    return above[:1] + inside + above[1:]


def names(folder):
    try:
        return {n.lower() for n in os.listdir(folder)}
    except OSError:
        return set()


def like_game(folder, there):
    """Looks like NHL 27, whole or not. Another game says its own name in param.json."""
    if not ("eboot.bin" in there or "sce_sys" in there or {"data", "patch"} <= there or any(PAK.fullmatch(n) for n in there)):
        return False
    try:
        with open(os.path.join(folder, "sce_sys", "param.json"), "rb") as f:
            text = f.read(1 << 20)
        return not text.strip() or b"NHL" in text
    except OSError:
        return True


def closed(game):
    """A part of the game is there and may not be read."""
    for n in names(game):
        if PAK.fullmatch(n):
            try:
                with open(os.path.join(game, n), "rb"):
                    pass
            except PermissionError:
                return True
            except OSError:
                pass
    for d in ("Data", "Patch"):
        try:
            os.listdir(os.path.join(game, d))
            with open(os.path.join(game, d, "layout.toc"), "rb"):
                pass
        except PermissionError:
            return True
        except OSError:
            pass
    return False


def why(path):
    """The line for a folder in which game_songs.find_game found nothing."""
    try:
        here = {e.name.lower(): e.is_file() for e in os.scandir(path)}
    except OSError:
        return CLOSED
    for game in around(path):
        there = names(game)
        if like_game(game, there):
            return CLOSED if closed(game) else PACKED if any(PAK.fullmatch(n) for n in there) else NO_TABLE
    if any(good(p) for p in (path, os.path.dirname(os.path.abspath(path))) for good in (faceoff.is_windows, faceoff.is_linux)):
        return FACEOFF
    files = [n for n, is_file in here.items() if is_file]
    for what, text in ((re.compile(r".+\.pkg"), PACKAGE), (ZIP, ARCHIVE)):
        found = [n for n in files if what.fullmatch(n)]
        if found and (len(found) == len(here) or any("nhl" in n or "ppsa" in n for n in found)):        # not for any zip in Downloads
            return text
    return NOTHING


def why_not_read(game, error):
    """The line for a game that was found and could not be read."""
    if error not in DAMAGE:                                     # for example a version of the game that is not known yet
        return error
    return CLOSED if closed(game) else PACKED if any(PAK.fullmatch(n) for n in names(game)) else INCOMPLETE if error == DAMAGE[0] else error
