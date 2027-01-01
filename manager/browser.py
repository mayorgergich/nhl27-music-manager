"""The songs of one line, the game's or the player's own, each with a switch and a way to listen to it."""
import os, threading
from PySide6.QtCore import QObject, Qt, QTimer, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QAbstractItemView, QDialog, QHBoxLayout, QHeaderView, QLabel, QLineEdit, QPushButton, QToolButton, QTreeWidget, QTreeWidgetItem, QVBoxLayout
from events import label
from sources import FRAME, GameDeck, RATE, Deck, find_tracks, title_and_artist
from speakers import Speakers

PLACE, SECONDS = Qt.UserRole, Qt.UserRole + 1


def clock(s):
    return f"{int(round(s)) // 60}:{int(round(s)) % 60:02d}" if s else ""


class Listen(QObject):
    """Plays one song on the computer's own speakers."""
    ended = Signal()

    def __init__(self, parent):
        super().__init__(parent)
        self.sink, self.process, self.data, self.whole = None, None, bytearray(), False
        self.timer = QTimer(self, interval=50); self.timer.timeout.connect(self.push)

    device = Speakers

    def play(self, process):
        self.stop()
        self.process, self.data, self.whole = process, bytearray(), False
        threading.Thread(target=self.fetch, args=(process, self.data), daemon=True).start()
        try:
            self.sink = self.device().start(); self.timer.start()
        except OSError:                         # no speakers
            self.stop(); self.ended.emit()

    def fetch(self, process, data):             # not in the window's thread: the first sound can take a moment
        try:
            while part := process.stdout.read(RATE):
                data += part
        except (OSError, ValueError):
            pass
        if process is self.process:
            self.whole = True

    def push(self):
        n = min(self.sink.bytesFree(), len(self.data)) // FRAME * FRAME
        if n:
            self.sink.write(bytes(self.data[:n])); del self.data[:n]
        elif self.whole and not self.data and self.sink.bytesFree() >= self.sink.bufferSize():
            self.stop(); self.ended.emit()

    def stop(self):
        self.timer.stop()
        process, self.process = self.process, None
        if process:
            process.kill(); process.wait()
        if self.sink:
            self.sink.stop(); self.sink = None


