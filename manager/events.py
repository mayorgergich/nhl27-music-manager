"""When the game plays music. Every known game song belongs to one event; the place where the game keeps it tells which."""
import re

# id, group, label, folders below sound/music_fb or sound/sfx_fb (the first event that matches wins), songs differ per team
EVENTS = [
    ("menu", "Before the game", "Menu songs", ["fe/nhl_mus_fe_soundtrack_licensed"], False),
    ("menu-theme", "Before the game", "Menu theme", ["fe/nhl_mus_fe_theme", "archive"], False),
    ("bap-menu", "Before the game", "Be a Pro menu", ["fe/"], False),
    ("goal-home", "Goals", "Goal song", ["be/goalhome"], True),
    ("my-goal", "Goals", "My pro's goal", [], False),          # no songs of its own: in place of the goal song when the player's own man scored
    ("player-goal", "Goals", "Player's goal", [], False),    # "player-goal:First Last": the same for a goal of this player, in every arena
    ("goal-horn", "Goals", "Goal horn", ["arena/goalhorn"], False),
    ("goal-away", "Goals", "Goal against", ["be/goalaway"], False),
    ("team-intro", "Before the game", "Team intro", ["be/intro"], True),
    ("stoppage", "During play", "Whistles", ["be/offplaygeneric"], False),
    ("hype", "During play", "Big moments", ["be/hypemusic"], False),
    ("organ", "During play", "Organ", ["be/offplayorgan"], False),
    ("penalty-home", "During play", "Home penalty", ["penaltyhome"], False),
    ("penalty-away", "During play", "Away penalty", ["penaltyaway"], False),
    ("intermission", "After", "Intermission", ["be/intermission"], False),
    ("win", "After", "Win", ["be/gameendwin"], False),
    ("loss", "After", "Loss", ["be/gameendloss"], False),
    ("cup-win", "After", "Cup win", ["be/cupwin", "broadcast/stanleycupengrave"], False),
    ("custom", "More", "Creation Zone songs", ["be/cz"], False),
    ("bap-scenes", "More", "Be a Pro scenes", ["bap_nis", "be/bap"], False),
    ("highlights", "More", "TV highlights", ["broadcast/highlights"], False),      # comes together with other songs, also with the intermission
    ("broadcast", "More", "Broadcast", ["broadcast"], False),
    ("anthem", "Before the game", "Anthem", ["anthems"], False),
    ("festival", "More", "Festival", ["festivalmusic"], False),
    ("x-factor", "During play", "X-Factor", ["be/xfactor"], False),
    ("hut", "More", "HUT moments", ["be/hut"], False),
]
MENUS = ("menu", "menu-theme", "bap-menu")
GO_ON = (*MENUS, "highlights", "broadcast", "team-intro")      # here a song goes on where it is, everywhere else a new one starts
# A moment within a line: the same songs of the game, but only while this is so (Manager.now_is). In this order: the first one that is set plays.
PLAY = ("stoppage", "hype")
MOMENTS = [
    ("shootout", "Shootout", PLAY, "Between the shots, and before a penalty shot"),
    ("overtime", "Overtime", PLAY, "Whistles in overtime"),
    ("fight", "After a fight", PLAY, "Until the puck is dropped again"),
    ("empty-net", "Goalie pulled", PLAY, "While one of the two nets is empty"),
    ("last-minutes", "Last two minutes", PLAY, "Whistles in the last two minutes of the third period"),
    ("power-play", "Home power play", PLAY, "Whistles while the home team has more players on the ice"),
    ("penalty-kill", "Home penalty kill", PLAY, "Whistles while the home team has fewer players on the ice"),
    ("goal-overtime", "Overtime winner", ("goal-home",), "The home team's goal in overtime"),
    ("goal-tying", "Tying goal", ("goal-home",), "The home team's goal that ties the game"),
    ("goal-lead", "Go-ahead goal", ("goal-home",), "The home team's goal that puts it in front, also the first of the game"),
    ("goal-power-play", "Power-play goal", ("goal-home",), "The home team's goal with more players on the ice"),
    ("goal-short-handed", "Short-handed goal", ("goal-home",), "The home team's goal with fewer players on the ice"),
    ("goal-away-overtime", "Lost in overtime", ("goal-away",), "The visitors' goal in overtime"),
    ("goal-away-tying", "They tie it", ("goal-away",), "The visitors' goal that ties the game"),
    ("goal-away-lead", "They take the lead", ("goal-away",), "The visitors' goal that puts them in front, also the first of the game"),
    ("goal-away-power-play", "Their power-play goal", ("goal-away",), "The visitors' goal with more players on the ice"),
]
LINE_OF = {m[0]: m[2] for m in MOMENTS}         # moment -> the lines it is a part of
# How the window shows them: without the finer moments: those can be set in NHL 27 Manager
GROUPS = {"Before the game": ["menu", "menu-theme", "bap-menu", "team-intro", "anthem"],
          "During play": ["stoppage", "hype", "penalty-home", "penalty-away", "organ", "x-factor"],
          "Goals": ["goal-horn", "goal-home", "my-goal", "goal-away"],
          "After": ["intermission", "win", "loss", "cup-win"],
          "More": ["highlights", "broadcast", "bap-scenes", "custom", "festival", "hut"]}
