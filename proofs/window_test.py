#!/usr/bin/env python3
"""The window together with the manager and real song blocks, drawn invisibly: changes in the window must reach a running game.
usage: python3 window_test.py --program music_swap_tests --songs songs.json --menu MENU.blk --goal GOAL.blk --work EMPTY_FOLDER [--picture-only]"""
import argparse, json, os, shutil, subprocess, sys, threading, time
os.environ["QT_QPA_PLATFORM"] = "offscreen"
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "manager"))
p = argparse.ArgumentParser()
for n in ("program", "songs", "menu", "goal", "work"):
    p.add_argument("--" + n, required=True)
p.add_argument("--picture-only", action="store_true")
a = p.parse_args()
for n in ("program", "songs", "menu", "goal", "work"):
    setattr(a, n, os.path.abspath(getattr(a, n)))
os.makedirs(a.work, exist_ok=True); os.chdir(a.work)
shutil.copy(a.songs, "songs.json"); shutil.copy(a.menu, "menu.blk"); shutil.copy(a.goal, "goal.blk"); os.makedirs("arena", exist_ok=True)
for name, f in (("horn.mp3", 880), ("menu song.flac", 440), ("arena/one.ogg", 660), ("arena/two.ogg", 1100)):
    subprocess.run(["ffmpeg", "-nostdin", "-v", "error", "-y", "-f", "lavfi", "-i", f"sine=frequency={f}:sample_rate=48000:duration=20", "-ac", "2", name], check=True)
import browser, music_manager, player, window
from events import ARENA

shown = [dict(id="cider", name="Cider", title="Some Artist - Some Song", status="Playing"), dict(id="spotify", name="Spotify", title="", status="Paused")]
events = {} if not a.picture_only else {"menu": {"source": "player"}, "menu-theme": {"source": "player"}, "stoppage": {"source": "list", "path": f"{a.work}/arena", "shuffle": True, "share": 0.5},
    "goal-home": {"source": "song", "path": f"{a.work}/horn.mp3", "start": 12.5, "volume": 1.4}, "goal-home:vancouver": {"source": "song", "path": f"{a.work}/a very long file name that does not fit into the button at all.mp3"}, "organ": {"source": "silent"}, "goal-horn:vancouver": {"source": "song", "path": f"{a.work}/horn.mp3"}, "win:vancouver": {"source": "game"}, "stoppage:boston": {"source": "player"}}
json.dump(dict(port=27162, songs="songs.json", events=events, volumes=2), open("config.json", "w"))
player.backend().players = lambda: shown            # never look at the real players
player.backend().find = lambda choice: None
app = window.make_app(); m = music_manager.Manager("config.json"); w = window.Window(m); w.show()


def spin(sec):
    end = time.time() + sec
    while time.time() < end:
        app.processEvents(); time.sleep(.01)


def until(there, sec=4):
    end = time.time() + sec                 # on a busy computer the game's songs begin later
    while not there() and time.time() < end:
        spin(.1)


failed = 0
def ok(good, text):
    global failed
    failed += not good; print("ok    " if good else "FAILED", text)


if a.picture_only:
    m.scan(); m.build(); m.playing = ("menu", "Some Artist - Some Song", True); m.conn = None
    spin(1.2); w.grab().save("window.png"); w.resize(1240, 1400); spin(.3); w.grab().save("window-all.png")
    m.home = "tampabay"; w.show_team("vancouver"); spin(.8); w.resize(1150, 760); spin(.3); w.grab().save("window-team.png")
    w.show_team(""); spin(.3); names = [s["places"][0] for s in m.in_game("stoppage")]; w.off |= {names[2], names[5], names[6]}; w.browse(w.rows["menu"]); spin(.3); w.browser.grab().save("songs-menu.png")
    w.rows["stoppage"].source.setCurrentIndex(0); w.browse(w.rows["stoppage"]); spin(.3); w.browser.mark(w.browser.items()[3]); w.browser.grab().save("songs-stoppage.png"); w.resize(1150, 820); spin(.2); w.grab().save("window-off.png"); os._exit(0)
