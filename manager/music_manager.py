#!/usr/bin/env python3
"""Music Manager for NHL 27: decides what plays at each event in the game and hands the sound to Faceoff.
usage: python3 music_manager.py [--config CONFIG.json] [--no-window] [--log EVENTS.jsonl] [--once]

CONFIG.json: {"port": 27127, "songs": "songs.json", "state": "state", "player": "auto", "events": {
  "menu":                {"source": "player"},
  "stoppage":            {"source": "list", "path": "arena.m3u", "shuffle": true, "share": 0.5},
  "goal-home:vancouver": {"source": "song", "path": "horn.mp3", "start": 12.5},
  "organ":               {"source": "silent"}}}
 events: see events.py. An event that is not named keeps the game's own music. "goal-home:TEAM" goes before "goal-home".
 source: player = the music player that is running; song = one file, from "start" seconds on, every time from there;
         list = a folder or playlist file (m3u, m3u8, pls); silent
 volume: 1 = the usual loudness, from 0.1 to 1.5. In the arena that is above the game's own music (ARENA_GAIN), with rounded peaks
 fade_in, fade_out: seconds. The fade-out is over when the puck is dropped, or when the game's own song is. In the arena 1.5 when
         nothing is said. Nothing is heard while the puck is in play, whatever it says
 under_horn: how loud the music is while the horn sounds, 1 = as always, 0.7 when nothing is said
 share:  1 = always, 0.25 = every fourth song, the others are the game's own
 go_on:  player and list: the next time the song goes on where the game cut it (true in the menus), or a new song starts
         (everywhere else, so every whistle has its own song)
The game gets the music through a patch file (faceoff.py, game_patch.py), or through a Faceoff with our addition and KYTY_NHL_MUSIC_PORT=<port>.
The messages are described in docs/music-swap.md."""
import argparse, array, json, math, operator, os, re, shlex, socket, struct, sys, threading, time
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import faceoff, ffmpeg, game_folder, game_patch, game_songs, player

VERSION = "0.3.9"
from events import ALONE, ARENA, GO_ON, LABELS, LINE_OF, MENUS, PLAY, NAMES, TRIGGERS, keys_of, label, team_name
from sources import GameDeck, Deck, FRAME, Library, RATE, find_tracks

MAGIC, PROTOCOL = b"NHLMUSIC", 1
START, NEED, END, FACTS, MOMENTS, HAPPENS = 1, 2, 3, 4, 5, 6
TABLE, RULES, CUE, SOUND, REPLACE, POPUP, TAKE = 1, 2, 3, 4, 5, 6, 7
OWN, SILENT = 1, 2
LINE_UP, PUCK_DROPPED, WHISTLE, BEGINS, ENDS = 0x390845E7, 0x1D6B475F, 0x1134A4AC, 0x44B51FF9, (0x3612DCAE, 0x10AEFF6A)        # events of the match
LEAD, LEAD_PERIOD, LEAD_FIRST = 6.6, 11.4, 13.5        # seconds from the line-up to the puck, measured in the game: 6.7 to 9.5; the first of a period 11.6 and 12.5, of a match 13.6 to 14.8
CUE_FRAMES = 2 * RATE
KEEP = 10 * RATE * FRAME
PORT = 27127
MATCH = (*ARENA, "highlights", "broadcast")       # these are heard when a match has begun
ARENA_GAIN = 1.65                   # music in the arena at 100 %, against the game's own songs; found by ear in the game
OWN_SONGS = ("goal-home", "team-intro")     # the game has songs of its own for each team here
AHEAD = 3 * RATE // 4                # the game asks for more when less than this is left
PAUSE = 1.5                         # seconds without a request: the game has paused the song
BACKGROUND = ("stoppage", "intermission")   # runs on below penalty, hype and goal songs and the TV highlights: waits while one of those has the player
OPENING = ("broadcast", "team-intro", "stoppage", "intermission", "hype")      # one song of the player from the beginning of a match until the puck is dropped
NO_MATCH = 17                   # kind of game in the menus. The teams are then those of a picture behind the menu
OWN_MAN = 45.0                      # seconds: who has had the same man for so long plays as one man
ALONE_FOR = 30.0                    # seconds: after the introduction the game can be without a song for up to ten
LEFT_GAP, LEFT_END = 2.0, 1.5       # seconds: a match that was left has its next whistle song by then; without a menu song for so long it is heard again
DIP, DIP_IN, DIP_OUT = .7, .15, .8       # the music while a horn sounds (a line can say it: under_horn); seconds down and up again
FADE_OUT = 1.5                      # seconds, in the arena: a song ends so softly before the puck is dropped, or when the game's own song is over
SETTLE = 4.0                        # seconds after the puck is dropped: the game goes on with its songs for about two, then pauses or ends them
LAST_MINUTES = 120                  # on the game's clock
FLOW = 2.0                          # seconds a song of the player goes on without a listener, when the game's song ran to its end


def config_folder():
    base = os.environ.get("APPDATA") if sys.platform == "win32" else os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config")
    return os.path.join(base or os.path.expanduser("~"), "nhl27-music-manager")


_tables = {}


def louder(data, volume):
    """The same sound at another volume. Peaks are rounded off instead of cut."""
    if volume == 1 or not data:
        return data
    table = _tables.get(volume)
    if table is None:
        def bend(v):
            x = abs(v) / 32768 * volume
            return int(math.copysign(32767 * (x if x <= .6 else .6 + .37 * math.tanh((x - .6) / .37)), v))
        if len(_tables) > 12:
            _tables.clear()
        table = _tables[volume] = [bend(v) for v in (*range(32768), *range(-32768, 0))]     # a negative value counts from the end
    return array.array("h", map(table.__getitem__, array.array("h", data))).tobytes()


def name_code(name):
    """What the game has in place of a name while a match runs (FNV-1, 32 bit)."""
    h = 0x811C9DC5
    for b in name.encode():
        h = (h * 0x01000193 & 0xFFFFFFFF) ^ b
    return h


def fade(data):
    """The first second as it is, then out."""
    a, step = array.array("h", data), RATE // 100 * 2       # both channels of 10 ms
    first, n = RATE * 2, max(1, len(a) - RATE * 2)
    for i in range(first, len(a), step):
        k = 1 - (i - first) / n
        a[i:i + step] = array.array("h", [int(x * k) for x in a[i:i + step]])
    return a.tobytes()


def usual_fade(moment):
    """Seconds of fade-out of a line that says nothing. 0: the game does not cut this line in the middle, or it is a horn."""
    return FADE_OUT if moment in (*ARENA, "my-goal", "player-goal") and moment != "goal-horn" else 0


def rise(data, at, long):
    """The beginning of a song: louder and louder. at: seconds of it that came before this."""
    if not data or at >= long:
        return data
    a, step = array.array("h", data), RATE // 100 * 2
    for i in range(0, min(len(a), int((long - at) * RATE) * 2), step):
        k = (at + i / 2 / RATE) / long
        a[i:i + step] = array.array("h", [int(x * k) for x in a[i:i + step]])
    return a.tobytes()


