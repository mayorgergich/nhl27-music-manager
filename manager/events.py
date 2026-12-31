"""When the game plays music. Every known game song belongs to one event; the place where the game keeps it tells which."""
import re

# id, group, label, folders below sound/music_fb or sound/sfx_fb (the first event that matches wins), songs differ per team
EVENTS = [
    ("menu", "Music: menus", "Menu songs", ["fe/nhl_mus_fe_soundtrack_licensed"], False),
    ("menu-theme", "Music: menus", "Menu theme", ["fe/nhl_mus_fe_theme", "archive"], False),
    ("bap-menu", "Music: menus", "Be a Pro menu", ["fe/"], False),
    ("goal-home", "Events", "Home goal", ["be/goalhome"], True),
    ("goal-horn", "Events", "Goal horn", ["arena/goalhorn"], False),
    ("goal-away", "Events", "Away goal", ["be/goalaway"], False),
    ("team-intro", "Music: arena", "Team intro", ["be/intro"], True),
    ("stoppage", "Music: arena", "Stoppage", ["be/offplaygeneric"], False),
    ("hype", "Music: arena", "Hype", ["be/hypemusic"], False),
    ("organ", "Events", "Organ", ["be/offplayorgan"], False),
    ("penalty-home", "Music: arena", "Home penalty", ["penaltyhome"], False),
    ("penalty-away", "Music: arena", "Away penalty", ["penaltyaway"], False),
    ("intermission", "Music: arena", "Intermission", ["be/intermission"], False),
    ("win", "Music: arena", "Win", ["be/gameendwin"], False),
    ("loss", "Music: arena", "Loss", ["be/gameendloss"], False),
    ("cup-win", "Events", "Cup win", ["be/cupwin", "broadcast/stanleycupengrave"], False),
    ("custom", "Music: arena", "Creation Zone songs", ["be/cz"], False),
    ("bap-scenes", "Music: scenes", "Be a Pro scenes", ["bap_nis", "be/bap"], False),
    ("highlights", "Music: scenes", "TV highlights", ["broadcast/highlights"], False),      # comes together with other songs, also with the intermission
    ("broadcast", "Music: scenes", "Broadcast", ["broadcast"], False),
    ("anthem", "Events", "Anthem", ["anthems"], False),
    ("festival", "Music: scenes", "Festival", ["festivalmusic"], False),
    ("x-factor", "Events", "X-Factor", ["be/xfactor"], False),
    ("hut", "Events", "HUT moments", ["be/hut"], False),
]
MENUS = ("menu", "menu-theme", "bap-menu")
GO_ON = (*MENUS, "highlights", "broadcast", "team-intro")      # here a song goes on where it is, everywhere else a new one starts
GROUPS = ["Music: menus", "Music: arena", "Music: scenes", "Events"]
TRIGGERS = [e[0] for e in EVENTS if e[1] == "Events"]          # a moment: an audio file, heard once, and never the music player
ALONE = ("goal-horn", "bap-scenes", "highlights", "broadcast", "anthem", "cup-win", "x-factor", "hut")      # no other song fits here: switched off = silence
ARENA = [e[0] for e in EVENTS if e[0] not in (*MENUS, "bap-scenes", "highlights", "broadcast", "anthem", "festival", "x-factor", "hut")]    # these can differ from team to team
LABELS = {e[0]: e[2] for e in EVENTS}
SAME = {"winnepeg": "winnipeg", "pheonix": "phoenix"}       # the game spells them in two ways
TEAMS = {"la": "Los Angeles", "lasvegas": "Vegas", "newjersey": "New Jersey", "newyorkislanders": "NY Islanders", "newyorkrangers": "NY Rangers",
         "sanjose": "San Jose", "stlouis": "St. Louis", "tampabay": "Tampa Bay"}


def team_name(team):
    return TEAMS.get(team, team.capitalize())


def label(key):
    """'goal-home:vancouver' -> 'Home goal: Vancouver'"""
    event, _, team = key.partition(":")
    return LABELS.get(event, event) + (": " + team_name(team) if team else "")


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