import numpy as np
threading.Thread(target=m.serve, daemon=True).start(); spin(1)
game = subprocess.Popen([a.program, "replay", "menu.blk@900,menu.blk@900,goal.blk@900,menu.blk@600", "pcm", "27162", "1"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
spin(3); ok(m.playing == ("menu", m.names[789], False) and w.now.text() == "Game music", f"first song is the game's: {w.now.text()} / {w.what.text()}")
w.rows["menu"].drop(f"{a.work}/menu song.flac"); ok("goal-home:vancouver" not in w.rows and len(w.teams) == len(m.teams) > 300 and w.leagues[0][0] == "NHL" and len(w.leagues[0][1]) == 32, f"{len(w.teams)} teams in {len(w.leagues)} leagues to choose from"); w.show_team("vancouver"); spin(1.2)
ok(set(w.rows) == {f"{e}:vancouver" for e in ARENA}, f"one team: {len(w.rows)} events"); r = w.rows["goal-home:vancouver"]; hidden = r.volume.isHidden(); r.drop(f"{a.work}/arena"); ok(hidden and not r.volume.isHidden(), "a volume only where something of your own plays"); r.volume.slider.setValue(10); w.grab().save("team.png")
w.show_team(""); spin(.1); ok(w.rows["goal-home"].more.text() == "1 team" and w.items["vancouver"].text(1) == "1 own", "all teams: shows which one has its own"); w.rows["menu"].start.setText("0:05"); w.rows["menu"].changed(); spin(3.5); until(lambda: w.now.text() == "menu song")
ok(w.now.text() == "menu song" and w.what.text() == "Menu songs", f"after a change in the window: {w.now.text()} / {w.what.text()}"); w.grab().save("running.png")
spin(4); until(lambda: w.what.text() == "Goal song"); ok(w.what.text() == "Goal song" and w.arena.text() == "Arena: Vancouver" and w.now.text() in ("one", "two"), f"{w.now.text()} / {w.what.text()}")
w.rows["menu"].source.setCurrentIndex(0)
while game.poll() is None:
    spin(.1)
spin(.5)
load = lambda s: np.fromfile(f"pcm.{s}.0.f32", "<f4").reshape(-1, 2)[512:]
f = [round(np.argmax(np.abs(np.fft.rfft(load(s)[:, 0]))) * 48000 / len(load(s))) for s in (1, 2)]
ok(f == [440, 660], f"heard in the game: {f} Hz"); v = [20 * np.log10(np.sqrt(np.mean(load(s)[24000:96000] ** 2))) for s in (1, 2)]; ok(abs(v[0] - v[1] - 1.7) < .7, f"the goal song at 50 % of the arena's loudness, against a menu song: {v[1] - v[0]:.1f} dB"); ok(np.array_equal(load(3), load(0)[:len(load(3))]), "set back to game music: the game's song again")
c = json.load(open("config.json"))["events"]; ok(set(c) == {"goal-home:vancouver"} and c["goal-home:vancouver"]["source"] == "list" and c["goal-home:vancouver"]["volume"] == .5, f"saved {c}")
old = dict(songs="songs.json", events={"stoppage": {"source": "player", "volume": 1.65}, "hype": {"source": "player", "volume": 1.8}, "menu": {"source": "player", "volume": .5}, "intermission": {"source": "player"}, "goal-horn": {"source": "player"}, "goal-home:boston": {"source": "player"}, "penalty-home:boston": {"source": "player"}, "win": {"source": "player"}})
json.dump(old, open("old.json", "w")); m = music_manager.Manager("old.json"); new = {k: c.get("volume", 1) for k, c in m.conf["events"].items()}; m.save(); again = music_manager.Manager("old.json").conf["events"]
ok(new == {"stoppage": 1, "hype": 1.1, "menu": .5, "intermission": 1, "penalty-home:boston": 1, "win": 1} and again == m.conf["events"], f"volumes from before the arena's 100 % became louder: {new}, only once; the player is for music, not for a goal or a horn")
r = window.Row(w, "goal-horn"); kinds = [r.source.itemData(i) for i in range(r.source.count())]; ok("player" not in kinds and "song" in kinds and "player" in [w.rows["stoppage"].source.itemData(i) for i in range(5)], f"a goal horn can be {kinds}")
music = [k for k, r in w.rows.items() if r.source.findData("player") >= 0]; ok({"penalty-home", "penalty-away", "win", "loss"} <= set(music) and not {"goal-home", "goal-away", "goal-horn", "organ", "cup-win", "anthem", "x-factor", "hut"} & set(music), f"music player offered on {len(music)} lines, penalties, win and loss among them")

# the songs of a line
m = w.manager
class Speakers:                                 # nothing can be heard in the test
    heard = 0
    def start(self): return self
    def write(self, data): Speakers.heard += len(data)
    def bytesFree(self): return 96000
    def bufferSize(self): return 96000
    def stop(self): pass


w.rows["menu"].source.setCurrentIndex(0); w.browse(w.rows["menu"]); b = w.browser; b.listen.device = w.listen.device = Speakers; n = len(b.items()); ok(n == m.count("menu") and b.count.text() == f"{n} of {n} on" and w.rows["menu"].songs.text() == f"{n} game songs", f"menu songs: {b.count.text()}")
b.items()[1].setCheckState(1, window.Qt.Unchecked); spin(1); first = b.items()[1].data(0, browser.PLACE)
ok(json.load(open("config.json"))["off"] == [first] and w.rows["menu"].songs.text() == f"{n - 1} of {n} game songs" and "menu!" in m.events, f"one switched off: {w.rows['menu'].songs.text()}, saved and at work")
word = b.items()[1].text(1).split()[0]; b.search.setText(word.upper()); seen = [i for i in b.items() if not i.isHidden()]; b.switch(True); b.search.setText(""); spin(1)
ok(0 < len(seen) < n and b.count.text() == f"{n} of {n} on" and json.load(open("config.json"))["off"] == [], f"search for {word}: {len(seen)} shown, switched on again")
if m.root:
    b.hear(b.items()[1]); spin(1); playing = b.items()[1].text(0); b.hear(b.items()[1]); ok(Speakers.heard > 96000 and playing == "■" and b.items()[1].text(0) == "▶" and b.listen.process is None, "listen to a song of the game, and stop")
r = w.rows["stoppage"]; r.drop(f"{a.work}/arena"); spin(1.5); w.browse(r); b = w.browser; b.listen.device = Speakers; files = [(i.text(1), i.text(3)) for i in b.items()]; ok(files == [("one", "0:20"), ("two", "0:20")] and r.songs.text() == "2 songs", f"a folder: its own tracks {files}")
Speakers.heard = 0; b.hear(b.items()[0]); spin(.7); ok(Speakers.heard > 96000, "listen to a track of the folder"); b.items()[0].setCheckState(1, window.Qt.Unchecked); spin(1); ok(m.events["stoppage"].source.tracks == [f"{a.work}/arena/two.ogg"] and r.songs.text() == "1 of 2 songs", f"a track switched off: {r.songs.text()}")
b.game.click(); ok(len(b.items()) == m.count("stoppage"), f"the game's own songs of the same line: {b.count.text()}"); b.close(); ok(b.listen.process is None, "closed: silent")
r.hear.click(); spin(.5); on = r.hear.text(), w.listen.process is not None; r.hear.click(); ok(on == ("Stop", True) and r.hear.text() == "Listen" and w.listen.process is None, "listen to your own file in the line, and stop")

# the big buttons, the team list, a playlist with holes
w.off.clear(); before = dict(w.events); w.everywhere.click(); mine = {k for k, r in w.rows.items() if r.source.currentData() == "player"}
ok(mine == set(music) and w.events["goal-home:vancouver"] == before["goal-home:vancouver"] and not w.undo.isHidden(), f"my player everywhere: {len(mine)} music lines, goals and teams as before")
w.undo.click(); ok(w.events == before and w.undo.isHidden(), "undo: as before"); w.back.click(); ok({k for k in w.events} == {"goal-home:vancouver"}, "game music: every line back, teams keep theirs"); w.undo.click()
w.search.setText("tampa"); ok([t for t in w.teams if not w.items[t].isHidden()][0] == "tampabay" and sum(not w.items[t].isHidden() for t in w.teams) < 4, "find a team"); w.first_found(); spin(.2); ok(w.head.text() == "Tampa Bay" and len(w.rows) == len(ARENA), "enter shows it"); w.search.setText(""); ok(not any(w.items[t].isHidden() for t in w.teams), "all teams again")
visible = lambda: [t for t in w.teams if not w.items[t].isHidden() and w.items[t].parent().isExpanded()]
league = {w.list.topLevelItem(n).text(0): w.list.topLevelItem(n) for n in range(1, w.list.topLevelItemCount())}
ok(visible() == w.leagues[0][1], "only the NHL is open"); w.fold(league["SHL"]); n = len(visible()); w.fold(league["SHL"]); ok(n == 32 + league["SHL"].childCount() and len(visible()) == 32, "a click opens a league, another one closes it")
w.search.setText("malmo"); ok([w.items[t].text(0) for t in visible()] == ["Malmö Redhawks"], "found without the dots, in a league that is closed"); w.first_found(); spin(.2); ok(w.head.text() == "Malmö Redhawks" and w.place.text().startswith("SHL") and len(w.rows) == len(ARENA), "a team of another league has the same lines"); w.search.setText(""); ok(w.team in visible(), "its league stays open")
keep = m.teams; m.teams = []; w.load(); ok(len(w.teams) == 32 and w.team in ("", "tampabay"), "a song list without teams: the 32 clubs"); m.teams = keep; w.load(); w.show_team("tampabay"); spin(.2)
w.show_team("chicago"); spin(.2); r = w.rows
def line(moment): return next((x.source.currentText(), x.what.text(), x.info.text()) for k, x in r.items() if k.partition(":")[0] == moment)
w.grab().save("chicago.png"); ok(line("goal-horn")[:2] == ("Default", "The arena's own horn") and "524" not in "".join(line("goal-horn")), f"a team has one horn, not all of them: {line('goal-horn')}")
ok(line("stoppage")[2] in ("Shared by all teams", "Set under All teams") and line("win") == ("Default", "24 game songs", "Shared by all teams") and line("loss")[2] == "Shared by all teams", f"songs that are not the team's own say so: {line('win')}")
ok(m.shared("win:chicago") and not m.shared("goal-home:chicago") and m.in_game("goal-home:chicago") != m.in_game("goal-home"), "its goal song is its own")
w.show_team(""); spin(.2); r = w.rows; ok(line("win")[2] == "" and (line("goal-horn")[0] != "Game sound" or line("goal-horn")[1] == "Each arena's own horn"), f"under All teams: {line('goal-horn')}"); w.grab().save("all.png")
w.show_team("vancouver"); spin(.2); w.back.click(); ok(not any(":vancouver" in k for k in w.events) and w.items["vancouver"].text(1) == "", "a team as all teams"); w.undo.click(); w.show_team(""); spin(.2)
open("holes.m3u", "w").write("arena/one.ogg\nnot there.mp3\nhttp://example.org/radio\n"); r = w.rows["win"]; r.drop(f"{a.work}/holes.m3u"); spin(1.5); w.refresh(); ok(r.warn.text() == "!" and r.warn.toolTip() == "2 songs of the playlist not found", f"a playlist with holes: {r.warn.toolTip()}")
r.open.click(); one = not r.below.isHidden() and r.shuffle.isVisible(); w.rows["stoppage"].open.click(); ok(one and r.below.isHidden() and not w.rows["stoppage"].below.isHidden(), "more settings: one line open at a time")
from PySide6.QtCore import QMimeData, QPointF, QUrl
from PySide6.QtGui import QDropEvent
spin(.1); w.area.verticalScrollBar().setValue(0); spin(.1); r = w.rows["menu"]; data = QMimeData(); data.setUrls([QUrl.fromLocalFile(f"{a.work}/horn.mp3")]); at = r.mapTo(w, r.rect().center())
w.dropEvent(QDropEvent(QPointF(at), window.Qt.CopyAction, data, window.Qt.LeftButton, window.Qt.NoModifier)); ok(w.events["menu"] == {"source": "song", "path": f"{a.work}/horn.mp3"}, "a file dropped on a line")
print(failed, "failed"); sys.stdout.flush(); os._exit(failed > 0)