def fall(data, left, long):
    """The end of a song: softer and softer. left: seconds until it is over, at the beginning of this."""
    if not data or left - len(data) / FRAME / RATE >= long:
        return data
    a, step = array.array("h", data), RATE // 100 * 2
    for i in range(max(0, int((left - long) * RATE)) * 2 // step * step, len(a), step):
        k = max(0, min(1, (left - i / 2 / RATE) / long))
        a[i:i + step] = array.array("h", [int(x * k) for x in a[i:i + step]])
    return a.tobytes()


def dip(data, at, begin, end, low=DIP):
    """The music makes room for a horn that sounds from begin to end. at: when the first of this sound is heard."""
    if not data or low >= 1 or at > end + DIP_OUT or at + len(data) / FRAME / RATE < begin:
        return data
    a, step = array.array("h", data), RATE // 100 * 2       # both channels of 10 ms
    for i in range(0, len(a), step):
        t = at + i / 2 / RATE
        k = max(0, min(1, (t - begin) / DIP_IN, 1 - (t - end) / DIP_OUT))
        if k:
            k = 1 - (1 - low) * k
            a[i:i + step] = array.array("h", [int(x * k) for x in a[i:i + step]])
    return a.tobytes()


def new_volumes(events):
    """Settings from before ARENA_GAIN was part of the 100 %: the same loudness on the new scale, in steps of 5 %."""
    for key, c in events.items():
        if "volume" in c and key.partition(":")[0] in ARENA:
            c["volume"] = max(.1, min(1.5, round(c["volume"] / ARENA_GAIN * 20) / 20))
            if c["volume"] == 1:
                del c["volume"]


def only_files(events):
    """The music player is for music. An event with it goes back to the game's own sound, or to the setting for all teams."""
    return {k: c for k, c in events.items() if c.get("source") != "player" or k.partition(":")[0] not in TRIGGERS}


def without_volume(conf):
    return {k: v for k, v in conf.items() if k != "volume"}


def clip(text):
    """One line of the game's pop-up."""
    text = " ".join("".join(c if c.isprintable() else " " for c in text).split())
    return text if len(text) <= 60 else text[:57].rstrip() + "..."


class Event:
    """What plays at one event. Sources: Deck (files) or the one PlayerSource that all events share."""

    def __init__(self, key, conf, source):
        self.key, self.conf, self.source, self.base = key, conf, source, key.partition(":")[0]
        self.base = LINE_OF.get(self.base, (self.base,))[0]     # a moment behaves as its line
        self.single = key.startswith("goal-horn")       # the game may lay several horns over each other, only one is replaced
        self.share = max(0.0, min(1.0, float(conf.get("share", 1.0))))
        self.volume = 1.0
        self.set_volume(conf)
        self.count = 0.0
        self.own = self.decide()
        self.go_on = (conf["source"] != "song" or self.base == "team-intro") and bool(conf.get("go_on", self.base in GO_ON))     # no puck ends an intro: silence there is a game that stands still

    def set_volume(self, conf):
        seconds = lambda name, usual: max(0.0, min(5.0, float(conf.get(name, usual))))
        self.fade_in, self.fade_out = seconds("fade_in", 0), seconds("fade_out", usual_fade(self.base))
        self.under_horn = max(0.0, min(1.0, float(conf.get("under_horn", DIP))))
        self.conf, self.volume = conf, round(max(.1, min(1.5, float(conf.get("volume", 1.0)))), 2)
        self.gain = round(self.volume * (ARENA_GAIN if self.base in (*ARENA, "my-goal", "player-goal") else 1), 3)
        self.ready = self.gain, self.fade_in    # what lies ready in the game is made for these

    def decide(self):
        """Is the next song one of ours? Spread evenly: 0.25 = game, game, game, own."""
        self.count += self.share
        if self.count >= 1.0 - 1e-9:
            self.count -= 1.0
            return True
        return False


class Opening(Event):
    """The song of a team intro in the tune that the game plays before it, from the first picture of the match. Same source, same turn;
    the loudness is that of the Broadcast line."""

    def __init__(self, intro):
        self.intro = intro
        super().__init__("broadcast", dict(intro.conf), intro.source)
        self.go_on = True

    own = property(lambda self: self.intro.own, lambda self, new: None)     # the intro takes its turn when it begins itself

    def decide(self):
        return self.intro.own


class Voice:
    """A game song that is running with other sound in it."""

    def __init__(self, event, data, total=0):
        self.event, self.source, self.sent, self.tail, self.owed = event, event.source, len(data) // FRAME, data, 0
        self.total = total                      # length of the game's song in blocks
        self.waited = False                     # another song had the sound for a while
        self.patience = 0                       # until when the song before still fills the wait for a new one
        self.wait = False                       # the player is still on its way to the next song
        self.have, self.since = self.sent, time.monotonic()     # what lay ready in the game, and when
        self.begin, self.needs, self.db = self.since, [], []    # for the log
        self.measure(data)
        self.paused, self.laid = False, 0       # laid: length of the new song that waits for the next whistle
        self.behind = False                     # a match that was left goes on below the menu: not heard
        self.fresh = 0                          # where in this song of the game ours began, in frames
        self.leaving = False                    # it fades out, and no more of it is sent
        self.early, self.before = False, None   # the game has only made it ready, it does not run yet; the song that had the sound before
        self.expect(self.sent)

    def expect(self, ahead):
        self.due = time.monotonic() + max(0, ahead - AHEAD) / RATE + PAUSE

    def add(self, data):
        self.sent += len(data) // FRAME
        self.have += len(data) // FRAME
        self.tail = (self.tail + data)[-KEEP:]
        self.measure(data)

    def measure(self, data):
        """Loudness of what is sent, in dB for every quarter of a second."""
        for i in range(0, len(data) if len(self.db) < 120 else 0, RATE // 4 * FRAME):
            a = array.array("h", data[i:i + RATE // 4 * FRAME])[::9]
            self.db.append(round(10 * math.log10(max(1e-9, sum(map(operator.mul, a, a)) / max(1, len(a)) / 2 ** 30))))

    def left(self):
        """What the game still has of this song, not heard yet."""
        n = int(self.have - (time.monotonic() - self.since) * RATE) * FRAME
        return self.tail[-n:] if 0 < n <= len(self.tail) else b""

    def drop(self):
        """Nothing lies ready in the game any more."""
        self.tail, self.have, self.laid, self.owed = b"", 0, 0, 0

    def unheard(self, played):
        n = max(0, self.sent - played) * FRAME
        return self.tail[-n:] if 0 < n <= len(self.tail) else b""


class Manager:
    def __init__(self, path, log=None):
        self.path, self.base, self.log = path, os.path.dirname(os.path.abspath(path)), log
        self.lock = threading.RLock()
        self.conf = dict(port=PORT, player="auto", events={}, volumes=2)
        if os.path.isfile(path):
            try:
                with open(path, encoding="utf-8") as f:
                    conf = json.load(f)
                if "volumes" not in conf:
                    new_volumes(conf.get("events", {}))
                self.conf.update(conf, events=only_files(conf.get("events", {})))
            except (ValueError, TypeError, AttributeError):         # damaged: put aside, begin with new ones
                os.replace(path, path + ".damaged")
        self.horns = self.conf.setdefault("horns", {})      # place of a game horn -> team. Learned: the horn in the introduction comes just before the team's intro
        self.reading = None                     # how much of the game's folder is read, 0 to 1, while the song list is made
        self.load_songs()
        self.no_facts()
        self.begins = False                     # no face-off yet in this period
        self.drop, self.dropped, self.songs_now = 0, 0, {}      # when the puck will be dropped, and when it was; the game's songs of the arena that run: voice -> (song, length)
        self.goal = 0                           # until when a goal song can come
        self.swap, self.swapped = {}, set()     # songs that are switched off -> what plays instead; those of them where it does so now
        state = self.at(self.conf.get("state", "state")); os.makedirs(state, exist_ok=True)
        self.gone = set()
        self.library = Library(os.path.join(state, "loudness.json"))
        self.conn, self.player, self.events, self.by_song = None, None, {}, {}
        self.openings = {}                      # team intro setting -> the same in the tune before it
        self.voices, self.last_cue, self.last_rules = {}, 0, None
        self.home = None                        # the team whose arena this is, known from its intro or goal song
        self.horn = ("", 0)                     # the last horn, and when it began
        self.match = False                      # a match has begun, no menu song since then
        self.menu_heard = False                 # the player's song was heard in the menus since the last match
        self.opening, self.alone = False, 0     # the puck has not been dropped yet; since when no song of the player is running in that time
        self.no_match_left()
        self.dip = 0, 0, 0                      # the horn that sounds now: its voice, begin and end
        self.popup, self.popup_last = None, None    # text in the game's pop-up now, and the last one that was not empty
        self.playing, self.shown = None, 0      # for the window: (event, title, own), and the voice it is about
        self.problems, self.missing = {}, []    # event -> what is wrong with its source; programs that the settings need and that are not there
        self.found, self.error, self.applying = {}, "", threading.Lock()
        self.left_out = {}                      # playlist file -> its lines that cannot be used
        self.faceoff = faceoff.Faceoff(self)    # brings the patch file into the game

    def at(self, path):
        return os.path.join(self.base, os.path.expanduser(path))

    # --- the list of the game's songs

    def load_songs(self):
        try:
            with open(self.at(self.conf.get("songs", "songs.json")), encoding="utf-8") as f:
                info = json.load(f)
        except (OSError, ValueError):
            info = {}
        songs, self.root = info.get("songs", []), info.get("root", "")         # root: the player's copy of the game
        now = game_songs.game_version(self.root) if self.root else ""
        self.list_problem = "Song list missing" if not songs else "Game folder not found" if not os.path.isdir(self.root) else game_songs.UPDATED if info.get("version", 0) < game_songs.VERSION or now and now != info.get("game") else ""
        self.keys = {s["id"]: keys_of(s["places"]) for s in songs}
        # Goal songs that are menu songs too count as goals only right after a goal horn.
        self.also = {s["id"]: k for s in songs if self.keys[s["id"]][-1:] == ["goal-home"] and (k := keys_of([p for p in s["places"] if "music_fb/fe/" in p]))}
        self.numbers = {}                       # for songs without a title
        self.places = {s["id"]: s["places"][0] for s in songs}
        self.names = {i: p.rsplit("/", 1)[-1] for i, p in self.places.items()}
        for k in [k for k in self.horns if k.isdigit()]:        # in older versions this was the number of the song, and another list can have other numbers
            if int(k) in self.places:
                self.horns[self.places[int(k)]] = self.horns.pop(k)
        self.men = info.get("players", [])      # of the game's own rosters: [name, team]
        self.teams = info.get("teams", [])      # of all leagues: {id, key, name, league}
        self.changed = info.get("changed", {})  # line -> how many of its sounds another mod changed: they are not known, so they play as they are
        self.team_keys = {t["id"]: t["key"] for t in self.teams}
        NAMES.clear(); NAMES.update({t["key"]: t["name"] for t in self.teams if t["key"].isdigit()})
        self.songs = songs                      # last: the window looks at any time, and takes all the rest when this is new

    def read_game(self, folder):
        """Make the song list from the player's copy of the game. Takes some seconds, so it runs beside the window."""
        if self.reading is not None:
            return
        self.reading, root = 0.0, None
        try:
            root = game_songs.find_game(folder)
            if not root:
                self.list_problem = game_folder.why(folder)
                return
            info, _ = game_songs.make(root, lambda part: setattr(self, "reading", part))
            game_songs.save(info, self.at(self.conf.get("songs", "songs.json")))
            with self.lock:
                self.load_songs()
                if self.conn:
                    self.send_table()
                self.build()
        except (game_songs.GameError, OSError) as e:
            self.list_problem = game_folder.why_not_read(root, str(e)) if isinstance(e, game_songs.GameError) else str(e)
        finally:
            self.reading = None

    def send_table(self):
        self.send(TABLE, b"".join(struct.pack("<QIIII", int(h, 16), n, layer, s["id"], s["blocks"]) for s in self.songs for h, n, layer in s["keys"]))

    # --- settings

    def save(self):
        if self.error:                          # another window is open: its settings count
            return
        with self.lock:
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.conf, f, indent=1, ensure_ascii=False)
            os.replace(tmp, self.path)

    def scan(self):
        """Look for the files of all events. Not under the lock: a slow disk must not hold up the sound."""
        paths = {c["path"] for c in self.conf["events"].values() if c.get("path") and c.get("source") in ("song", "list")}
        lost = {p: [] for p in paths}
        self.found = {p: find_tracks(self.at(p), lost[p]) for p in paths}
        self.left_out = lost
        self.library.measure([t for tracks in self.found.values() for t in tracks])

    def apply(self, player=None, events=None, off=None):
        """New settings, also in the middle of a game."""
        with self.applying:
            with self.lock:
                self.conf.update({k: v for k, v in (("player", player), ("events", only_files(events) if events is not None else None), ("off", off)) if v is not None})
            self.save()
            before = set(self.found)
            self.scan()
            if set(self.found) - before:
                self.library.wait(5)            # a new song starts at the right loudness the first time too
            self.build()

    def build(self):
        """Settings -> events. What did not change keeps its place in the list; a song that is running plays on."""
        lost = player.backend().missing() if player.backend() and any(c.get("source") == "player" for c in list(self.conf["events"].values())) else []
        with self.lock:
            old, self.events, self.problems = self.events, {}, {}
            ready, need = ffmpeg.there(), set()
            wanted = {k: c for k, c in self.conf["events"].items() if c.get("source", "game") != "game"}
            off = set(self.conf.get("off", []))         # songs that are switched off: places of the game's, paths of the player's own
            uses_player = any(c["source"] == "player" for c in wanted.values()) and self.conn is not None
            if self.player and (not uses_player or self.player.choice != self.conf["player"]):
                gone, self.player = self.player, None
                threading.Thread(target=gone.close, daemon=True).start()
            if uses_player and self.player is None and player.backend() and not lost:
                self.player = player.PlayerSource(self.conf["player"], self.pump)
                self.player.cues, self.player.cue_data, self.player.voice, self.player.flow = {}, b"", None, 0
                self.player.open()
            for key, c in wanted.items():
                before, tracks = old.get(key), []
                if c["source"] in ("song", "list"):
                    if not ready:
                        need.add("FFmpeg"); self.problems[key] = "FFmpeg is missing"
                        continue
                    found = [t for t in self.found.get(c.get("path"), []) if self.library.info(t)]
                    tracks = [t for t in found if t not in off or c["source"] == "song"]
                    if not tracks:
                        self.problems[key] = "all songs are off" if found else "no playable file"
                        continue
                if c["source"] == "player" and player.backend() is None:
                    self.problems[key] = "no player support on this system yet"
                elif c["source"] == "player" and lost:
                    need.update(lost); self.problems[key] = " and ".join(lost) + (" are missing" if len(lost) > 1 else " is missing")
                if before and without_volume(before.conf) == without_volume(c) and (c["source"] != "player" or before.source is self.player):
                    self.events[key] = old.pop(key)
                    self.events[key].set_volume(dict(c))        # also heard in the song that is running
                    if tracks:
                        self.change(before.source, tracks)
                    continue
                source = None
                if c["source"] == "player":
                    source = self.player
                elif c["source"] in ("song", "list"):
                    source = Deck(self.library, tracks, bool(c.get("shuffle", False)), c.get("seed"), float(c.get("start", 0)) if c["source"] == "song" else 0, key.partition(":")[0] in TRIGGERS)
                    source.cues, source.cue_data, source.voice, source.flow = {}, b"", None, 0
                self.events[key] = Event(key, dict(c), source)
            self.openings = {k: self.opening_of(k, e) for k, e in self.events.items() if e.base == "team-intro" and e.source is not None}
            if self.build_swaps(old, off, ready):
                need.add("FFmpeg")
            self.missing = sorted(need)
            for e in old.values():
                if isinstance(e.source, Deck) and not any(v.source is e.source for v in self.voices.values()):
                    e.source.close()
            self.link()

    def opening_of(self, key, intro):
        o = self.openings.get(key)
        if o is None or o.intro is not intro:
            return Opening(intro)
        o.set_volume(dict(intro.conf))
        return o

    def opening_tune(self, known):
        """What plays in the tune before the team intro: its song, unless the Broadcast line has a setting. None: the game's own.
        A team with a setting of its own needs the home team, and that is not known in every version of the game."""
        conf = self.conf["events"]
        if conf.get("broadcast", {}).get("source", "game") != "game":
            return None
        teams = [k for k in conf if k.startswith("team-intro:")]
        return self.openings.get(f"team-intro:{known}" if f"team-intro:{known}" in teams else "team-intro" if known or not teams else "")

    def build_swaps(self, old, off, ready):
        """The game picks its songs itself. One that is switched off gets the sound of another song of the same line, or silence.
        True: FFmpeg would be needed for that."""
        lost = False
        gone = {s["id"] for s in self.songs if s["places"][0] in off}
        for line in {k[-1] for s in gone for k in (self.keys[s], self.also.get(s)) if k}:
            songs = {s["places"][0]: s for s in self.songs if s["id"] not in gone and s.get("data") and self.keys[s["id"]] == [line]} if line not in ALONE else {}
            if songs and not os.path.isdir(self.root):
                self.problems.setdefault(line, "game folder not found: songs that are off are silent")
                songs = {}
            if songs and not ready:
                self.problems.setdefault(line, "FFmpeg is missing: songs that are off are silent")
                songs, lost = {}, True
            key, before = line + "!", old.get(line + "!")
            if before and bool(before.source) == bool(songs):
                self.events[key] = old.pop(key)
                if songs:
                    before.source.songs = songs
                    self.change(before.source, list(songs))
                continue
            source = GameDeck(self.root, songs, line in TRIGGERS) if songs else None
            if source:
                source.cues, source.cue_data, source.voice, source.flow = {}, b"", None, 0
            e = self.events[key] = Event(line, dict(source="list" if songs else "silent"), source)
            e.gain, e.go_on = 1.0, False        # the game's own songs are as loud as they should be
            e.fade_out, e.ready = 0, (1.0, 0)   # and end as it ends them
        self.gone = gone
        return lost

    def change(self, deck, tracks):
        """Songs were switched on or off. One that is off now stops, also in the middle."""
        if deck.only(tracks):
            return
        if deck.voice is None:
            self.drop_cues(deck)
        deck.next_track()
        v = self.voices.get(deck.voice)
        if v and v.paused:                      # it lies ready for the next whistle
            self.ask(deck.voice, v)

    def keys_now(self, song):
        return self.also[song] if song in self.also and not self.goal else self.keys.get(song) or []

    def link(self):
        """Which event decides about each game song: the team's setting first, then the one for all teams."""
        conf, self.by_song, known = self.conf["events"], {}, self.home_team()
        self.shooter = self.scorer()
        self.swap = {s: self.events[k[-1] + "!"] for s in self.gone if (k := self.keys_now(s))}
        for s in self.keys:
            keys = self.keys_now(s)
            if not keys:
                continue
            home = self.horns.get(self.places[s], self.home) if keys[-1] == "goal-horn" and not known else self.home
            here = [f"{keys[-1]}:{home}"] if home and keys[-1] in ARENA else []
            if self.mine and keys[-1] in ("goal-home", "goal-away") and "my-goal" in self.events:
                self.by_song[s] = self.events["my-goal"]
                continue
            if self.shooter and keys[-1] in ("goal-home", "goal-away"):
                if self.shooter in self.events:
                    self.by_song[s] = self.events[self.shooter]
                continue                        # else: this player keeps the game's own
            if (m := next((k for m, lines in LINE_OF.items() if m in self.hits and keys[-1] in lines for k in (f"{m}:{home}", m) if k in conf), None)) and (m in self.events or conf[m].get("source") == "game"):
                if m in self.events:
                    self.by_song[s] = self.events[m]
                continue
            if keys[-1] == "broadcast" and "broadcast_intro_" in self.names[s] and (o := self.opening_tune(known)):
                self.by_song[s] = o
                continue
            for k in (keys[:-1] + here if keys[-1] == "team-intro" and not known else here + keys[:-1]) + [keys[-1]]:
                if ":" in k and conf.get(k, {}).get("source") == "game":
                    break                       # this team keeps the game's own
                if k in self.events:
                    self.by_song[s] = self.events[k]
                    break
        self.last_rules = None
        for k, e in self.events.items():        # another arena: its songs do not have to lie ready any more
            if not self.near(k) and isinstance(e.source, Deck) and e.source.voice is None and e.source.cues:
                self.drop_cues(e.source)
                e.source.close()
        self.prepare_all()

    def near(self, key):
        """Can this event come next? Its music then lies ready. Before the arena is known: also the goal and intro songs of
        single teams, unless there are many of them (each needs a running FFmpeg)."""
        event, _, team = key.partition(":")
        if event in LINE_OF and event not in self.hits:
            return False
        if event == "player-goal":
            return key == self.shooter
        if not team or team == self.home or (event == "goal-horn" and self.home is None and team in self.horns.values()):
            return True
        return self.home is None and event in OWN_SONGS and sum(k.split(":")[0] in OWN_SONGS for k in self.events if ":" in k) <= 8

    def home_team(self):
        """The home team as the game says it. None: no match, or a team or game it is not known for. Then the songs tell, for the clubs that have their own."""
        f = self.facts
        return self.team_keys.get(f["teams"][0]) if f and (f["type"] != NO_MATCH or self.match) else None

    def set_home(self, team):
        if team != self.home:
            self.home = team
            self.event(event="arena", team=team)
            self.link()

    def in_game(self, key):
        """The game's own songs of an event. A team without songs of its own for it: those of all teams."""
        event, colon, team = key.partition(":")
        key = "goal-home" if event in ("my-goal", "player-goal") else LINE_OF[event][0] + colon + team if event in LINE_OF else key
        songs = [s for s in self.songs if key in self.keys[s["id"]]]
        return songs or (self.in_game(key.split(":")[0]) if ":" in key else [])

    def shared(self, key):
        """A line of a team where the game has no songs that belong to this team alone."""
        return ":" in key and not key.startswith("player-goal") and not any(key in self.keys[s["id"]] for s in self.songs)

    def title(self, song):
        """Title of a game song. Without one: its team, or the line it belongs to and a number."""
        name = self.names[song["id"]]
        if "goalhorn" in name:
            team = self.horns.get(song["places"][0])
            return "Horn " + name.split("#")[1] + (f" - {team_name(team)}" if team else "")
        if not song.get("title") and (m := re.search(r"soundtrack_([a-z]+)_goal", name)):
            return team_name(m[1]) + " goal song"
        if song.get("title"):
            return song["title"]
        if not self.numbers:
            for s in self.songs:
                line = (self.keys[s["id"]] or ["?"])[-1]
                self.numbers[s["id"]] = self.numbers[line] = self.numbers.get(line, 0) + 1
        keys = self.keys[song["id"]] or ["?"]
        teams = [team_name(k.split(":")[1]) for k in keys[:-1]]
        what = "Organ" if "organ" in name else re.sub("(song|scene|highlight|moment|[Ww]histle)s$", r"\1", LABELS.get(keys[-1], "Song"))
        return " / ".join(teams) if len(self.in_game(keys[0])) == 1 and teams else f"{' / '.join(teams) or what} {self.numbers[song['id']]}"

    def count(self, key):
        return len(self.in_game(key))

    # --- to the game

    def send(self, kind, payload):
        if self.conn:
            self.conn.sendall(struct.pack("<IB", len(payload) + 1, kind) + payload)

    def event(self, **what):
        if self.log:
            self.log.write(json.dumps(dict(t=round(time.time(), 3), **what)) + "\n"); self.log.flush()

    def prepare(self, source):
        """Lay the first seconds of the next own song ready, so that it starts without a gap. Events that share the source can
        have different volumes: one cue for each."""
        if not self.conn or source is None or source.voice is not None:
            return
        volumes = {e.ready for k, e in self.events.items() if e.source is source and e.own and self.near(k)}
        volumes |= {o.ready for o in self.openings.values() if o.source is source and o.own and o in self.by_song.values()}
        if not source.cues:
            if not volumes or getattr(source, "live", False) and (source.held or not source.settled()):
                return
            source.cue_data = source.read(CUE_FRAMES)
        elif not volumes:
            return
        for volume in volumes - set(source.cues):
            self.last_cue += 1
            source.cues[volume] = self.last_cue
            self.send(CUE, struct.pack("<I", self.last_cue) + louder(rise(source.cue_data, 0, volume[1]), volume[0]))
        for volume in set(source.cues) - volumes:
            self.send(CUE, struct.pack("<I", source.cues.pop(volume)))

    def drop_cues(self, source, used=0):
        for cue in source.cues.values():
            if cue != used:
                self.send(CUE, struct.pack("<I", cue))
        source.cues, source.cue_data = {}, b""

    def prepare_all(self):
        for source in {id(e.source): e.source for e in self.events.values()}.values():
            self.prepare(source)
        self.send_rules()

    def send_rules(self):
        rules, known, swapped = [], {}, set()
        for s in {**self.by_song, **self.swap}:
            for e in (self.by_song.get(s), self.swap.get(s)):       # a song that is off: never the game's own, also when nothing of the player's comes
                if id(e) not in known:
                    known[id(e)] = self.rule(e)
                if known[id(e)]:
                    rules.append((s, *known[id(e)]))
                    if e is self.swap.get(s):
                        swapped.add(s)
                    break
        self.swapped = swapped
        if self.conn and rules != self.last_rules:
            self.send(RULES, b"".join(struct.pack("<III", *r) for r in rules))
            self.last_rules = rules

    def rule(self, e):
        """What the game does with the songs of this event now. None: it plays them itself."""
        if e is None or not e.own:
            return None
        if e.source is None:
            return (SILENT, 0) if e.conf["source"] == "silent" else None
        if not getattr(e.source, "live", False) or ((e.source.cues or e.source.ready() or e.source.coming() or e.source.voice in self.voices) and e.source.alive()):
            return OWN, e.source.cues.get(e.ready, 0)
        if self.opening and e.base in OPENING and e.source.alive() and len(e.source.stock) >= RATE // 4 * FRAME:
            return OWN, 0                       # the same song goes on, also when little of it lies ready
        return None

    def send_popup(self):
        """Title and artist of the own song that can be heard now, for the pop-up of the game. None: the game's own text."""
        text = None
        for voice, v in self.voices.items():
            if v.source.voice == voice and not v.paused and not v.wait and not v.event.single:
                text = v.source.text
        text = tuple(clip(t) for t in text) if text and clip(text[0]) else None
        if self.conn and text != self.popup:
            again = text is not None and text != self.popup_last        # also when the game believes that its song is the same
            self.send(POPUP, struct.pack("<I", again) + (b"\0".join(t.encode() for t in text) + b"\0" if text else b""))
            self.popup, self.popup_last = text, text or self.popup_last

    def pump(self):
        """New sound from the player, or a change of its state."""
        with self.lock:
            try:
                p = self.player
                if p is None or not self.conn:
                    return
                v = self.voices.get(p.voice)
                if v and v.owed and (p.stock or p.ready()):
                    self.give(p.voice, v)
                if not p.cues and p.voice is None:
                    self.prepare(p)
                self.send_rules()
                self.send_popup()
            except OSError:
                pass                            # the receiving side sees that the game is gone

    def others(self, source, voice):
        """More songs of the game that run, or wait, with this source."""
        return [(k, o) for k, o in self.voices.items() if o.source is source and k != voice and not o.behind]

    def no_match_left(self):
        self.left = False                       # the match was left, and the game goes on with its whistle songs below the menu, not heard
        self.menu_songs, self.menu_end, self.arena_songs, self.arena_end = set(), 0, set(), 0       # the game's songs that run now, and when the last one ended

    def place_of(self, voice, key):
        """Notes a song of the menus or the arena. True: it belongs to a match that was left, and nobody hears it."""
        now, below = time.monotonic(), False
        if key in MENUS:
            self.menu_songs.add(voice)
            self.left = self.left or bool(self.arena_songs)
        elif key in MATCH:
            below = self.left and key in BACKGROUND and (bool(self.arena_songs) or now - self.arena_end < LEFT_GAP)
            if self.left and not below:         # a new match
                self.left = False
                for o in self.voices.values():
                    o.behind = False
            self.arena_songs.add(voice)
        return below

    def start_below(self, voice, e, action, cue, from_cue, total):
        """A song that nobody hears: the player's music stays with the menu."""
        if e is None or action != OWN or e.source is None:
            return
        s, v = e.source, Voice(e, b"", total)
        v.behind = v.waited = True
        self.voices[voice] = v
        if from_cue:
            if cue in s.cues.values():          # it lay ready for the next menu song
                s.give_back(s.cue_data)
                self.drop_cues(s, cue)
            self.ask(voice, v)
        e.own = e.decide()
        self.prepare(s)
        self.send_rules()

    def ask(self, voice, v):
        """Drop what lies ready in the game. A song that is really running then asks for sound at once, a paused one when it goes on."""
        v.drop()
        self.send(REPLACE, struct.pack("<I", voice))

    def take(self, voice, v):
        """The source is free and this song is running: the sound goes on in it."""
        s = v.source
        if s.cues:
            s.give_back(s.cue_data)
            self.drop_cues(s)
        s.voice, s.flow, v.paused = voice, 0, False
        if getattr(s, "live", False):
            v.wait = not s.ready() and len(s.stock) < RATE // 4 * FRAME
            s.set_busy(True)
        self.event(event="take", voice=voice, name=s.name)
        self.playing, self.shown = (v.event.key, s.name, True), voice

    def hand_back(self, voice, v):
        """This song does not ask for more: the game has only made it ready (it does that three seconds before a loop starts again).
        The sound goes back to one that runs, at the place where that one would be now."""
        run = [(k, o) for k, o in self.others(v.source, voice) if not o.paused]
        if not run:
            return
        k, o = next((r for r in run if r[0] == v.before), run[-1])
        v.source.give_back(v.left())
        v.paused = v.early = True
        self.event(event="early", voice=voice)
        self.ask(voice, v)
        self.take(k, o)
        self.ask(k, o)
        o.expect(0)

    def give(self, voice, v):
        if v.wait:
            if not v.source.ready() or (time.monotonic() < v.patience and not v.source.settled()):
                return
            v.wait = False
            if voice == self.shown:
                self.playing = (v.event.key, v.source.name, True)
            for k, o in self.others(v.source, voice):       # the song before has filled the wait
                self.ask(k, o)
        data = v.source.read(min(v.owed, 4 * RATE))
        v.owed -= len(data) // FRAME
        if data:
            now = time.monotonic()
            at = max(now, v.since + v.have / RATE)
            heard = self.shape(v, data)
            v.add(data)
            self.send(SOUND, struct.pack("<I", voice) + louder(dip(heard, at, *self.dip[1:], v.event.under_horn) if v.event.base in OPENING else heard, v.event.gain))
        v.expect(RATE - v.owed)

    def horn_begins(self, voice, e, action, total):
        """The music that runs dips while the horn sounds. A file can be shorter than the game's horn."""
        if action == SILENT:
            return
        now, long = time.monotonic(), total * 256 / RATE
        if action == OWN and e is not None and e.conf.get("path"):
            own = (self.library.info(self.at(e.conf["path"])) or {}).get("seconds", 0) - float(e.conf.get("start", 0))
            long = min(long, own) if own > 0 else long
        self.dip = voice, now, now + long
        self.send_again()

    def send_again(self):
        """A second of the music lies ready in the game: the same once more, with the dip as it is now."""
        for voice, v in self.voices.items():
            data = v.left() if v.source.voice == voice and v.event.base in OPENING and not v.paused else b""
            if data:
                now = time.monotonic()
                v.sent += len(data) // FRAME            # what is dropped counts as played
                v.have, v.since, v.owed = len(data) // FRAME, now, 0
                self.send(REPLACE, struct.pack("<I", voice) + louder(dip(data, now, *self.dip[1:], v.event.under_horn), v.event.gain))
                v.expect(v.have)

    def watch(self):
        """The game pauses a stoppage song while the puck is in play. Then the next song is laid ready for the next whistle."""
        while True:
            time.sleep(.1)
            with self.lock:
                try:
                    p = self.player
                    if p and p.flow and p.voice is None and time.monotonic() > p.flow:      # nobody took the song over: a new one
                        p.flow = 0
                        self.drop_cues(p)
                        p.next_track()
                    if self.opening and p and p.voice is None and self.alone and time.monotonic() > self.alone + ALONE_FOR:
                        self.opening, self.alone = False, 0
                        self.drop_cues(p)
                        p.next_track()
                    if self.left and not self.menu_songs and time.monotonic() > self.menu_end + LEFT_END:      # no menu any more
                        self.left = False
                        for voice, v in self.voices.items():
                            if v.behind:
                                v.behind = False
                                self.ask(voice, v)
                    if self.goal and time.monotonic() > self.goal:
                        self.goal = 0
                        self.link()
                    self.before_drop(time.monotonic())
                    for voice, v in list(self.voices.items()):
                        s = v.source
                        if s.voice != voice or v.leaving:
                            continue
                        if v.event.go_on:
                            if not v.owed and time.monotonic() > v.due - (0 if len(v.needs) > 1 else PAUSE - .3):
                                self.hand_back(voice, v)
                            continue
                        if not v.paused and not v.owed and time.monotonic() > v.due:
                            v.paused, self.opening = True, False         # the puck is in play
                            self.event(event="pause", voice=voice)
                            self.reseat()
                            if self.voices.get(voice) is not v:
                                continue
                            if any(not o.paused for _, o in self.others(s, voice)):     # another one may be running
                                self.release(s)
                                continue
                            s.next_track()
                            if getattr(s, "live", False):
                                s.set_busy(False)
                                if s.coming():          # the whistle can come before the new song is there: no rest of the old one
                                    v.tail, v.have = b"", 0
                                    self.send(REPLACE, struct.pack("<I", voice))
                        if v.paused and not v.laid and (not getattr(s, "live", False) or s.settled()):
                            data = s.read(CUE_FRAMES)
                            v.fresh = v.sent
                            heard = self.shape(v, data)
                            v.sent += len(data) // FRAME
                            v.tail, v.laid = data, len(data) // FRAME
                            self.send(REPLACE, struct.pack("<I", voice) + louder(heard, v.event.gain))
                            self.event(event="laid", voice=voice, name=s.name)
                    self.send_rules()
                    self.send_popup()
                except OSError:
                    pass

    def release(self, s, wait=.5):
        """The song that had the sound is over, or paused, but others may be running. The one that asks gets it."""
        s.voice, s.flow = None, time.monotonic() + wait
        if getattr(s, "live", False):
            s.set_busy(False)
        for k, o in self.others(s, None):
            self.ask(k, o)

    # --- from the game

    def on_start(self, voice, song, layer, action, cue, blocks, total, from_cue):
        e, keys = self.by_song.get(song), self.keys_now(song) or ["?"]
        if song in self.swapped and action in (OWN, SILENT):
            if e is not None and not e.own:
                e.own = e.decide()
            e = self.swap.get(song, e)
        self.event(event="start", voice=voice, song=song, name=self.names.get(song), key=keys[0], own=e.source.name if action == OWN and e and e.source else None, off=song in self.gone, action=action, volume=e.volume if e else None, gain=e.gain if e else None, cue_frames=from_cue, blocks=blocks, total=total)
        if keys[-1] in ARENA:
            self.songs_now[voice] = song, total
        if self.place_of(voice, keys[-1]):
            return self.start_below(voice, e, action, cue, from_cue, total)
        teams = {k.split(":")[1] for k in keys[:-1]}
        begins = keys[-1] in MATCH and not self.match
        if begins:
            self.match = True
        self.opening = (begins or self.opening) and keys[-1] in (*OPENING, "goal-horn")        # a horn is part of the introduction
        if not self.opening and keys[-1] != "team-intro":
            self.no_intro_came()
        try:
            self.start_song(e, e.intro.base if isinstance(e, Opening) else keys[-1], voice, song, action, cue, from_cue, total, begins)
            if begins:
                self.leave_menu()
                self.menu_heard = False
            elif keys[-1] in MENUS:
                self.match = False
                for o in self.voices.values() if e and self.left else ():
                    o.behind = o.behind or (o.source is e.source and o.event.base in BACKGROUND)
            if self.dropped and time.monotonic() < self.dropped + SETTLE and keys[-1] in PLAY and (v := self.voices.get(voice)) and self.fades(v):
                self.leave(voice, v, .05)       # the game's song was over just before the puck, and it began another one
        finally:
            if keys[-1] == "goal-horn":
                self.horn_begins(voice, e, action, total)
                known, self.goal = self.goal, time.monotonic() + 30
                self.horn = (self.places.get(song, ""), time.monotonic())
                if not known:
                    self.link()
            elif from_cue and time.monotonic() < self.dip[2]:       # it began with sound that was laid ready before the horn
                self.send_again()
            known = self.home_team()
            if len(teams) == 1:
                team = teams.pop()
                if keys[-1] == "team-intro" and time.monotonic() - self.horn[1] < 3 and self.horns.get(self.horn[0]) != team:
                    self.horns[self.horn[0]] = team
                    self.save()
                if known and known != team and keys[-1] == "team-intro":
                    self.event(event="other-intro", team=team, home=known)
                self.set_home(known or team)
            elif known:
                self.set_home(known)
            elif keys[-1] in MENUS or (keys[-1] == "team-intro" and not teams):       # the intro of clubs without one of their own
                self.set_home(None)

    def no_intro_came(self):
        """The rest of a song that began in the tune before the intro waits for that. Without an intro the next match begins with a new one."""
        for s in {id(o.source): o.source for o in self.openings.values()}.values():
            if getattr(s, "rest", False) and s.voice is None:
                s.rest = False
                self.drop_cues(s)
                s.next_track()
                self.prepare(s)

    def new_songs(self, source):
        """Does another event want a new song every time from this source?"""
        return any(e.source is source and not e.go_on for e in self.events.values())

    def leave_menu(self):
        """A match begins: the first whistle has a new song, not the rest of the one from the menu."""
        p = self.player
        if p and p.voice is None and self.new_songs(p):
            self.drop_cues(p)
            p.flow = 0
            p.next_track()
            self.send_rules()

    def fade_menu(self, source, old):
        """A match begins with a new song. The one from the menu fills the wait for it and fades out."""
        if old and not old.paused:
            source.give_back(old.left())
        data = source.read(4 * RATE)            # players need two to four seconds
        source.next_track()
        if source.coming():
            return fade(data)
        source.give_back(data)                  # a player without a "next" button goes on with its song
        return b""

    def start_song(self, e, key, voice, song, action, cue, from_cue, total=0, begins=False):
        if e is not None and e.single and action == OWN and e.source is not None and e.source.voice in self.voices:
            return                              # another layer of the same horn: silent
        if e is not None and action == OWN and e.source is not None and e.base in BACKGROUND:
            owner = self.voices.get(e.source.voice)
            if owner and not owner.paused and owner.event.base not in (*BACKGROUND, *MENUS):
                v = self.voices[voice] = Voice(e, b"", total)
                v.waited = True
                if from_cue:
                    self.ask(voice, v)
                e.own = e.decide()
                self.send_rules()
                return
        over = key == "goal-horn" and self.shown in self.voices        # a horn over music: the music stays in the window
        if not over:
            self.playing, self.shown = (key, self.names.get(song, "?"), False), voice
        if e is None:
            return
        source, fresh, rest = e.source, False, 0
        if action == OWN and source is not None:
            live, out = getattr(source, "live", False), b""
            go_on = e.go_on or (live and self.opening and e.base in OPENING)
            if live and e.base in MENUS:
                self.menu_heard = True
            if begins and live and self.menu_heard:
                data, fresh, old = b"", True, self.voices.get(source.voice)
                if source.cues:                 # the rest of the menu's song lay ready, and the game has just begun with it
                    source.give_back(source.cue_data)
                out = self.fade_menu(source, old)
                if out:
                    data, rest = out, len(out) // FRAME / RATE
                    self.send(REPLACE, struct.pack("<I", voice) + louder(out, e.gain))
                elif from_cue:
                    data = source.read(CUE_FRAMES)
            elif from_cue and cue in source.cues.values():
                data = source.cue_data
            else:                               # the song before still fades out, or waits for a whistle that does not come
                data, fresh, old = b"", True, self.voices.get(source.voice)
                if old and old.paused and old.laid:
                    source.give_back(old.tail)              # a new song that was never heard
                    self.ask(source.voice, old)
                elif old and (go_on or e.base == "team-intro" and isinstance(old.event, Opening)) and not old.paused:
                    source.give_back(old.left())            # from the same place on
                elif getattr(source, "rest", False) and e.base == "team-intro":
                    pass                                    # the tune before it is over: from there on
                elif not getattr(source, "live", False) or (old and not old.paused):
                    rest = self.next_song(source, old)
            self.drop_cues(source, cue)
            before, source.voice, source.flow, source.rest = source.voice, voice, 0, False
            for _, o in self.others(source, voice):
                o.waited = True
            self.voices[voice] = Voice(e, data, total)
            self.voices[voice].before = before
            if getattr(source, "live", False):
                self.voices[voice].patience = time.monotonic() + rest
                self.voices[voice].wait = fresh and not source.ready() and not (go_on and not out and len(source.stock) >= RATE // 4 * FRAME)
                source.set_busy(True)
            if out:
                self.voices[voice].sent += from_cue     # dropped, but the game counts it as played
        e.own = e.decide()
        if action != OWN and source is not None:
            self.prepare(source)
        self.send_rules()
        now = (key, source.name, True) if action == OWN and source is not None else (key, "", True) if action == SILENT else (key, self.names.get(song, "?"), False)
        if not over:
            self.playing = now
        self.send_popup()
        print(f"[{label(e.key)}] {now[1] or 'silence'}" + ("" if now[2] else "   (the game's own)"))

    def next_song(self, source, old):
        """A new song. A player needs about two seconds for that: the song that runs in the game plays on so long. Returns for how long."""
        if not getattr(source, "live", False):
            source.next_track()
            return 0
        data = source.read(2 * RATE)
        source.next_track()
        if not source.coming():                 # a player without a "next" button
            source.give_back(data)
            return 0
        rest = len(old.left()) // FRAME
        if data:
            old.add(data)
            self.send(SOUND, struct.pack("<I", source.voice) + louder(data, old.event.gain))
        return (rest + len(data) // FRAME) / RATE

    def on_need(self, voice, frames):
        v = self.voices.get(voice)
        if v is None or v.behind or v.leaving:
            return
        if v.source.voice != voice:             # another song has the sound; this one is asked again when that is over
            v.paused, owner = False, self.voices.get(v.source.voice)
            if owner and not owner.paused:
                if not v.early:
                    v.waited = True
                    return
                v.source.give_back(owner.left())        # now it really runs
                owner.waited, v.before = True, v.source.voice
            elif owner:
                self.release(v.source)
                return
            v.early = False
            self.take(voice, v)
        if v.paused:                            # the whistle: the game goes on with the song
            v.paused, v.laid = False, 0
            self.event(event="resume", voice=voice, name=v.source.name)
            self.playing, self.shown = (v.event.key, v.source.name, True), voice
            if getattr(v.source, "live", False):
                v.source.set_busy(True)
        v.owed += min(frames, 4 * RATE)
        v.have, v.since = max(0, RATE - v.owed), time.monotonic()       # the game asks so that one second lies ready
        if len(v.needs) < 60:
            v.needs.append(round(v.since - v.begin, 2))
        self.give(voice, v)
        self.send_popup()

    def no_facts(self):
        self.shooter = ""                       # the setting of the player who scored last, "" when they have none
        self.now, self.in_play, self.stopped, self.hits = {}, {}, 0, set()      # the moments as the game says them, as they were when the clock last ran, and when it was stopped; those of MOMENTS that are true
        self.facts, self.man, self.mine = {}, (-1, 0), False        # the match as the game sees it; the man the player has, and since when; whether that one scored last

    def scorer(self):
        """The setting of the player who scored last. The game has names as codes made from their letters, so they fit in every team and after a trade."""
        f = self.facts
        if not f or f["scorer"] < 0 or not f["scorer_code"][1]:
            return ""
        for key, c in self.conf["events"].items():
            event, _, name = key.partition(":"); words = name.split(" ")
            if event == "player-goal" and any(name_code(" ".join(words[n:])) == f["scorer_code"][1] and f["scorer_code"][0] in (0, name_code(" ".join(words[:n]))) for n in range(1, len(words))):
                return key
        return ""

    def own_goal(self, old):
        """Did the player's own man score? In Be a Pro the player has the same man all the time. Elsewhere it changes with every pass, and nobody is their own."""
        f = self.facts
        if f["user"] >= 0 and f["user"] != self.man[0]:
            self.man = f["user"], time.monotonic()
        pro = f["locked"] if f["locked"] >= 0 else self.man[0] if time.monotonic() - self.man[1] > OWN_MAN else -1         # Be a Pro says it itself: the man the player is locked to
        if f["scorer"] == old.get("scorer") and f["score"] == old.get("score"):
            return self.mine and f["scorer"] >= 0
        return 0 <= f["scorer"] == pro

    def on_facts(self, v):
        """The match as the game sees it: hook/music.c says what is where."""
        old, before = self.facts, self.home_team()
        n = [x - (1 << 32) if x >> 31 else x for x in v[:24]]; raw = struct.pack(f"<{len(v) - 24}I", *v[24:])
        words = [raw[32 * i:32 * i + 32] for i in range(8)]; text = [w.split(b"\0")[0].decode("utf-8", "replace") for w in words]
        self.facts = dict(type=n[0], started=n[1], review=n[2], scorer=n[3], teams=n[4:6], score=n[6:8], last_scorers=n[8:10], arena=n[10], arena_audio=n[11], user=n[12], locked=n[13],
                          scorer_id=n[14], scorer_team=n[15], scorer_number=n[16], user_id=n[17], user_number=n[18], short=text[:2], names=text[2:4], arena_name=text[4], scorer_name=text[5], user_name=text[6],
                          scorer_code=[int.from_bytes(words[w][:4], "little") if n[22] == 4 else 0 for w in (7, 5)])        # first and last name
        self.look()
        mine, self.mine = self.mine, self.own_goal(old)
        self.event(event="facts", **self.facts, mine=self.mine, sizes=n[19:24], raw=[w.hex() for w in words])
        home = self.home_team()
        if home and home != self.home or before and not home:       # another arena, or the match is over
            self.set_home(home)                 # links too
        elif mine != self.mine or self.scorer() != self.shooter:
            self.link()

    def on_moments(self, v):
        """What happens in the match, as the game itself says it: hook/music.c. A number that is missing is not known in this version of the game."""
        now, ran = {}, self.now.get("Game_IsClockRunning")
        for (name, row, quiet), x in zip(game_patch.MOMENTS, v):
            if x != 0xFFFFFFFF:
                now.setdefault(name, {})[row] = x
        self.now = {n: [r.get(0), r.get(1)] if n.startswith("Team_") else r[0] for n, r in now.items()}
        if self.now.get("Game_IsClockRunning"):
            self.in_play = self.now
        elif ran:
            self.stopped = time.monotonic()
        self.event(event="moments", v=self.now)
        self.look()

    def look(self):
        """Which of MOMENTS are true now? Another one: other music for the songs that come, and for the one that waits for the whistle."""
        hits = {m for m in LINE_OF if self.now_is(m)}
        if hits != self.hits:
            self.hits = hits
            if any(k.partition(":")[0] in LINE_OF for k in self.conf["events"]):
                self.link()
                self.reseat()

    def now_is(self, moment):
        n, f = self.now, self.facts
        if not n or n.get("Game_Clock") is None:
            return False
        if n.get("Game_IsGameOver") and not moment.startswith("goal-"):
            return False
        both = lambda name, d=n: [x or 0 for x in d.get(name) or (0, 0)]
        if moment == "shootout":
            return bool(n.get("Game_SOGame") or n.get("Game_IsPenaltyShot"))
        if moment == "overtime":
            return bool(n.get("Game_OTGame"))
        if moment == "fight":
            return bool(n.get("Fight_IsFight")) or "fight" in self.hits and not n.get("Game_IsClockRunning")
        if moment == "empty-net":
            return any(both("Team_GoaliePulled")) and not n.get("Game_DelayedPenaltyCount") and self.late(n, 2)
        if moment == "last-minutes":
            return self.late(n, 1) and n["Game_Clock"] <= LAST_MINUTES
        home, away = both("Team_Strength")
        if moment in ("power-play", "penalty-kill"):
            return bool(both("Team_OnPowerPlay")[moment == "penalty-kill"])
        if not f or not f.get("score"):
            return False
        d = self.in_play; us, them = f["score"]             # a goal: the players on the ice when it was scored
        if moment.startswith("goal-away-"):
            us, them, moment = them, us, moment.replace("away-", "")
            d = {**d, "Team_OnPowerPlay": both("Team_OnPowerPlay", d)[::-1]}
        if moment == "goal-overtime":
            return bool(d.get("Game_OTGame") or n.get("Game_OTGame"))
        if moment == "goal-tying":
            return us == them > 0
        if moment == "goal-lead":
            return us == them + 1
        return bool(both("Team_OnPowerPlay", d)[moment == "goal-short-handed"])

    def late(self, n, periods):
        """In the third period (1), or in its second half (2)."""
        return n.get("Game_PeriodNumber") == 2 and not n.get("Game_OTGame") and (periods == 1 or n["Game_Clock"] <= 600)

    def reseat(self):
        """The game has one long song for many whistles and pauses it in between. Another moment, and that song gets its music.
        Only while nobody hears it: the clock runs, or was stopped just now."""
        if not (self.now.get("Game_IsClockRunning") or time.monotonic() - self.stopped < .5):
            return
        for voice, (song, total) in list(self.songs_now.items()):
            if self.keys_now(song)[-1:] != ["stoppage"]:
                continue
            v, e = self.voices.get(voice), self.by_song.get(song)
            old = v.event if v else None
            if v and (v.behind or v.source.voice != voice or not v.paused) or e is old or song in self.swapped:
                continue
            if e is not None and (not self.rule(e) or e.source and e.source.voice in self.voices and e.source is not old and (not old or e.source is not old.source)):
                e = None                        # its turn is not now, or its sound is used elsewhere
            if e is old:
                continue
            if v and (e is None or e.source is not v.source):
                s = v.source
                if v.laid:
                    s.give_back(v.tail)         # a new song that was never heard
                s.voice = None
                if getattr(s, "live", False):
                    s.set_busy(False)
            self.event(event="reseat", voice=voice, line=e.key if e else None)
            if e is None or e.source is None:
                self.voices.pop(voice, None)
                self.send(TAKE, struct.pack("<II", voice, SILENT if e else 0))
            else:
                new = Voice(e, b"", total)
                new.sent, new.paused = v.sent if v else 0, True
                if e.source.cues:
                    e.source.give_back(e.source.cue_data)
                    self.drop_cues(e.source)
                self.voices[voice], e.source.voice = new, voice
                self.send(TAKE, struct.pack("<II", voice, OWN))
                self.ask(voice, new)
            if e is not None:
                e.own = e.decide()
            if v and (e is None or e.source is not v.source):
                self.prepare(v.source)
        self.send_rules()

    def on_event(self, what, *more):
        """An event of the match, as the game's own music hears it."""
        self.event(event="happens", what="%08x" % what, more=["%x" % x for x in more])
        now = time.monotonic()
        if what == LINE_UP:
            self.drop, self.dropped = now + (LEAD if self.in_play and not self.begins else LEAD_PERIOD if self.now.get("Game_PeriodNumber") else LEAD_FIRST), 0
        elif what in ENDS:                      # the period, or the match
            self.drop = self.dropped = 0
        elif what == BEGINS:                    # the match, or a period
            self.begins = True
        elif what == PUCK_DROPPED:
            self.drop, self.dropped, self.begins = 0, now, False
            for voice, v in list(self.voices.items()):
                if v.source.voice == voice and self.fades(v):
                    self.leave(voice, v, .08)       # the puck was quicker
        elif what == WHISTLE:
            unheard, self.drop, self.dropped = bool(self.dropped), 0, 0
            for voice, v in list(self.voices.items()):
                if v.source.voice == voice and v.event.base in BACKGROUND and (v.leaving or unheard and not v.paused):
                    self.rearm(voice, v)        # also one that the game began while the puck was in play, where nobody hears it

    def fades(self, v):
        return not (v.paused or v.behind or v.leaving) and v.event.base in (*ARENA, "my-goal", "player-goal", "broadcast")

    def leave(self, voice, v, long):
        """This song ends now, softer and softer. What lies ready in the game is sent once more like that, and then nothing."""
        ready = v.left(); data, rest = ready[:int(long * RATE) * FRAME], ready[int(long * RATE) * FRAME:]
        more = b"" if rest or v.wait else v.source.read(int(long * RATE) - len(data) // FRAME)
        v.sent += (len(data) + len(more)) // FRAME
        v.tail, v.have, v.since, v.owed, v.leaving, v.waited = b"", 0, time.monotonic(), 0, True, True       # waited: the silence after it is meant
        self.send(REPLACE, struct.pack("<I", voice) + louder(fall(data + more, long, long), v.event.gain))
        self.event(event="leave", voice=voice, seconds=round(long, 2))

    def rearm(self, voice, v):
        """The song that faded out is paused in the game by now: a new one for the next whistle."""
        v.leaving, v.paused, self.opening = False, True, False
        self.event(event="pause", voice=voice)
        self.reseat()
        if self.voices.get(voice) is v:
            self.ask(voice, v); v.source.next_track()
            if getattr(v.source, "live", False):
                v.source.set_busy(False)

    def before_drop(self, now):
        """Songs are over when the puck is dropped. True: this voice needs nothing else."""
        for voice, v in list(self.voices.items()):
            if v.source.voice != voice:
                continue
            if v.leaving:
                if self.dropped and now > self.dropped + SETTLE and v.event.base in BACKGROUND:
                    self.rearm(voice, v)
                elif not self.dropped and now > self.drop + 20:       # no puck after all
                    v.leaving = False; self.ask(voice, v)
            elif self.drop and self.fades(v) and now >= self.drop - max(.08, v.event.fade_out):
                self.leave(voice, v, max(.08, min(v.event.fade_out, self.drop - now)))

    def shape(self, v, data):
        """What the game gets of a song: its beginning, its end and its loudness as the line has them. Before it is counted (Voice.add)."""
        e = v.event
        if e.fade_in:
            data = rise(data, (v.sent - v.fresh) / RATE, e.fade_in)
        if e.fade_out and v.total and not e.go_on and not getattr(v.source, "live", False):
            data = fall(data, v.total * 256 / RATE - v.sent / RATE, e.fade_out)     # the game's own song ends here, and ours with it
        return data

    def on_end(self, voice, blocks, played, missing, ms):
        v = self.voices.pop(voice, None)
        self.songs_now.pop(voice, None)
        if voice in self.menu_songs:
            self.menu_songs.remove(voice)
            self.menu_end = time.monotonic()
        elif voice in self.arena_songs:
            self.arena_songs.remove(voice)
            self.arena_end = time.monotonic()
        if voice == self.dip[0] and time.monotonic() < self.dip[2]:        # the game has cut the horn
            self.dip = *self.dip[:2], time.monotonic()
            self.send_again()
        self.event(event="end", voice=voice, blocks=blocks, played=played, missing=missing, ms=ms, **(dict(waited=v.waited, needs=v.needs, db=v.db) if v else {}))
        if voice == self.shown:
            self.playing = None
        if v is None:
            return
        if missing and not v.waited:
            print(f"   {missing / RATE * 1000:.0f} ms of silence: the sound came too late")
        s = v.source
        owner = self.voices.get(s.voice)
        if owner and not self.others(s, s.voice):
            owner.patience = 0                  # the song before is gone: it no longer fills the wait for the new one
        if s.voice == voice:
            s.voice = None
            unheard, live, others = v.unheard(played), getattr(s, "live", False), self.others(s, voice)
            whole = v.total and blocks >= v.total
            if self.opening and v.event.base in OPENING and v.event.base not in GO_ON and not others and not whole:
                self.opening = False            # a whistle song that the game cuts: the puck is dropped
            opening, self.alone = live and self.opening and v.event.base in OPENING, time.monotonic()
            s.rest = not live and self.opening and isinstance(v.event, Opening)       # the intro is still to come
            over = self.match and not opening and not s.rest and (self.new_songs(s) if v.event.key in MENUS else v.event.base in GO_ON and not others)       # the next one wants a new song
            if (v.event.go_on and not over) or opening or (v.laid and len(unheard) == v.laid * FRAME):       # or a new song that was never heard
                s.give_back(unheard)
            elif v.paused and not v.laid:
                pass                            # the new song is already on its way
            elif live and not v.paused and (others or (v.total and blocks >= v.total)):     # the game goes on with another song: ours plays on
                s.give_back(unheard)
                s.flow = time.monotonic() + (FLOW if v.total and blocks >= v.total else .5)
            else:
                s.next_track()
            if getattr(s, "live", False):
                s.set_busy(False)
            for k, o in others:
                self.ask(k, o)
            if any(e.source is s for e in self.events.values()):
                self.prepare(s)
                self.send_rules()
            elif isinstance(s, Deck):
                s.close()
        self.send_popup()

    def receive(self, conn, size):
        out = b""
        while len(out) < size:
            part = conn.recv(size - len(out))
            if not part:
                raise ConnectionError
            out += part
        return out

    def talk(self, conn):
        conn.settimeout(5)
        hello = MAGIC + struct.pack("<I", PROTOCOL)
        if self.receive(conn, len(hello)) != hello:
            return False
        conn.sendall(hello)
        conn.settimeout(None)
        conn.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
        print("the game is connected", flush=True)
        with self.lock:
            self.conn, self.voices, self.last_rules, self.popup, self.popup_last, self.home, self.match, self.opening = conn, {}, None, None, None, None, False, False
            self.no_match_left(); self.no_facts()
            self.dip = 0, 0, 0
            self.drop, self.dropped, self.songs_now = 0, 0, {}
            self.send_table()
            self.build()
        while True:
            size, kind = struct.unpack("<IB", self.receive(conn, 5))
            if not 1 <= size <= 4096:
                raise ConnectionError
            values = struct.unpack(f"<{(size - 1) // 4}I", self.receive(conn, size - 1))
            with self.lock:
                if kind == START:
                    self.on_start(*values[:8])
                elif kind == NEED:
                    self.on_need(*values[:2])
                elif kind == END:
                    self.on_end(*values[:5])
                elif kind == FACTS and len(values) in (80, 88):        # 80: the code of 0.2.0, without the first name
                    self.on_facts(values)
                elif kind == MOMENTS:
                    self.on_moments(values)
                elif kind == HAPPENS:
                    self.on_event(*values)

    def reset(self):
        """The game is gone, and with it everything that was laid ready."""
        with self.lock:
            self.conn, self.playing, self.home = None, None, None
            events, self.events, self.openings, self.voices, self.by_song = self.events, {}, {}, {}, {}
            for e in events.values():
                if isinstance(e.source, Deck):
                    e.source.close()
            gone, self.player = self.player, None
        if gone:
            gone.close()

    def serve(self, once=False):
        server = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        if sys.platform != "win32":
            server.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        try:
            server.bind(("127.0.0.1", int(self.conf["port"])))
        except OSError:
            self.error = "The manager is already open"
            print(self.error)
            return
        server.listen(1)
        threading.Thread(target=self.watch, daemon=True).start()
        while True:
            self.scan()
            self.library.wait(10)
            self.build()
            for key, e in self.events.items():
                if key[-1] != "!":
                    print(f"{label(key)}: {e.conf['source']}, {self.count(key)} game songs" + (f", {len(e.source.tracks)} own" if isinstance(e.source, Deck) else ""))
            for key, text in self.problems.items():
                print(f"{label(key)}: {text}")
            if self.list_problem:
                print(self.list_problem)
            print("ready, waiting for the game", flush=True)
            conn, _ = server.accept()
            known = True
            try:
                known = self.talk(conn) is not False
            except (OSError, struct.error):
                print("the game is gone", flush=True)
            finally:
                self.reset()
                conn.close()
            if once and known:
                return


def main():
    a = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    a.add_argument("--config", default=os.path.join(config_folder(), "config.json"))
    a.add_argument("--version", action="version", version=VERSION)
    a.add_argument("--no-window", action="store_true"); a.add_argument("--log")
    a.add_argument("--game", metavar="FOLDER", help="make the song list from this copy of the game first")
    a.add_argument("--once", action="store_true", help="stop after the first game")
    a.add_argument("--start", metavar="COMMAND", default="", help="how the window starts the game, for a Faceoff of your own; {patch} is the patch file")
    a = a.parse_args()
    os.makedirs(os.path.dirname(os.path.abspath(a.config)), exist_ok=True)
    manager = Manager(a.config, open(a.log, "a", encoding="utf-8") if a.log else None)
    if a.game:
        manager.read_game(a.game)
    manager.faceoff.command = shlex.split(a.start)
    if a.no_window:
        try:
            manager.faceoff.check()
            if manager.faceoff.problem:
                print(manager.faceoff.problem)
            manager.serve(a.once)
        except KeyboardInterrupt:
            pass
        finally:
            manager.faceoff.close(); manager.reset()
        return 0
    import window
    return window.run(manager)


if __name__ == "__main__":
    if sys.stdout:                              # none when started without a console
        sys.stdout.reconfigure(line_buffering=True, errors="replace")
    sys.exit(main())
