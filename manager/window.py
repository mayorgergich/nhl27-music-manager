"""The window of the Music Manager: the teams on the left, and one line per moment of the game with what plays there."""
import os, random, signal, sys, threading
from PySide6.QtCore import Qt, QTimer, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QIcon, QPainter, QPalette, QPixmap, QRegularExpressionValidator, QStandardItem, QStandardItemModel
from PySide6.QtWidgets import (QApplication, QComboBox, QCompleter, QFileDialog, QFrame, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QMenu, QPushButton, QScrollArea, QSizePolicy, QSlider,
                               QToolButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout, QWidget)
import browser, faceoff, ffmpeg, player, updates
from game_songs import UPDATED, plain
from events import ARENA, GO_ON, GROUPS, HINTS, LABELS, TRIGGERS, label, team_name
from sources import AUDIO, Deck, find_tracks

SOURCES = [("game", "Game music"), ("player", "Music player"), ("song", "File"), ("list", "Folder"), ("silent", "Silence")]
if faceoff.WINDOWS:
    SOURCES[1] = ("player", "Player (experimental)")
FILES = [("game", "Game sound"), ("song", "File"), ("list", "Folder"), ("silent", "Silence")]        # for events
SHARES = [(1.0, "Always"), (0.5, "Every 2nd"), (0.34, "Every 3rd"), (0.25, "Every 4th"), (0.1, "Every 10th")]
OWN = ("player", "song", "list")                               # sources with settings of their own
TEAM = Qt.UserRole
LISTS = {".m3u", ".m3u8", ".pls"}
PLAYERS = "@players"            # in place of a team: the page with the goal songs of single players
STYLE = """
* { font-size: 14px; } QWidget { background: #111922; color: #eef4fa; } QLabel { background: transparent; }
QFrame#side { background: #0b1118; } QLabel#app { font-size: 18px; font-weight: 700; padding: 0 0 4px 6px; }
QFrame#bar { background: #1b2633; border-radius: 8px; } QFrame#bar * { background: transparent; } QFrame#bar QPushButton { background: #26364a; }
QLabel#title { font-size: 17px; font-weight: 600; } QLabel#team { font-size: 26px; font-weight: 700; } QLabel#group { color: #7cc4ff; font-size: 14px; font-weight: 600; padding: 14px 0 4px 0; }
QLabel#name { font-weight: 600; } QLabel#dim { color: #a9bacb; } QLabel#small { color: #a9bacb; font-size: 12px; } QLabel#warn { color: #ffb454; font-weight: 700; }
QComboBox, QLineEdit, QPushButton, QToolButton { background: #1b2633; border: 1px solid #3a4a5e; border-radius: 7px; padding: 6px 11px; min-height: 20px; }
QComboBox:hover, QPushButton:hover, QToolButton:hover, QLineEdit:hover { border-color: #6b8098; }
QComboBox:focus, QPushButton:focus, QToolButton:focus, QLineEdit:focus { border-color: #7cc4ff; }
QComboBox[own="true"] { border-color: #2f8be0; background: #17324c; } QToolButton:checked, QPushButton:checked { background: #1f4f7d; border-color: #2f8be0; }
QComboBox::drop-down { border: none; width: 24px; } QComboBox::down-arrow { image: url("ARROW"); width: 12px; height: 12px; } QComboBox QAbstractItemView { background: #1b2633; selection-background-color: #1f4f7d; }
QSlider { background: transparent; } QSlider::groove:horizontal { height: 4px; background: #3a4a5e; border-radius: 2px; } QSlider::sub-page:horizontal { background: #2f8be0; border-radius: 2px; }
QSlider::handle:horizontal { width: 14px; height: 14px; margin: -5px 0; border-radius: 7px; background: #eef4fa; } QSlider::handle:horizontal:hover { background: #7cc4ff; }
QFrame#row { border: none; border-top: 1px solid #243140; } QFrame#row[drop="true"] { background: #17324c; } QFrame#row QWidget#plain { background: transparent; }
QPushButton#what { background: transparent; border-color: transparent; text-align: left; padding: 0; min-height: 42px; max-height: 42px; } QPushButton#what:hover { background: #1b2633; border-color: #3a4a5e; }
QPushButton#what:checked { background: #1b2633; border-color: #2f8be0; } QPushButton#what:focus { border-color: #7cc4ff; }
QPushButton#link { background: transparent; border-color: transparent; color: #7cc4ff; padding: 6px 8px; } QPushButton#link:hover, QPushButton#link:focus { border-color: #7cc4ff; }
QTreeWidget { background: #0b1118; border: none; outline: none; } QTreeWidget::item { padding: 6px 4px; } QTreeWidget::item:selected { background: #1f4f7d; color: #ffffff; } QTreeWidget::item:hover:!selected { background: #1b2633; }
QDialog QTreeWidget { background: #0b1118; border: 1px solid #3a4a5e; border-radius: 6px; }
QTreeWidget::indicator { width: 16px; height: 16px; border-radius: 4px; border: 1px solid #6b8098; background: #111922; } QTreeWidget::indicator:checked { background: #2f8be0; border-color: #2f8be0; image: url("CHECK"); }
QScrollArea { border: none; } QPushButton:disabled { color: #6b8098; } QPushButton#play { background: #2f8be0; border-color: #2f8be0; color: #06121e; font-weight: 700; } QPushButton#play:hover { background: #57a6ef; } QPushButton#play:disabled { background: #1b2633; border-color: #3a4a5e; color: #6b8098; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 0; } QScrollBar::handle:vertical { background: #3a4a5e; border-radius: 5px; min-height: 40px; }
QScrollBar::handle:vertical:hover { background: #6b8098; } QScrollBar::add-line, QScrollBar::sub-line { height: 0; } QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QToolTip { background: #1b2633; color: #eef4fa; border: 1px solid #6b8098; padding: 4px; } QMenu { background: #1b2633; border: 1px solid #3a4a5e; } QMenu::item { padding: 6px 18px; } QMenu::item:selected { background: #1f4f7d; }
"""