class Songs(QDialog):
    def __init__(self, win, key, path=""):
        """path: the folder or list of files that plays there; its tracks come first"""
        super().__init__(win)
        self.win, self.key, self.path, self.playing, self.filling = win, key, path, None, False
        self.setWindowTitle(label(key.split(":")[0]) + ": all teams" if not path and win.manager.shared(key) else label(key)); self.resize(720, 680)
        self.search = QLineEdit(); self.search.setPlaceholderText("Search"); self.search.setClearButtonEnabled(True); self.search.textChanged.connect(self.filter)
        self.mine, self.game = QToolButton(), QToolButton()
        for b, text, on in ((self.mine, "My files", bool(path)), (self.game, "Game", not path)):
            b.setText(text); b.setCheckable(True); b.setChecked(on); b.setAutoExclusive(True); b.setVisible(bool(path)); b.toggled.connect(lambda on: on and self.fill())
        self.count = QLabel(); self.count.setObjectName("dim")
        self.on, self.off = QPushButton("All on"), QPushButton("All off")
        self.on.clicked.connect(lambda: self.switch(True)); self.off.clicked.connect(lambda: self.switch(False))
        for b in (self.on, self.off):
            b.setAutoDefault(False)
        self.list = QTreeWidget(); self.list.setColumnCount(4); self.list.setHeaderHidden(True); self.list.setRootIsDecorated(False); self.list.setUniformRowHeights(True)
        self.list.setSelectionMode(QAbstractItemView.SingleSelection); self.list.setEditTriggers(QAbstractItemView.NoEditTriggers)
        h = self.list.header(); h.setStretchLastSection(False)
        for col, how, wide in ((0, QHeaderView.Fixed, 42), (1, QHeaderView.Stretch, 0), (2, QHeaderView.Fixed, 230), (3, QHeaderView.Fixed, 64)):
            h.setSectionResizeMode(col, how); wide and self.list.setColumnWidth(col, wide)
        self.list.itemChanged.connect(self.changed); self.list.itemClicked.connect(lambda i, col: col == 0 and self.hear(i)); self.list.itemDoubleClicked.connect(lambda i, col: col and self.hear(i))
        self.listen = Listen(self); self.listen.ended.connect(lambda: self.mark(None))
        top = QHBoxLayout(); top.addWidget(self.mine); top.addWidget(self.game); top.addWidget(self.search, 1)
        end = QHBoxLayout(); end.addWidget(self.count); end.addStretch(1); end.addWidget(self.on); end.addWidget(self.off)
        box = QVBoxLayout(self); box.setContentsMargins(14, 14, 14, 14); box.addLayout(top); box.addWidget(self.list, 1); box.addLayout(end)
        self.fill()

    def songs(self):
        """[(place or path, title, artist, seconds)]"""
        m = self.win.manager
        if self.mine.isChecked():
            out = []
            for t in find_tracks(m.at(self.path)):
                info = m.library.info(t)
                if info:
                    out.append((t, *title_and_artist(info), info.get("seconds", 0)))
            return out
        out = []
        for s in m.in_game(self.key):
            title, _, artist = m.title(s).partition(" - ")
            out.append((s["places"][0], title, artist, s["seconds"]))
        return out

    def fill(self):
        self.stop(); self.filling = True; self.list.clear()
        items = []
        for place, title, artist, seconds in self.songs():
            i = QTreeWidgetItem(["▶", title, artist, clock(seconds)]); i.setData(0, PLACE, place); i.setFlags(i.flags() | Qt.ItemIsUserCheckable)
            i.setCheckState(1, Qt.Unchecked if place in self.win.off else Qt.Checked); i.setTextAlignment(3, Qt.AlignRight | Qt.AlignVCenter); i.setTextAlignment(0, Qt.AlignCenter)
            i.setToolTip(0, "Listen"); i.setToolTip(1, title); i.setToolTip(2, artist)
            self.dim(i); items.append(i)
        self.list.addTopLevelItems(items); self.list.setColumnHidden(2, not any(i.text(2) for i in items))
        self.filling = False; self.filter(); self.show_count()

    def items(self):
        return [self.list.topLevelItem(i) for i in range(self.list.topLevelItemCount())]

    def filter(self):
        words = self.search.text().casefold().split()
        for i in self.items():
            text = f"{i.text(1)} {i.text(2)}".casefold()
            i.setHidden(not all(w in text for w in words))

    def dim(self, i):
        on = i.checkState(1) == Qt.Checked
        for col in (1, 2, 3):
            i.setForeground(col, QColor("#7f92a6" if not on else "#eef4fa" if col == 1 else "#a9bacb"))

    def changed(self, i, col):
        if self.filling or col != 1:
            return
        place = i.data(0, PLACE)
        (self.win.off.discard if i.checkState(1) == Qt.Checked else self.win.off.add)(place)
        self.filling = True; self.dim(i); self.filling = False
        self.done_changing()

    def switch(self, on):
        """All songs that are shown."""
        self.filling = True
        for i in self.items():
            if not i.isHidden():
                i.setCheckState(1, Qt.Checked if on else Qt.Unchecked); self.dim(i)
                (self.win.off.discard if on else self.win.off.add)(i.data(0, PLACE))
        self.filling = False
        self.done_changing()

    def done_changing(self):
        self.show_count()
        for row in self.win.rows.values():
            row.draw()
        self.win.later.start()

    def show_count(self):
        on = [i.checkState(1) == Qt.Checked for i in self.items()]
        self.count.setText(f"{sum(on)} of {len(on)} on")

    def hear(self, i):
        if i is self.playing:
            return self.stop()
        m, place = self.win.manager, i.data(0, PLACE)
        deck = Deck(m.library, [place]) if self.mine.isChecked() else GameDeck(m.root, {s["places"][0]: s for s in m.songs if s["places"][0] == place})
        got = deck.begin(place)
        self.stop()
        if got:
            self.listen.play(got[0]); self.mark(i)

    def mark(self, i):
        self.filling = True
        if self.playing:
            self.playing.setText(0, "▶")
        if i:
            i.setText(0, "■")
        self.playing, self.filling = i, False

    def stop(self):
        self.listen.stop(); self.mark(None)

    def done(self, r):
        self.stop(); super().done(r)