HINTS = {"stoppage": "Between whistles, while the puck is not in play", "intermission": "Many intermissions use the songs of Whistles", "team-intro": "From the opening tune until the puck is dropped", "broadcast": "TV music. The opening tune has the song of Team intro, unless this line is set", **{m[0]: m[3] for m in MOMENTS},
         "goal-home": "Right after the horn, when the home team scores", "goal-away": "When the visitors score", "goal-horn": "When the home team scores", "my-goal": "Be a Pro: when your own player scores", "menu-theme": "The game's theme, in some menus"}
TRIGGERS = ["goal-home", "my-goal", "player-goal", "goal-horn", "goal-away", "organ", "cup-win", "anthem", "x-factor", "hut", *(m[0] for m in MOMENTS if m[0].startswith("goal-"))]          # a moment: an audio file, heard once, and never the music player
ALONE = ("goal-horn", "my-goal", "player-goal", "bap-scenes", "highlights", "broadcast", "anthem", "cup-win", "x-factor", "hut")      # no other song fits here: switched off = silence
ARENA = [e[0] for e in EVENTS if e[0] not in (*MENUS, "my-goal", "player-goal", "bap-scenes", "highlights", "broadcast", "anthem", "festival", "x-factor", "hut")] + list(LINE_OF)    # these can differ from team to team
LABELS = {e[0]: e[2] for e in EVENTS} | {m[0]: m[1] for m in MOMENTS}
SAME = {"winnepeg": "winnipeg", "pheonix": "phoenix"}       # the game spells them in two ways
TEAMS = {"la": "Los Angeles", "lasvegas": "Vegas", "newjersey": "New Jersey", "newyorkislanders": "NY Islanders", "newyorkrangers": "NY Rangers",
         "sanjose": "San Jose", "stlouis": "St. Louis", "tampabay": "Tampa Bay"}


NAMES = {}                      # number of a team -> name, for those without songs of their own. From the player's copy of the game


def team_name(team):
    return TEAMS.get(team) or NAMES.get(team) or ("Team " + team if team.isdigit() else team.capitalize())


def label(key):
    """'goal-home:vancouver' -> 'Goal song: Vancouver'"""
    event, _, team = key.partition(":")
    return LABELS.get(event, event) + (": " + (team if event == "player-goal" else team_name(team)) if team else "")


def keys_of(places):
    """The event of a song from its places in the game: ['goal-home:vancouver', ..., 'goal-home']. Several teams can share one song.
    A song that is used for a goal and also in the menu counts as the goal song."""
    names = [re.split("(?:music|sfx)_fb/", p)[1].split("#")[0] for p in places]
    for event, _, _, folders, by_team in sorted(EVENTS, key=lambda e: not e[0].startswith("goal")):
        hits = [n for n in names if any(n.startswith(f) for f in folders)]
        if hits:
            teams = [SAME.get(m.group(1), m.group(1)) for n in hits if by_team and (m := re.search(r"_(?:goalhome|intro)_([a-z]+)_(?:licensed_)?wave", n))]
            return [f"{event}:{t}" for t in dict.fromkeys(teams) if t != "generic"] + [event]
    return []