def seconds(text):
    """'1:05.5' -> 65.5"""
    try:
        out = 0.0
        for part in text.replace(",", ".").split(":"):
            out = out * 60 + float(part or 0)
        return max(0.0, out)
    except ValueError:
        return 0.0


def clock(s):
    return f"{int(s // 60)}:{s % 60:04.1f}".removesuffix(".0") if s else ""


class Box(QComboBox):
    def wheelEvent(self, e):                    # the wheel moves the list of events, never a setting
        e.ignore()


class Volume(QWidget):
    """Percent of the usual loudness. A double click goes back to 100."""

    def __init__(self, percent, changed):
        super().__init__()
        self.slider, self.text = QSlider(Qt.Horizontal), QLabel()
        self.slider.setRange(2, 30); self.slider.setPageStep(2); self.slider.setFixedWidth(100); self.text.setFixedWidth(46); self.text.setObjectName("dim"); self.setToolTip("Volume, double click for 100 %")
        self.slider.wheelEvent = lambda e: e.ignore()
        self.slider.mouseDoubleClickEvent = lambda e: self.slider.setValue(20)
        self.slider.setValue(round(percent / 5)); self.show_text()
        self.slider.valueChanged.connect(lambda: (self.show_text(), changed()))
        box = QHBoxLayout(self); box.setContentsMargins(6, 0, 0, 0); box.setSpacing(8); box.addWidget(self.slider); box.addWidget(self.text)

    def percent(self):
        return self.slider.value() * 5

    def show_text(self):
        self.text.setText(f"{self.percent()} %")


class Short(QLabel):
    """A line of text that ends with ... when there is no room."""

    def __init__(self, name="", mode=Qt.ElideRight):
        super().__init__()
        self.full, self.mode = "", mode; self.setObjectName(name); self.setMinimumWidth(20); self.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        self.setTextFormat(Qt.PlainText)

    def setText(self, text):
        self.full = text; self.cut()

    def cut(self):
        super().setText(self.fontMetrics().elidedText(self.full, self.mode, max(20, self.width())))

    def text(self):
        return self.full

    def resizeEvent(self, e):
        super().resizeEvent(e); self.cut()


class Names(QCompleter):
    """The players that fit what was typed, also without accents and dots."""

    def __init__(self, men, parent):
        model = QStandardItemModel(len(men), 1)
        for n, (name, team) in enumerate(men):
            i = QStandardItem(f"{name}  ·  {team}" if team else name); i.setData(name, Qt.UserRole); i.setData(plain(name), Qt.UserRole + 1); model.setItem(n, i)
        super().__init__(model, parent); model.setParent(self)
        self.setCompletionRole(Qt.UserRole + 1); self.setFilterMode(Qt.MatchContains); self.setMaxVisibleItems(12)

    def splitPath(self, text):
        return [plain(text)]

    def pathFromIndex(self, index):
        return index.data(Qt.UserRole)


