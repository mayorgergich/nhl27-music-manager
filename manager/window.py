"""The window of the Music Manager: one line per event in the game, with what plays there."""
import os, signal, sys, threading
from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QIcon, QPainter, QPalette, QPixmap
from PySide6.QtWidgets import (QApplication, QCheckBox, QComboBox, QFileDialog, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QMenu, QPushButton, QScrollArea, QSlider,
                               QToolButton, QVBoxLayout, QWidget)
import browser, faceoff, player
from game_songs import UPDATED
from events import ARENA, EVENTS, GO_ON, GROUPS, LABELS, TRIGGERS, label, team_name
from sources import AUDIO, find_tracks

SOURCES = [("game", "Game music"), ("player", "Music player"), ("song", "Song"), ("list", "Playlist"), ("silent", "Silence")]
if faceoff.WINDOWS:
    SOURCES[1] = ("player", "Player (experimental)")
FILES = [("game", "Game sound"), ("song", "Audio file"), ("list", "Folder"), ("silent", "Silence")]        # for events
SHARES = [(1.0, "Always"), (0.5, "Every 2nd"), (0.34, "Every 3rd"), (0.25, "Every 4th"), (0.1, "Every 10th")]
LISTS = {".m3u", ".m3u8", ".pls"}
STYLE = """
* { font-size: 14px; } QWidget { background: #12161c; color: #e6ebf2; }
QFrame#bar { background: #1a2029; border-radius: 10px; } QFrame#bar * { background: transparent; }
QLabel#title { font-size: 16px; font-weight: 600; } QLabel#group { color: #7fb7ff; font-size: 12px; font-weight: 700; padding: 14px 0 2px 0; }
QLabel#dim { color: #8d99a8; } QLabel#warn { color: #ffb454; font-weight: 700; }
QComboBox, QLineEdit, QPushButton, QToolButton { background: #222a35; border: 1px solid #313b49; border-radius: 6px; padding: 5px 10px; min-height: 20px; }
QFrame#bar QComboBox { background: #222a35; }
QComboBox:hover, QPushButton:hover, QToolButton:hover, QLineEdit:hover { border-color: #5a6b80; }
QComboBox:focus, QPushButton:focus, QToolButton:focus, QLineEdit:focus { border-color: #7fb7ff; }
QComboBox[own="true"] { border-color: #3f7fd0; background: #1d3048; } QToolButton:checked { background: #1d3048; border-color: #3f7fd0; }
QComboBox::drop-down { border: none; width: 24px; } QComboBox::down-arrow { image: url("ARROW"); width: 12px; height: 12px; } QComboBox QAbstractItemView { background: #222a35; selection-background-color: #2f5f9c; }
QSlider::groove:horizontal { height: 4px; background: #313b49; border-radius: 2px; } QSlider::sub-page:horizontal { background: #3f7fd0; border-radius: 2px; }
QSlider::handle:horizontal { width: 14px; height: 14px; margin: -5px 0; border-radius: 7px; background: #e6ebf2; } QSlider::handle:horizontal:hover { background: #7fb7ff; }
QPushButton#file { text-align: left; } QPushButton#songs { text-align: left; background: transparent; border-color: transparent; color: #8d99a8; padding-left: 4px; }
QPushButton#songs:hover { color: #7fb7ff; } QPushButton#songs:focus { border-color: #7fb7ff; }
QTreeWidget { background: #1a2029; border: 1px solid #313b49; border-radius: 6px; outline: none; } QTreeWidget::item { padding: 5px 4px; } QTreeWidget::item:selected { background: #24344a; } QTreeWidget::item:hover { background: #222a35; }
QTreeWidget::indicator { width: 16px; height: 16px; border-radius: 4px; border: 1px solid #5a6b80; background: #12161c; } QTreeWidget::indicator:checked { background: #3f7fd0; border-color: #3f7fd0; image: url("CHECK"); }
QScrollArea { border: none; } QPushButton:disabled { color: #5a6b80; } QPushButton#play { background: #2f5f9c; border-color: #3f7fd0; font-weight: 600; } QPushButton#play:disabled { background: #222a35; border-color: #313b49; }
QCheckBox { spacing: 8px; } QCheckBox::indicator { width: 16px; height: 16px; border-radius: 4px; border: 1px solid #5a6b80; background: #12161c; } QCheckBox::indicator:checked { background: #3f7fd0; border-color: #3f7fd0; image: url("CHECK"); }
QCheckBox:focus { color: #7fb7ff; }
QScrollBar:vertical { background: transparent; width: 10px; margin: 0; } QScrollBar::handle:vertical { background: #313b49; border-radius: 5px; min-height: 40px; }
QScrollBar::handle:vertical:hover { background: #5a6b80; } QScrollBar::add-line, QScrollBar::sub-line { height: 0; } QScrollBar::add-page, QScrollBar::sub-page { background: transparent; }
QToolTip { background: #222a35; color: #e6ebf2; border: 1px solid #5a6b80; padding: 4px; } QMenu { background: #222a35; border: 1px solid #313b49; } QMenu::item { padding: 6px 18px; } QMenu::item:selected { background: #2f5f9c; }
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
        self.slider.setRange(2, 30); self.slider.setPageStep(2); self.slider.setFixedWidth(100); self.text.setFixedWidth(46); self.text.setObjectName("dim"); self.setToolTip("Volume")
        self.slider.wheelEvent = lambda e: e.ignore()
        self.slider.mouseDoubleClickEvent = lambda e: self.slider.setValue(20)
        self.slider.setValue(round(percent / 5)); self.show_text()
        self.slider.valueChanged.connect(lambda: (self.show_text(), changed()))
        box = QHBoxLayout(self); box.setContentsMargins(6, 0, 0, 0); box.setSpacing(8); box.addWidget(self.slider); box.addWidget(self.text)

    def percent(self):
        return self.slider.value() * 5

    def show_text(self):
        self.text.setText(f"{self.percent()} %")


class Row:
    """The controls of one event in the grid."""

    def __init__(self, win, key):
        self.win, self.key, conf = win, key, win.events.get(key, {})
        self.event, _, self.team = key.partition(":")
        self.name = QLabel(LABELS[self.event])
        self.source = Box(); self.source.setMinimumWidth(140)
        self.songs = QPushButton(); self.songs.setObjectName("songs"); self.songs.setToolTip("Songs"); self.songs.clicked.connect(lambda: win.browse(self))
        for value, text in ([("same", "As all teams")] if self.team else []) + (FILES if self.event in TRIGGERS else SOURCES):
            self.source.addItem(text, value)
            if value == "player" and faceoff.WINDOWS:
                self.source.setItemData(self.source.count() - 1, "Not yet tried on a real Windows PC", Qt.ToolTipRole)
        self.file = QPushButton(); self.file.setObjectName("file")
        self.where = QWidget(); self.where.setFixedWidth(250); box = QHBoxLayout(self.where); box.setContentsMargins(0, 0, 0, 0); box.setSpacing(6); box.addWidget(self.file); box.addWidget(self.songs)
        self.start = QLineEdit(clock(conf.get("start", 0))); self.start.setFixedWidth(98); self.start.setPlaceholderText("0:00"); self.start.setToolTip("Start at")
        self.shuffle = QToolButton(); self.shuffle.setText("Shuffle"); self.shuffle.setCheckable(True); self.shuffle.setFixedWidth(98); self.shuffle.setChecked(conf.get("shuffle", False))
        self.fresh = QToolButton(); self.fresh.setText("New song"); self.fresh.setCheckable(True); self.fresh.setFixedWidth(98); self.fresh.setToolTip("New song every time")
        self.fresh.setChecked(not conf.get("go_on", self.event in GO_ON))
        self.share = Box(); self.share.setMinimumWidth(124); self.share.setToolTip("How often instead of the game's song")
        for value, text in SHARES:
            self.share.addItem(text, value)
        self.volume = Volume(100 * conf.get("volume", 1.0), self.changed)
        self.warn = QLabel(); self.warn.setObjectName("warn"); self.warn.setFixedWidth(16)
        self.more = QToolButton()
        self.path = conf.get("path", "")
        self.source.setCurrentIndex(max(0, self.source.findData(conf.get("source", "same" if self.team else "game"))))
        self.share.setCurrentIndex(min(range(len(SHARES)), key=lambda i: abs(SHARES[i][0] - conf.get("share", 1.0))))
        self.last = self.source.currentData()
        self.show()
        self.source.currentIndexChanged.connect(self.pick_source)
        self.file.clicked.connect(self.pick_file)
        self.start.editingFinished.connect(self.changed); self.shuffle.toggled.connect(self.changed); self.fresh.toggled.connect(self.changed); self.share.currentIndexChanged.connect(self.changed)
        own = sorted((k.split(":")[1] for k in win.events if k.startswith(key + ":")), key=team_name) if not self.team else []
        self.more.setVisible(bool(own))
        if own:
            self.more.setText(f"{len(own)} team" + "s" * (len(own) > 1)); self.more.setToolTip("Teams with a setting of their own"); self.more.setPopupMode(QToolButton.InstantPopup)
            menu = QMenu(self.more)
            for t in own:
                menu.addAction(team_name(t), lambda t=t: win.show_team(t))
            self.more.setMenu(menu); self.more.setStyleSheet("QToolButton::menu-indicator { image: none; }")
        self.widgets = [(self.name, 0), (self.source, 1), (self.where, 2), (self.start, 3), (self.shuffle, 3), (self.fresh, 3), (self.share, 4), (self.volume, 5), (self.warn, 6), (self.more, 7)]

    def show(self):
        kind = self.source.currentData()
        self.source.setProperty("own", kind not in ("game", "same")); self.source.style().unpolish(self.source); self.source.style().polish(self.source)
        text = os.path.basename(self.path.rstrip("/\\")) or "Choose…"
        wide = 136 if kind == "list" else 250
        self.file.setFixedWidth(wide); self.file.setText(self.file.fontMetrics().elidedText(text, Qt.ElideMiddle, wide - 24)); self.file.setToolTip(self.path)
        m = self.win.manager
        songs = m.found.get(self.path) if kind == "list" else [s["places"][0] for s in m.in_game(self.key)]
        if songs is None:                       # just chosen, the manager has not looked at it yet
            songs = find_tracks(m.at(self.path)) if self.path else []
        off, one = sum(s in self.win.off for s in songs), "horn" if self.event == "goal-horn" else "song"
        text = (f"{len(songs) - off} of " if off else "") + f"{len(songs)} {one}" + "s" * (len(songs) != 1)
        if len(songs) == 1 and kind != "list" and not off:
            text += f" · {clock(round(m.in_game(self.key)[0]['seconds']))}"
        if kind == "same":
            c = self.win.events.get(self.event, {}); k = c.get("source", "game")
            text = (os.path.basename(c.get("path", "").rstrip("/\\")) if k in ("song", "list") else dict(FILES if self.event in TRIGGERS else SOURCES)[k]) + " · " + text
        wide = 108 if kind == "list" else 250
        self.songs.setFixedWidth(wide); self.songs.setText(self.songs.fontMetrics().elidedText(text, Qt.ElideMiddle, wide - 14)); self.songs.setVisible(kind != "song")
        self.file.setVisible(kind in ("song", "list")); self.start.setVisible(kind == "song"); self.shuffle.setVisible(kind == "list"); self.fresh.setVisible(kind == "player")
        self.share.setVisible(kind in ("player", "song", "list")); self.volume.setVisible(kind in ("player", "song", "list"))

    def pick_source(self):
        kind, fits = self.source.currentData(), None
        if kind in ("song", "list"):
            is_list = os.path.isdir(self.path) or os.path.splitext(self.path)[1].lower() in LISTS
            fits = bool(self.path) and is_list == (kind == "list")
            if not fits and not self.pick_file():
                self.source.blockSignals(True); self.source.setCurrentIndex(self.source.findData(self.last)); self.source.blockSignals(False)
                return
        self.last = kind
        self.show(); self.changed()

    def pick_file(self):
        if self.source.currentData() == "song":
            path = QFileDialog.getOpenFileName(self.win, label(self.key), self.win.folder(self.path), "Songs (" + " ".join("*" + e for e in sorted(AUDIO)) + ")")[0]
        else:
            box = QMenu(self.win)
            folder, file = box.addAction("Folder…"), box.addAction("Playlist file…")
            what = self.win.choose(box, self.file if self.file.isVisible() else self.source)
            path = QFileDialog.getExistingDirectory(self.win, label(self.key), self.win.folder(self.path)) if what is folder else \
                QFileDialog.getOpenFileName(self.win, label(self.key), self.win.folder(self.path), "Playlists (*.m3u *.m3u8 *.pls)")[0] if what is file else ""
        if path:
            self.path = path
            self.last = self.source.currentData()
            self.show(); self.changed()
        return bool(path)

    def drop(self, path):
        kind = "list" if os.path.isdir(path) or os.path.splitext(path)[1].lower() in LISTS else "song" if os.path.splitext(path)[1].lower() in AUDIO else None
        if kind:
            self.path = path
            self.source.blockSignals(True); self.source.setCurrentIndex(self.source.findData(kind)); self.source.blockSignals(False)
            self.last = kind
            self.show(); self.changed()

    def conf(self):
        kind = self.source.currentData()
        c = dict(source=kind)
        if self.path and kind in ("song", "list"):
            c["path"] = self.path
        if kind == "song" and seconds(self.start.text()):
            c["start"] = seconds(self.start.text())
        if kind == "list" and self.shuffle.isChecked():
            c["shuffle"] = True
        if kind == "player" and self.fresh.isChecked() == (self.event in GO_ON):
            c["go_on"] = not self.fresh.isChecked()
        if kind in ("player", "song", "list") and self.share.currentData() != 1.0:
            c["share"] = self.share.currentData()
        if kind in ("player", "song", "list") and self.volume.percent() != 100:
            c["volume"] = self.volume.percent() / 100
        return c

    def changed(self):
        self.start.setText(clock(seconds(self.start.text())))
        if self.source.currentData() == "same":
            self.win.events.pop(self.key, None)
        else:
            self.win.events[self.key] = self.conf()
        self.win.mark_teams(); self.win.later.start()


class Window(QWidget):
    def __init__(self, manager):
        super().__init__()
        self.manager, self.events, self.rows = manager, dict(manager.conf["events"]), {}
        self.off, self.browser = set(manager.conf.get("off", [])), None     # songs that are switched off
        self.team = ""                          # the team that is shown, "" = all teams
        self.found, self.looking = [], False
        self.setWindowTitle("Music Manager for NHL 27"); self.setAcceptDrops(True); self.resize(1150, 820); self.setMinimumWidth(1130)
        self.later = QTimer(self, singleShot=True, interval=400); self.later.timeout.connect(self.apply)

        bar = QFrame(); bar.setObjectName("bar"); top = QGridLayout(bar); top.setContentsMargins(16, 12, 16, 12); top.setColumnStretch(1, 1)
        self.dot, self.now, self.what = QLabel("●"), QLabel(), QLabel()
        self.now.setObjectName("title"); self.what.setObjectName("dim")
        self.players = QComboBox(); self.players.setMinimumWidth(210); self.players.setToolTip("Music player"); self.players.addItem("Player: automatic", "auto")
        self.song = QLabel(); self.song.setObjectName("dim"); self.song.setAlignment(Qt.AlignRight)
        top.addWidget(self.dot, 0, 0); top.addWidget(self.now, 0, 1); top.addWidget(self.what, 1, 1); top.addWidget(self.players, 0, 2); top.addWidget(self.song, 1, 2)
        if manager.conf["player"] != "auto":
            self.players.addItem(manager.conf["player"].split(".")[0].capitalize(), manager.conf["player"]); self.players.setCurrentIndex(1)
        self.players.activated.connect(self.later.start)

        self.alert = QFrame(); self.alert.setObjectName("bar"); self.wrong = QLabel(); self.wrong.setObjectName("warn")
        self.choose_game = QPushButton("Choose the game folder"); self.choose_game.setToolTip("The folder with eboot.bin in it. It is only read."); self.choose_game.clicked.connect(self.ask_game)
        line = QHBoxLayout(self.alert); line.setContentsMargins(16, 8, 16, 8); line.addWidget(self.wrong); line.addStretch(1); line.addWidget(self.choose_game)

        self.pick = Box(); self.pick.setMinimumWidth(220); self.pick.setMaxVisibleItems(33)
        self.pick.currentIndexChanged.connect(lambda: self.show_team(self.pick.currentData()))
        self.arena = QToolButton(); self.arena.setToolTip("The arena you play in"); self.arena.clicked.connect(lambda: self.show_team(self.manager.home or "")); self.arena.hide()
        line = QHBoxLayout(); line.setContentsMargins(4, 6, 4, 0); line.setSpacing(8); line.addWidget(self.pick); line.addWidget(self.arena); line.addStretch(1)
        self.own = QCheckBox("Own music"); self.own.setChecked(manager.faceoff.on); self.own.setToolTip("From the next start of the game. Off: the game's own music, and Faceoff's online play works")
        self.own.clicked.connect(lambda on: threading.Thread(target=manager.faceoff.set_on, args=(on,), daemon=True).start())
        self.play = QPushButton(); self.play.setObjectName("play"); self.play.clicked.connect(self.start_game)
        self.other = QToolButton(); self.other.setText("…"); self.other.setToolTip("Choose the Faceoff folder"); self.other.clicked.connect(self.ask_faceoff)
        line.addWidget(self.own); line.addWidget(self.play); line.addWidget(self.other); self.busy, self.beat = False, 0

        self.inner = QWidget(); self.grid = QGridLayout(self.inner); self.grid.setHorizontalSpacing(8); self.grid.setVerticalSpacing(6); self.grid.setContentsMargins(4, 0, 12, 8)
        self.grid.setColumnMinimumWidth(0, 170); self.grid.setColumnMinimumWidth(2, 250); self.grid.setColumnMinimumWidth(3, 98); self.grid.setColumnMinimumWidth(5, 160); self.grid.setColumnStretch(8, 1)
        area = QScrollArea(); area.setWidget(self.inner); area.setWidgetResizable(True); area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        box = QVBoxLayout(self); box.setContentsMargins(14, 14, 14, 14); box.addWidget(bar); box.addWidget(self.alert); box.addLayout(line); box.addWidget(area)
        self.area = area
        self.load()
        if manager.list_problem == UPDATED:
            self.read_game(manager.root)
        self.known_game()
        self.tick = QTimer(self, interval=500); self.tick.timeout.connect(self.refresh); self.tick.start()
        self.refresh()

    lines = 0

    def load(self):
        """What depends on the list of the game's songs: the teams, and the number of songs in each line."""
        self.songs, own = self.manager.songs, {}
        for keys in self.manager.keys.values():
            for k in keys[:-1]:
                own.setdefault(k.split(":")[1], set()).add(k.split(":")[0])
        self.teams = sorted((t for t, e in own.items() if len(e) > 1), key=team_name)      # those with a goal song and an intro: the teams of the league
        self.team = self.team if self.team in self.teams else ""
        self.pick.blockSignals(True); self.pick.clear(); self.pick.addItem("All teams", "")
        for t in self.teams:
            self.pick.addItem(team_name(t), t)
        self.pick.setCurrentIndex(max(0, self.pick.findData(self.team))); self.pick.blockSignals(False)
        self.fill(); self.mark_teams()

    def ask_game(self):
        folder = QFileDialog.getExistingDirectory(self, "The folder of NHL 27", self.manager.root if os.path.isdir(self.manager.root) else os.path.expanduser("~"))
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

    def fill(self):
        while self.grid.count():
            w = self.grid.takeAt(0).widget()
            if w:
                w.hide(); w.deleteLater()
        self.rows, line = {}, 0
        for group in GROUPS:
            events = [e[0] for e in EVENTS if e[1] == group and (not self.team or e[0] in ARENA)]
            if not events:
                continue
            head = QLabel(group.upper()); head.setObjectName("group"); self.grid.addWidget(head, line, 0, 1, 4); line += 1
            for event in events:
                key = f"{event}:{self.team}" if self.team else event
                row = self.rows[key] = Row(self, key)
                for w, col in row.widgets:
                    self.grid.addWidget(w, line, col, Qt.AlignVCenter)
                row.show(); line += 1
        for old in range(line, self.lines):
            self.grid.setRowStretch(old, 0)
        self.lines = line + 1
        self.grid.setRowStretch(line, 1)

    def show_team(self, team):
        self.pick.blockSignals(True); self.pick.setCurrentIndex(max(0, self.pick.findData(team))); self.pick.blockSignals(False)
        if self.team != self.pick.currentData():
            self.team = self.pick.currentData()
            QTimer.singleShot(0, lambda: (self.fill(), self.area.verticalScrollBar().setValue(0)))

    def mark_teams(self):
        """A dot behind the teams with settings of their own."""
        own = {k.split(":")[1] for k in self.events if ":" in k}
        for i in range(1, self.pick.count()):
            t = self.pick.itemData(i); self.pick.setItemText(i, team_name(t) + ("  •" if t in own else ""))

    def browse(self, row):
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
        self.looking = False

    def refresh(self):
        m, playing, p = self.manager, self.manager.playing, self.manager.player
        if m.songs is not self.songs:
            self.load()
        lost, link = [x + " is missing" for x in m.missing] + [x for x in [m.faceoff.problem] if x], m.faceoff
        if link.on and "not supported yet" in m.faceoff.problem:
            lost.append("without Own music it starts")
        self.play.setText("Open Faceoff" if faceoff.WINDOWS else "Start NHL 27"); self.play.setEnabled(not self.busy); self.own.setChecked(link.on)
        self.play.setToolTip("" if link.command else link.folder if link.ready else "Asks for the Faceoff folder first"); self.other.setVisible(link.ready and not link.command)
        self.wrong.setText(f"Reading the game's songs: {m.reading:.0%}" if m.reading is not None else "   ·   ".join(([m.list_problem] if m.list_problem else []) + lost))
        self.choose_game.setVisible(bool(m.list_problem) and m.reading is None); self.alert.setVisible(bool(self.wrong.text()))
        self.area.setEnabled(not m.error); self.players.setEnabled(not m.error); self.own.setEnabled(not m.error)
        self.dot.setStyleSheet(f"color: {'#ff6b6b' if m.error else '#5fd38a' if m.conn else '#5a6b80'}")
        self.now.setText(m.error or (("Silence" if playing[2] and not playing[1] else playing[1] if playing[2] else "Game music") if playing else "Game connected" if m.conn else "Waiting for the game"))
        self.what.setText(label(playing[0]) if playing else "")
        self.arena.setVisible(bool(m.home)); self.arena.setText(f"Arena: {team_name(m.home)}" if m.home else "")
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
        self.song.setText(self.song.fontMetrics().elidedText(" · ".join(x for x in (s.get("name"), s.get("title")) if x) if s else "", Qt.ElideRight, 380))
        for key, row in self.rows.items():
            text = m.problems.get(key, "")
            row.warn.setText("!" if text else ""); row.warn.setToolTip(text)

    def row_at(self, pos):
        y = self.inner.mapFrom(self, pos).y()
        return next((r for r in self.rows.values() if r.source.geometry().top() - 4 <= y <= r.source.geometry().bottom() + 4), None)

    def dragEnterEvent(self, e):
        if e.mimeData().hasUrls():
            e.acceptProposedAction()

    def dragMoveEvent(self, e):
        e.setAccepted(self.row_at(e.position().toPoint()) is not None)

    def dropEvent(self, e):
        row, urls = self.row_at(e.position().toPoint()), [u.toLocalFile() for u in e.mimeData().urls() if u.isLocalFile()]
        if row and urls:
            row.drop(urls[0])

    def closeEvent(self, e):
        if self.later.isActive():
            self.later.stop(); self.apply()
        super().closeEvent(e)


def icon():
    p = QPixmap(64, 64); p.fill(Qt.transparent); q = QPainter(p); q.setRenderHint(QPainter.Antialiasing); q.setPen(Qt.NoPen)
    q.setBrush(QColor("#3f7fd0")); q.drawRoundedRect(2, 2, 60, 60, 14, 14); q.setBrush(QColor("white"))
    for i, h in enumerate((18, 34, 26, 40, 22)):
        q.drawRoundedRect(12 + i * 9, 32 - h // 2, 5, h, 2, 2)
    q.end()
    return QIcon(p)


def make_app():
    app = QApplication.instance() or QApplication(sys.argv[:1])
    app.setApplicationName("nhl27-music-manager"); app.setDesktopFileName("nhl27-music-manager"); app.setApplicationDisplayName("Music Manager for NHL 27"); app.setStyle("Fusion"); app.setWindowIcon(icon())
    pal = QPalette(); pal.setColor(QPalette.PlaceholderText, QColor("#8d99a8")); app.setPalette(pal); here = os.path.dirname(os.path.abspath(__file__)).replace("\\", "/"); app.setStyleSheet(STYLE.replace("ARROW", here + "/arrow.png").replace("CHECK", here + "/check.png"))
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