class Row(QFrame):
    """One moment of the game: what plays there. A click on the text opens the rest of its settings below."""

    def __init__(self, win, key):
        super().__init__()
        self.setObjectName("row"); self.win, self.key, conf = win, key, win.events.get(key, {})
        self.moment, _, self.team = key.partition(":")
        self.man = self.moment == "player-goal"; self.name = Short(mode=Qt.ElideRight); self.name.setText(self.team if self.man else LABELS[self.moment]); self.name.setObjectName("name"); self.name.setSizePolicy(QSizePolicy.Fixed, QSizePolicy.Preferred); self.name.setFixedWidth(190 if self.man else 150); self.name.setToolTip(" · ".join(x for x in (self.team, win.men.get(self.team)) if x) if self.man else HINTS.get(self.moment, ""))
        self.source = Box(); self.source.setFixedWidth(170); self.source.setToolTip(("Default: as set under All teams\n" if self.team and not self.man else "") + "Files and folders can also be dropped here")
        for value, text in ([("same", "Default")] if self.team and not self.man else []) + (FILES if self.moment in TRIGGERS else SOURCES):
            self.source.addItem(text, value)
            if value == "player":
                self.source.setItemData(self.source.count() - 1, "Not yet tried on a real Windows PC" if faceoff.WINDOWS else "What your music player or browser plays", Qt.ToolTipRole)
        self.what, self.info = Short(mode=Qt.ElideMiddle), Short("small")
        self.open = QPushButton(); self.open.setObjectName("what"); self.open.setCheckable(True); self.open.setFixedHeight(44)
        box = QVBoxLayout(self.open); box.setContentsMargins(9, 2, 9, 2); box.setSpacing(0); box.addWidget(self.what); box.addWidget(self.info)
        for w in (self.what, self.info):
            w.setAttribute(Qt.WA_TransparentForMouseEvents)
        self.volume = Volume(100 * conf.get("volume", 1.0), self.changed); self.volume.setObjectName("plain")
        self.hear = QPushButton("Listen"); self.hear.setObjectName("link"); self.hear.setFixedWidth(74); self.hear.setToolTip("On your speakers"); self.hear.clicked.connect(lambda: win.hear(self))
        self.warn = QLabel(); self.warn.setObjectName("warn"); self.warn.setFixedWidth(14)
        self.more = QToolButton()
        for w in (self.volume, self.hear, self.more):       # the columns stay in line when one of these is not there
            p = w.sizePolicy(); p.setRetainSizeWhenHidden(True); w.setSizePolicy(p)
        self.more.setFixedWidth(78)
        line = QHBoxLayout(); line.setSpacing(10); line.setContentsMargins(0, 0, 0, 0)
        for w in (self.name, self.source):
            line.addWidget(w)
        line.addWidget(self.open, 1)
        for w in (self.volume, self.hear, self.warn, self.more):
            line.addWidget(w)

        self.file = QPushButton("Change…"); self.start_name = QLabel("Start at"); self.start_name.setObjectName("dim")
        self.start = QLineEdit(clock(conf.get("start", 0))); self.start.setFixedWidth(80); self.start.setPlaceholderText("0:00"); self.start.setToolTip("Minutes:seconds")
        self.start.setValidator(QRegularExpressionValidator("[0-9:.,]*", self.start))
        self.shuffle = QToolButton(); self.shuffle.setText("Shuffle"); self.shuffle.setCheckable(True); self.shuffle.setChecked(conf.get("shuffle", False))
        self.fresh = QToolButton(); self.fresh.setText("New each time"); self.fresh.setCheckable(True); self.fresh.setToolTip("On: a new song every time. Off: the song goes on where it was")
        self.fresh.setChecked(not conf.get("go_on", self.moment in GO_ON))
        self.share = Box(); self.share.setMinimumWidth(124); self.share.setToolTip("How often instead of the game's song")
        for value, text in SHARES:
            self.share.addItem(text, value)
        self.songs = QPushButton(); self.songs.setObjectName("link"); self.songs.setToolTip("Listen to songs and switch them off"); self.songs.clicked.connect(lambda: win.browse(self))
        self.below = QWidget(); self.below.setObjectName("plain"); box = QHBoxLayout(self.below); box.setContentsMargins(380 if self.man else 340, 2, 0, 8); box.setSpacing(8)
        for w in (self.file, self.start_name, self.start, self.shuffle, self.fresh, self.share, self.songs):
            box.addWidget(w)
        box.addStretch(1); self.below.hide()
        box = QVBoxLayout(self); box.setContentsMargins(0, 2, 0, 2); box.setSpacing(2); box.addLayout(line); box.addWidget(self.below)

        self.path = conf.get("path", "")
        self.source.setCurrentIndex(max(0, self.source.findData(conf.get("source", "same" if self.team and not self.man else "game"))))
        self.share.setCurrentIndex(min(range(len(SHARES)), key=lambda i: abs(SHARES[i][0] - conf.get("share", 1.0))))
        self.last = self.source.currentData()
        own = sorted((k.split(":")[1] for k in win.events if k.startswith(key + ":")), key=team_name) if not self.team else []
        self.more.setVisible(bool(own))
        if own:
            self.more.setText(f"{len(own)} team" + "s" * (len(own) > 1)); self.more.setToolTip("Teams with a setting of their own"); self.more.setPopupMode(QToolButton.InstantPopup)
            menu = QMenu(self.more)
            for t in own:
                menu.addAction(team_name(t), lambda t=t: win.show_team(t))
            self.more.setMenu(menu); self.more.setStyleSheet("QToolButton::menu-indicator { image: none; }")
        if self.man:
            self.more.setText("Remove"); self.more.show(); self.more.clicked.connect(lambda: win.remove_man(self.key))
        self.draw()
        self.source.currentIndexChanged.connect(self.pick_source); self.open.clicked.connect(self.unfold); self.file.clicked.connect(self.pick_file)
        self.start.editingFinished.connect(self.changed); self.shuffle.toggled.connect(self.changed); self.fresh.toggled.connect(self.changed); self.share.currentIndexChanged.connect(self.changed)

    def draw(self):
        """Texts, and which of the controls fit the choice."""
        kind, m = self.source.currentData(), self.win.manager
        self.source.setProperty("own", kind not in ("game", "same")); self.source.style().unpolish(self.source); self.source.style().polish(self.source)
        game = [s["places"][0] for s in m.in_game(self.key)]
        songs = game
        if kind == "list":
            songs = m.found.get(self.path)
            if songs is None:                   # just chosen, the manager has not looked at it yet
                songs = find_tracks(m.at(self.path)) if self.path else []
        what = self.count(songs, "song" if kind == "list" else "game horn" if self.moment == "goal-horn" else "game sound" if self.moment in ("organ", "x-factor", "hut") else "game song") if m.songs or kind == "list" else "–"
        self.songs.setText(what)
        plain_game, note = what, ["Shared by all teams"] if m.songs and m.shared(self.key) else []
        if self.team and m.changed.get(self.key):       # not known, so it may be heard whatever is set here
            plain_game, note = "Changed by another mod", []
        if self.moment == "goal-horn" and m.songs:      # every arena has one horn; which of them it is, the files do not say
            plain_game, note = ("The arena's own horn", []) if self.team else ("Each arena's own horn", [f"{what} in all"])
        file, often = os.path.basename(self.path.rstrip("/\\")), self.share.currentText().lower() + " time" if self.share.currentData() != 1.0 else ""
        at = seconds(self.start.text())
        if kind == "same":
            c = self.win.events.get(self.moment, {}); k = c.get("source", "game")
            text, info = os.path.basename(c.get("path", "").rstrip("/\\")) if k in ("song", "list") else plain_game if k == "game" else dict(SOURCES)[k], note if k == "game" else ["Set under All teams"]
        elif kind == "song":
            text, info = file, [f"From {clock(at)}" if at else "From the beginning"]
        elif kind == "list":
            text, info = file, [what, "shuffled" if self.shuffle.isChecked() else "in order"]
        elif kind == "player":
            text, info = "Your player", ["New song each time" if self.fresh.isChecked() else "Goes on where it was"]
        else:
            text, info = (plain_game, note) if kind == "game" else ("Nothing is heard", [])
        if self.team and m.changed.get(self.key) and text != plain_game:
            info = ["Game sound changed by another mod"] + info
        self.what.setText(text); self.info.setText(", ".join(x for x in info + [often if kind in OWN else ""] if x)); self.info.setVisible(bool(self.info.text()))
        self.open.setToolTip(self.path if kind in ("song", "list") else "Songs" if kind not in OWN else "More settings"); self.open.setAccessibleName(f"{LABELS[self.moment]}: {text}")
        self.volume.setVisible(kind in OWN); self.hear.setVisible(kind in ("song", "list"))
        self.file.setVisible(kind in ("song", "list")); self.start.setVisible(kind == "song"); self.start_name.setVisible(kind == "song"); self.shuffle.setVisible(kind == "list"); self.fresh.setVisible(kind == "player")
        if kind not in OWN:
            self.open.setChecked(False)
        self.below.setVisible(self.open.isChecked())

    def count(self, songs, one):
        off = sum(s in self.win.off for s in songs)
        return (f"{len(songs) - off} of " if off else "") + f"{len(songs)} {one}" + "s" * (len(songs) != 1)

    def unfold(self):
        if self.source.currentData() not in OWN:    # nothing to set here but the game's songs
            self.open.setChecked(False); self.win.browse(self)
            return
        for r in self.win.rows.values():
            if r is not self and r.open.isChecked():
                r.open.setChecked(False); r.draw()
        self.draw()
        QTimer.singleShot(0, lambda: self.win.area.ensureWidgetVisible(self, 0, 12))

    def pick_source(self):
        kind, fits = self.source.currentData(), None
        if kind in ("song", "list"):
            is_list = os.path.isdir(self.path) or os.path.splitext(self.path)[1].lower() in LISTS
            fits = bool(self.path) and is_list == (kind == "list")
            if not fits and not self.pick_file():
                self.source.blockSignals(True); self.source.setCurrentIndex(self.source.findData(self.last)); self.source.blockSignals(False)
                return
        self.last = kind
        self.draw(); self.changed()

    def pick_file(self):
        if self.source.currentData() == "song":
            path = self.win.ask_song(label(self.key), self.path)
        else:
            box = QMenu(self.win)
            folder, file = box.addAction("Folder…"), box.addAction("Playlist file…")
            what = self.win.choose(box, self.file if self.file.isVisible() else self.source)
            path = QFileDialog.getExistingDirectory(self.win, label(self.key), self.win.folder(self.path)) if what is folder else \
                QFileDialog.getOpenFileName(self.win, label(self.key), self.win.folder(self.path), "Playlists (*.m3u *.m3u8 *.pls)")[0] if what is file else ""
        if path:
            self.path = path
            self.last = self.source.currentData()
            self.draw(); self.changed()
        return bool(path)

    def drop(self, path):
        kind = "list" if os.path.isdir(path) or os.path.splitext(path)[1].lower() in LISTS else "song" if os.path.splitext(path)[1].lower() in AUDIO else None
        if kind:
            self.path = path
            self.source.blockSignals(True); self.source.setCurrentIndex(self.source.findData(kind)); self.source.blockSignals(False)
            self.last = kind
            self.draw(); self.changed()

    def mark_drop(self, on):
        if self.property("drop") != on:
            self.setProperty("drop", on); self.style().unpolish(self); self.style().polish(self)

    def conf(self):
        kind = self.source.currentData()
        c = dict(source=kind)
        if self.path and kind in ("song", "list"):
            c["path"] = self.path
        if kind == "song" and seconds(self.start.text()):
            c["start"] = seconds(self.start.text())
        if kind == "list" and self.shuffle.isChecked():
            c["shuffle"] = True
        if kind == "player" and self.fresh.isChecked() == (self.moment in GO_ON):
            c["go_on"] = not self.fresh.isChecked()
        if kind in OWN and self.share.currentData() != 1.0:
            c["share"] = self.share.currentData()
        if kind in OWN and self.volume.percent() != 100:
            c["volume"] = self.volume.percent() / 100
        return c

    def changed(self):
        self.start.setText(clock(seconds(self.start.text())))
        if self.source.currentData() == "same":
            self.win.events.pop(self.key, None)
        else:
            self.win.events[self.key] = self.conf()
        self.draw(); self.win.no_undo(); self.win.mark_teams(); self.win.later.start()


class Window(QWidget):
    def __init__(self, manager):
        super().__init__()
        self.manager, self.events, self.rows = manager, dict(manager.conf["events"]), {}
        self.off, self.browser = set(manager.conf.get("off", [])), None     # songs that are switched off
        self.opened = {"NHL"}                   # the leagues whose teams are shown
        self.team, self.before = "", None       # the team that is shown, "" = all teams; the settings before one of the two big buttons
        self.found, self.looking = [], False
        self.setWindowTitle("Music Manager for NHL 27"); self.setAcceptDrops(True); self.resize(1240, 860); self.setMinimumSize(1090, 480)
        self.later = QTimer(self, singleShot=True, interval=400); self.later.timeout.connect(self.apply)
        self.listen, self.heard = browser.Listen(self), None; self.listen.ended.connect(self.quiet)

        side = QFrame(); side.setObjectName("side"); side.setFixedWidth(244); box = QVBoxLayout(side); box.setContentsMargins(12, 16, 12, 12); box.setSpacing(8)
        name = QLabel("Music Manager"); name.setObjectName("app")
        self.search = QLineEdit(); self.search.setPlaceholderText("Find a team"); self.search.setClearButtonEnabled(True); self.search.textChanged.connect(self.filter); self.search.returnPressed.connect(self.first_found)
        self.list = QTreeWidget(); self.list.setColumnCount(2); self.list.setHeaderHidden(True); self.list.setIndentation(12); self.list.setRootIsDecorated(False); self.list.setExpandsOnDoubleClick(False); self.list.setAccessibleName("Teams")
        self.list.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff); self.list.setAllColumnsShowFocus(True); self.list.setToolTip("A team's settings count in its home arena")
        h = self.list.header(); h.setStretchLastSection(False); h.setSectionResizeMode(0, QHeaderView.Stretch); h.setSectionResizeMode(1, QHeaderView.ResizeToContents)
        self.list.currentItemChanged.connect(lambda i, _: i and i.data(0, TEAM) is not None and self.show_team(i.data(0, TEAM)))
        self.list.itemClicked.connect(self.fold); self.list.itemExpanded.connect(self.mark_league); self.list.itemCollapsed.connect(self.mark_league)
        box.addWidget(name); box.addWidget(self.search); box.addWidget(self.list, 1)
        self.version = QLabel("v" + sys.modules[type(manager).__module__].VERSION); self.version.setObjectName("small"); self.news = ("", ""); self.newer = QPushButton(); self.newer.setObjectName("link"); self.newer.setStyleSheet("padding: 6px 2px;"); self.newer.clicked.connect(self.ask_news)
        foot = QHBoxLayout(); foot.setContentsMargins(6, 0, 0, 0); foot.setSpacing(4); foot.addWidget(self.version); foot.addStretch(1); foot.addWidget(self.newer); box.addLayout(foot); self.show_news()

        top = QHBoxLayout(); top.setSpacing(8)
        self.dot, self.now, self.what = QLabel("●"), Short("title"), Short("small")
        text = QVBoxLayout(); text.setSpacing(0); text.addWidget(self.what); text.addWidget(self.now)
        self.players = QComboBox(); self.players.setMinimumWidth(190); self.players.setToolTip("Music player. A browser gives the sound of all its tabs"); self.players.addItem("Player: automatic", "auto")
        if manager.conf["player"] != "auto":
            self.players.addItem(manager.conf["player"].split(".")[0].capitalize(), manager.conf["player"]); self.players.setCurrentIndex(1)
        self.players.activated.connect(self.later.start)
        self.own = QPushButton(); self.own.setCheckable(True); self.own.setChecked(manager.faceoff.on); self.own.setToolTip("From the next start of the game. Off: the game's own music, and Faceoff's online play works")
        self.own.clicked.connect(lambda on: threading.Thread(target=manager.faceoff.set_on, args=(on,), daemon=True).start())
        self.play = QPushButton(); self.play.setObjectName("play"); self.play.clicked.connect(self.start_game)
        self.other = QToolButton(); self.other.setText("…"); self.other.setToolTip("Choose the Faceoff folder"); self.other.clicked.connect(self.ask_faceoff); self.busy, self.beat = False, 0
        top.addWidget(self.dot); top.addLayout(text, 1)
        for w in (self.players, self.own, self.play, self.other):
            top.addWidget(w)
        self.song = Short("small")

        self.alert = QFrame(); self.alert.setObjectName("bar"); self.wrong = QLabel(); self.wrong.setObjectName("warn"); self.wrong.setWordWrap(True)
        self.choose_game = QPushButton("Choose the game folder"); self.choose_game.setToolTip("The folder of NHL 27, with Data and Patch in it. It is only read."); self.choose_game.clicked.connect(self.ask_game)
        line = QHBoxLayout(self.alert); line.setContentsMargins(16, 8, 16, 8); line.addWidget(self.wrong, 1); line.addWidget(self.choose_game)
        self.installer, self.copied = ffmpeg.Installer(), False; self.get = QPushButton(); self.get.clicked.connect(self.get_ffmpeg); line.addWidget(self.get)

        head = QHBoxLayout(); head.setSpacing(8); self.head = QLabel(); self.head.setObjectName("team"); self.place = QLabel("In the home arena"); self.place.setObjectName("dim")
        self.arena = QToolButton(); self.arena.setToolTip("The arena you play in"); self.arena.clicked.connect(lambda: self.show_team(self.manager.home or "")); self.arena.hide()
        self.undo = QPushButton("Undo"); self.undo.setObjectName("link"); self.undo.clicked.connect(self.take_back); self.undo.hide()
        self.everywhere = QPushButton("My player everywhere"); self.everywhere.setToolTip("All music lines. Goals and other sounds stay as they are"); self.everywhere.clicked.connect(lambda: self.set_all(True))
        self.back = QPushButton(); self.back.clicked.connect(lambda: self.set_all(False))
        for w in (self.head, self.place, self.arena):
            head.addWidget(w)
        head.addStretch(1)
        for w in (self.undo, self.everywhere, self.back):
            head.addWidget(w)

        self.area = QScrollArea(); self.area.setWidgetResizable(True); self.area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        main = QVBoxLayout(); main.setContentsMargins(24, 16, 14, 10); main.setSpacing(10); main.addLayout(top); main.addWidget(self.alert); main.addLayout(head); main.addWidget(self.area, 1); main.addWidget(self.song)
        box = QHBoxLayout(self); box.setContentsMargins(0, 0, 0, 0); box.setSpacing(0); box.addWidget(side); box.addLayout(main, 1)
        self.load()
        if manager.list_problem == UPDATED:
            self.read_game(manager.root)
        self.known_game()
        self.tick = QTimer(self, interval=500); self.tick.timeout.connect(self.refresh); self.tick.start()
        self.refresh(); self.list.setFocus()

    # --- the teams

    def load(self):
        """What depends on the list of the game's songs: the teams, and the number of songs in each line."""
        self.songs, own, leagues = self.manager.songs, {}, {}
        for t in self.manager.teams:
            leagues.setdefault(t["league"], []).append(t["key"])
        if not leagues:                         # a list without teams: the clubs with a goal song and an intro
            for keys in self.manager.keys.values():
                for k in keys[:-1]:
                    own.setdefault(k.split(":")[1], set()).add(k.split(":")[0])
            leagues["NHL"] = sorted((t for t, e in own.items() if len(e) > 1), key=team_name)
        self.men = {name: team for name, team in self.manager.men}
        self.leagues, self.league = list(leagues.items()), {t: name for name, teams in leagues.items() for t in teams}
        self.teams = list(self.league)
        self.team = self.team if self.team in self.teams or self.team == PLAYERS else ""
        self.list.blockSignals(True); self.list.clear(); self.items = {}
        self.items[""] = QTreeWidgetItem(["All teams", ""]); self.items[""].setData(0, TEAM, ""); self.list.addTopLevelItem(self.items[""])
        i = self.items[PLAYERS] = QTreeWidgetItem(["Players", ""]); i.setData(0, TEAM, PLAYERS); i.setForeground(1, QColor("#7cc4ff")); i.setTextAlignment(1, Qt.AlignRight | Qt.AlignVCenter); i.setToolTip(0, "Goal songs for single players"); self.list.addTopLevelItem(i)
        for league, teams in self.leagues:
            if teams:
                top = QTreeWidgetItem([league, ""]); top.setFlags(Qt.ItemIsEnabled); top.setTextAlignment(1, Qt.AlignRight | Qt.AlignVCenter); self.list.addTopLevelItem(top)
                for t in teams:
                    i = self.items[t] = QTreeWidgetItem([team_name(t), ""]); i.setToolTip(0, f"{team_name(t)}, {league}"); i.setData(0, TEAM, t); i.setForeground(1, QColor("#7cc4ff")); i.setTextAlignment(1, Qt.AlignRight | Qt.AlignVCenter); top.addChild(i)
                top.setExpanded(league in self.opened or self.team in teams)
        self.list.setCurrentItem(self.items[self.team]); self.list.blockSignals(False); self.filter()
        self.fill(); self.mark_teams()

    def filter(self):
        words = [plain(w) for w in self.search.text().split()]
        for n in range(self.list.topLevelItemCount()):
            top = self.list.topLevelItem(n); hits = 0
            for i in (top.child(k) for k in range(top.childCount())):
                there = all(w in plain(f"{i.text(0)} {top.text(0)}") for w in words); i.setHidden(not there); hits += there
            top.setHidden(bool(words) and not hits)
            top.setExpanded(bool(hits) if words else top.text(0) in self.opened or self.league.get(self.team) == top.text(0))
        if not words and self.team in self.teams:
            self.list.scrollToItem(self.items[self.team])

    def fold(self, item):
        """A click on a league opens or closes it."""
        if item.childCount():
            item.setExpanded(not item.isExpanded())
            if not self.search.text():
                (self.opened.add if item.isExpanded() else self.opened.discard)(item.text(0))

    def first_found(self):
        there = next((t for t in self.teams if not self.items[t].isHidden()), None)
        if self.search.text() and there is not None:
            self.show_team(there)

    def show_team(self, team):
        team = team if team in self.items else ""
        if team in self.teams:
            self.items[team].parent().setExpanded(True)
        self.list.blockSignals(True); self.list.setCurrentItem(self.items[team]); self.list.blockSignals(False)
        if self.team != team:
            self.team = team; self.no_undo()
            QTimer.singleShot(0, lambda: (self.fill(), self.area.verticalScrollBar().setValue(0)))

    def mark_teams(self):
        """How many settings of its own each team has."""
        for t in self.teams:
            n = sum(k.endswith(":" + t) for k in self.events)
            self.items[t].setText(1, f"{n} own" if n else "")
        n = sum(k.startswith("player-goal:") for k in self.events); self.items[PLAYERS].setText(1, str(n) if n else "")
        for n in range(self.list.topLevelItemCount()):
            self.mark_league(self.list.topLevelItem(n))

    def mark_league(self, top):
        """The number of its teams, blue when one that is hidden has settings of its own."""
        if top.childCount():
            own = not top.isExpanded() and any(top.child(k).text(1) for k in range(top.childCount()))
            top.setText(1, f"{top.childCount()}  {'▾' if top.isExpanded() else '▸'}"); top.setForeground(1, QColor("#7cc4ff" if own else "#a9bacb"))

    # --- the lines

    def keys(self):
        """[(group, keys)] of what is shown"""
        if self.team == PLAYERS:
            return [("", sorted((k for k in self.events if k.startswith("player-goal:")), key=plain))]
        out = [(g, [f"{e}:{self.team}" if self.team else e for e in events if not self.team or e in ARENA]) for g, events in GROUPS.items()]
        return [(g, keys) for g, keys in out if keys]

    def fill(self):
        self.quiet()
        inner, self.rows = QWidget(), {}; box = QVBoxLayout(inner); box.setContentsMargins(0, 0, 10, 8); box.setSpacing(0)
        for group, keys in self.keys():
            if self.team == PLAYERS:
                self.add = QLineEdit(); self.add.setPlaceholderText("Add a player"); self.add.setClearButtonEnabled(True); self.add.setFixedWidth(430); self.add.setToolTip("Somebody who is not in the list: first and last name as in the game")
                self.names = Names(self.manager.men, self.add); self.add.setCompleter(self.names); self.names.activated[str].connect(lambda name: QTimer.singleShot(0, lambda: self.add_man(name))); self.add.returnPressed.connect(lambda: self.add_man(self.add.text()))
                box.addSpacing(6); box.addWidget(self.add); box.addSpacing(10)
            else:
                head = QLabel(group); head.setObjectName("group"); head.setIndent(0); box.addWidget(head)
            for key in keys:
                self.rows[key] = Row(self, key); box.addWidget(self.rows[key])
        box.addStretch(1)
        self.area.setWidget(inner)              # the old lines go with their widget
        men = self.team == PLAYERS
        self.head.setText("Players" if men else team_name(self.team) if self.team else "All teams"); self.place.setVisible(bool(self.team)); self.place.setText("Goal songs, in every arena" if men else f"{self.league.get(self.team)} · In the home arena")
        self.everywhere.setHidden(men); self.back.setHidden(men)
        self.back.setText("Default" if self.team else "Game music"); self.back.setToolTip("All lines of this team as set under All teams" if self.team else "All lines, also goals and other sounds. Teams keep their own")

    def add_man(self, name):
        """A song for the goals of one player: asks for the file, and without one nothing is added."""
        name = " ".join(name.split()); known = next((n for n in self.men if plain(n) == plain(name)), None); name = known or name
        if self.team != PLAYERS or " " not in name or ":" in name:
            return
        key = "player-goal:" + name
        if key not in self.events:
            path = self.ask_song(f"{name}'s goal song", "")
            if not path:
                return
            self.events[key] = dict(source="song", path=path); self.no_undo(); self.mark_teams(); self.later.start()
        self.fill(); QTimer.singleShot(0, lambda: key in self.rows and self.area.ensureWidgetVisible(self.rows[key], 0, 12))

    def remove_man(self, key):
        before = dict(self.events); self.events.pop(key, None); self.before = before
        QTimer.singleShot(0, self.fill); self.mark_teams(); self.undo.show(); self.later.start()

    def ask_song(self, title, path):
        return QFileDialog.getOpenFileName(self, title, self.folder(path), "Songs (" + " ".join("*" + e for e in sorted(AUDIO)) + ")")[0]

    def set_all(self, mine):
        """My player on every line that can have it, or everything back."""
        before = dict(self.events)
        for key in [k for _, keys in self.keys() for k in keys]:
            if not mine:
                self.events.pop(key, None)
            elif key.split(":")[0] not in TRIGGERS and self.events.get(key, {}).get("source") != "player":
                self.events[key] = dict(source="player")
        if self.events != before:
            self.before = before; self.fill(); self.mark_teams(); self.undo.show(); self.later.start()

    def take_back(self):
        if self.before is not None:
            self.events = self.before; self.no_undo(); self.fill(); self.mark_teams(); self.later.start()

    def no_undo(self):
        self.before = None; self.undo.hide()

    def hear(self, row):
        """The file, or a song of the folder, on the computer's own speakers. The second click stops it."""
        again = self.heard is row
        self.quiet()
        if again or not row.path:
            return
        m, kind, c = self.manager, row.source.currentData(), row.conf()
        tracks = [t for t in find_tracks(m.at(row.path)) if kind == "song" or t not in self.off]
        if not tracks:
            return
        track = random.choice(tracks) if c.get("shuffle") else tracks[0]
        try:
            got = Deck(m.library, [track], start=c.get("start", 0)).begin(track)
        except OSError:                         # no FFmpeg: the line at the top says so
            got = None
        if got:
            self.heard = row; row.hear.setText("Stop"); self.listen.play(got[0])

    def quiet(self):
        row, self.heard = self.heard, None
        self.listen.stop()
        if row:
            row.hear.setText("Listen")

    def ask_game(self):
        folder = QFileDialog.getExistingDirectory(self, "The folder of NHL 27, with Data and Patch in it", self.manager.root if os.path.isdir(self.manager.root) else os.path.expanduser("~"))
        if folder:
            self.read_game(folder)

    def ask_faceoff(self):
        link = self.manager.faceoff
        folder = QFileDialog.getExistingDirectory(self, "The folder of Faceoff", link.folder if os.path.isdir(link.folder) else os.path.expanduser("~"))
        good = bool(folder) and link.choose(folder)
        self.known_game()
        return good

    def known_game(self):
        """Faceoff on Windows knows where the game is: nobody has to say it twice."""
        root = self.manager.faceoff.root() if faceoff.WINDOWS and self.manager.list_problem and self.manager.reading is None else None
        if root and root != self.manager.root:
            self.read_game(root)

    def start_game(self):
        """The first time it asks where Faceoff is."""
        if self.manager.faceoff.ready or self.ask_faceoff():
            self.busy = self.manager.faceoff.starting = not faceoff.WINDOWS; self.refresh()
            threading.Thread(target=self.manager.faceoff.start, daemon=True).start()

    def read_game(self, folder):
        threading.Thread(target=self.manager.read_game, args=(folder,), daemon=True).start()

    def browse(self, row):
        self.quiet()
        if self.browser:
            self.browser.close(); self.browser.deleteLater()
        self.browser = browser.Songs(self, row.key, row.path if row.source.currentData() == "list" else "")
        self.browser.show()

    def choose(self, menu, widget):
        return menu.exec(widget.mapToGlobal(widget.rect().bottomLeft()))

    def folder(self, path):
        return os.path.dirname(path) if path else os.path.expanduser("~/Music")

    def apply(self):
        events = {k: c for k, c in self.events.items() if c.get("source", "game") != "game" or ":" in k}
        self.events = dict(events)
        threading.Thread(target=self.manager.apply, args=(self.players.currentData(), events, sorted(self.off))).start()

    def look(self):
        b = player.backend()
        self.found = b.players() if b else []
        link = self.manager.faceoff; link.ended(); self.busy = link.busy(); self.beat += 1
        if self.beat % 20 == 1:                 # at the start and every ten seconds: Faceoff and the game get updates
            link.check()
        if "FFmpeg" in self.manager.missing and not self.manager.error and self.installer.state != "running" and ffmpeg.there():
            self.manager.apply()                # it is there now: the player's own files play
        self.looking = False

    def ask_news(self):
        """Is there a newer version? The second click opens its page."""
        state, new = self.news
        if state == "newer":
            QDesktopServices.openUrl(QUrl(updates.page(new)))
        elif state != "asking":
            self.news = "asking", ""; self.show_news()
            threading.Thread(target=lambda: setattr(self, "news", updates.check(self.version.text()[1:])), daemon=True).start()     # refresh shows the answer

    def show_news(self):
        state, new = self.news
        self.newer.setText({"asking": "Checking…", "current": "Up to date", "newer": f"Get {new}", "failed": "Try again"}.get(state, "Check for updates"))
        self.newer.setToolTip({"newer": "Opens the download page. Your settings stay", "failed": "GitHub could not be reached", "current": "Click to check again"}.get(state, "Asks GitHub for the newest version"))

    def get_ffmpeg(self):
        way = self.installer.way
        if way == "winget":
            self.installer.start()
        elif way == "copy":
            QApplication.clipboard().setText(ffmpeg.command()); self.copied = True
        else:
            QDesktopServices.openUrl(QUrl(ffmpeg.PAGE))
        self.refresh()

    def show_ffmpeg(self):
        """The button beside "FFmpeg is missing". Returns what the line says about it."""
        i, lost = self.installer, "FFmpeg" in self.manager.missing
        self.get.setVisible(lost); self.get.setEnabled(i.state != "running")
        self.get.setText("Installing…" if i.state == "running" else {"winget": "Install FFmpeg" if not i.text else "Try again", "copy": "Copied" if self.copied else "Copy the install command"}.get(i.way, "Open the FFmpeg page"))
        self.get.setToolTip({"winget": "Windows' own installer (winget) downloads FFmpeg, free software by other people.\nA click accepts its licence (GPL 3) and the terms of winget.", "copy": "Paste it in a terminal: " + ffmpeg.command() if i.way == "copy" else ""}
                            .get(i.way, "Put ffmpeg.exe next to NHL 27 Music Manager.exe" if faceoff.WINDOWS else "Install the package ffmpeg of your system"))
        return "Installing FFmpeg" if i.state == "running" else i.text or (f"Paste in a terminal: {ffmpeg.command()}" if self.copied else "FFmpeg is missing")

    def refresh(self):
        self.show_news()
        m, playing, p = self.manager, self.manager.playing, self.manager.player
        if m.songs is not self.songs:
            self.load()
        about = self.show_ffmpeg()
        lost, link = [about if x == "FFmpeg" else x + " is missing" for x in m.missing] + [x for x in [m.faceoff.problem] if x], m.faceoff
        if link.on and "not supported yet" in m.faceoff.problem:
            lost.append("without Own music it starts")
        self.play.setText("Open Faceoff" if faceoff.WINDOWS else "Start NHL 27"); self.play.setEnabled(not self.busy); self.own.setChecked(link.on); self.own.setText("Own music: " + ("On" if link.on else "Off"))
        self.play.setToolTip("" if link.command else link.folder if link.ready else "Asks for the Faceoff folder first"); self.other.setVisible(link.ready and not link.command)
        self.wrong.setText(f"Reading the game's songs: {m.reading:.0%}" if m.reading is not None else "   ·   ".join(([m.list_problem] if m.list_problem else []) + lost))
        self.choose_game.setVisible(bool(m.list_problem) and m.reading is None); self.alert.setVisible(bool(self.wrong.text()))
        self.area.setEnabled(not m.error); self.everywhere.setEnabled(not m.error); self.back.setEnabled(not m.error); self.undo.setEnabled(not m.error); self.players.setEnabled(not m.error); self.own.setEnabled(not m.error)
        self.dot.setStyleSheet(f"color: {'#ff6b6b' if m.error else '#5fd38a' if m.conn else '#6b8098'}")
        self.now.setText(m.error or (("Silence" if playing[2] and not playing[1] else playing[1] if playing[2] else "Game music") if playing else "Game connected" if m.conn else "Waiting for the game"))
        self.what.setText(label(playing[0]) if playing else "")
        self.arena.setVisible(bool(m.home) and m.home != self.team); self.arena.setText(f"Arena: {team_name(m.home)}" if m.home else "")
        if not self.looking and self.isVisible():
            self.looking = True
            threading.Thread(target=self.look, daemon=True).start()
        want = [("auto", "Player: automatic")] + [(x["id"], x["name"]) for x in self.found]
        if self.players.currentData() not in [w[0] for w in want]:
            want.append((self.players.currentData(), self.players.currentText()))
        if want != [(self.players.itemData(i), self.players.itemText(i)) for i in range(self.players.count())] and not self.players.view().isVisible():
            keep = self.players.currentData(); self.players.clear()
            for value, text in want:
                self.players.addItem(text, value)
            self.players.setCurrentIndex(self.players.findData(keep))
        s = (p.state if p else None) or next((x for x in self.found if x["id"] == self.players.currentData() or self.players.currentData() == "auto" and x["status"] == "Playing"), {})
        self.song.setText("Player: " + " · ".join(x for x in (s.get("name"), s.get("title")) if x) if s else "")
        for key, row in self.rows.items():
            text, lost = m.problems.get(key, ""), len(m.left_out.get(row.path, [])) if row.source.currentData() == "list" else 0
            if lost and not text:
                text = f"{lost} song" + "s" * (lost > 1) + " of the playlist not found"
            row.warn.setText("!" if text else ""); row.warn.setToolTip(text)

    def row_at(self, pos):
        if not self.area.isEnabled() or not self.area.viewport().rect().contains(self.area.viewport().mapFrom(self, pos)):
            return None
        return next((r for r in self.rows.values() if r.rect().contains(r.mapFrom(self, pos))), None)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dragMoveEvent(self, e):
        row = self.row_at(e.position().toPoint()); e.setAccepted(row is not None); self.mark_drop(row)

    def dragLeaveEvent(self, e):
        self.mark_drop(None)

    def mark_drop(self, row):
        for r in self.rows.values():
            r.mark_drop(r is row)

    def dropEvent(self, e):
        row, urls = self.row_at(e.position().toPoint()), [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        self.mark_drop(None)
        if row and urls:
            row.drop(urls[0])

    def closeEvent(self, e):
        self.quiet()
        if self.later.isActive():
            self.later.stop(); self.apply()
        super().closeEvent(e)


def icon():
    p = QPixmap(64, 64); p.fill(Qt.transparent); q = QPainter(p); q.setRenderHint(QPainter.Antialiasing); q.setPen(Qt.NoPen)
    q.setBrush(QColor("#2f8be0")); q.drawRoundedRect(2, 2, 60, 60, 14, 14); q.setBrush(QColor("white"))
    for i, h in enumerate((18, 34, 26, 40, 22)):
        q.drawRoundedRect(12 + i * 9, 32 - h // 2, 5, h, 2, 2)
    q.end()
    return QIcon(p)


def make_app():
    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setApplicationName("nhl27-music-manager"); app.setDesktopFileName("nhl27-music-manager"); app.setApplicationDisplayName("Music Manager for NHL 27"); app.setStyle("Fusion"); app.setWindowIcon(icon())
    pal = QPalette(); pal.setColor(QPalette.PlaceholderText, QColor("#a9bacb")); app.setPalette(pal); here = os.path.dirname(os.path.abspath(__file__)).replace("\\", "/"); app.setStyleSheet(STYLE.replace("ARROW", here + "/arrow.png").replace("CHECK", here + "/check.png"))
    return app


def run(manager):
    app = make_app()
    signal.signal(signal.SIGINT, signal.SIG_DFL)
    win = Window(manager); win.show()
    threading.Thread(target=manager.serve, daemon=True).start()
    code = app.exec()
    manager.faceoff.close()                     # without the Music Manager, Faceoff is as it was
    manager.reset()                             # the player goes back to the speakers
    return code
