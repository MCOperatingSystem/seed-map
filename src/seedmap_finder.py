# SPDX-License-Identifier: GPL-3.0-or-later
"""Seed finder: describe one spot (in this biome, that biome within 300 blocks, spawn
within 500, a stronghold right below...) and look through seeds for one that has it."""

import ctypes
import json
import os
import random
import threading
import time

from PyQt6.QtCore import QObject, QSettings, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QGuiApplication
from PyQt6.QtWidgets import (
    QAbstractItemView, QCheckBox, QComboBox, QFormLayout, QGroupBox, QHBoxLayout,
    QHeaderView, QLabel, QLineEdit, QMenu, QPushButton, QSpinBox, QTableWidget,
    QTableWidgetItem, QVBoxLayout, QWidget,
)

import seedmap_core as core

COND_BIOME, COND_STRUCTURE, COND_SPAWN, COND_SLIME = 1, 2, 3, 4
STRONGHOLD = -2
KINDS = [("Biome", COND_BIOME), ("Structure", COND_STRUCTURE), ("World spawn", COND_SPAWN),
         ("Slime chunk", COND_SLIME)]
BATCH = 16


class Cond(ctypes.Structure):
    _fields_ = [("kind", ctypes.c_int), ("id", ctypes.c_int), ("dist", ctypes.c_int),
                ("count", ctypes.c_int)]


core.lib.sm_search.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_void_p,
                               ctypes.c_int, ctypes.c_int, ctypes.c_int,
                               ctypes.POINTER(ctypes.c_uint64), ctypes.c_int, ctypes.c_void_p,
                               ctypes.c_void_p, ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p,
                               ctypes.c_void_p]
core.lib.sm_biome_ids.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_void_p, ctypes.c_int]


def biomes(mc, dim):
    buf = (ctypes.c_int * 256)()
    n = core.lib.sm_biome_ids(mc, dim, buf, 256)
    out = [(core.biome_name(mc, buf[i]), buf[i]) for i in range(n)]
    return sorted(out)


def structures(mc, dim):
    out = []
    if dim == core.OVERWORLD:
        out.append(("Stronghold", STRONGHOLD))
    for stype, name, _l, _c, sdim, _z in core.STRUCTURES:
        if sdim == dim and core.structure_in_version(stype, mc):
            out.append((name, stype))
    return out


class Search(QObject):
    found = pyqtSignal(object, int, int, int, int)  # seed, spot x, z, spawn x, z
    progress = pyqtSignal(int)                       # seeds tried so far
    done = pyqtSignal(str)

    def __init__(self, mc, large, dim, conds, area, mode, start, limit, threads):
        super().__init__()
        self.args = (mc, large, dim)
        self.conds = (Cond * len(conds))(*[Cond(*c) for c in conds])
        self.n = len(conds)
        self.area, self.mode, self.start, self.limit = area, mode, start, limit
        self.threads = threads
        self.stop_flag = threading.Event()
        self.cstop = ctypes.c_int(0)            # read by the C search, even mid-seed
        nw = threads if mode != "one" else 1
        self.done_n = (ctypes.c_int * nw)()      # seeds checked, per worker
        self.part = (ctypes.c_int * nw)()        # thousandths of the current seed's area
        self.matches = 0
        self.lock = threading.Lock()
        self.next_seq = start

    @property
    def tried(self):
        return sum(self.done_n)

    def current_part(self):
        """How far (0..1) the workers are, on average, through the seeds they are on."""
        return sum(self.part) / (1000.0 * len(self.part))

    def run(self):
        self.workers = [threading.Thread(target=self._work, args=(i,), daemon=True)
                        for i in range(len(self.done_n))]
        for w in self.workers:
            w.start()
        threading.Thread(target=self._watch, daemon=True).start()

    def stop(self):
        self.stop_flag.set()
        self.cstop.value = 1

    def _watch(self):
        for w in self.workers:
            w.join()
        try:
            self._report()
        except RuntimeError:  # the window was closed
            pass

    def _report(self):
        self.progress.emit(self.tried)
        if self.mode == "one":
            msg = "This seed has that spot." if self.matches else "This seed has no such spot in the area."
        elif self.stop_flag.is_set() and self.matches < self.limit:
            msg = "Stopped."
        else:
            msg = "Done."
        self.done.emit(msg)

    def _work(self, i):
        mc, large, dim = self.args
        seeds = (ctypes.c_uint64 * BATCH)()
        info = (ctypes.c_int * (4 * BATCH))()
        state = ctypes.c_uint64(random.getrandbits(64))
        rand = 1
        while not self.stop_flag.is_set():
            if self.mode == "one":
                state.value, tries, rand = core.u64(self.start), 1, 0
                self.stop_flag.set()
            elif self.mode == "count":
                with self.lock:
                    state.value = core.u64(self.next_seq)
                    self.next_seq += BATCH
                tries, rand = BATCH, 0
            else:
                tries = BATCH
            n = core.lib.sm_search(mc, int(large), dim, self.conds, self.n, self.area, rand,
                                   ctypes.byref(state), tries, seeds, info, BATCH,
                                   ctypes.byref(self.cstop),
                                   ctypes.byref(self.done_n, 4 * i), ctypes.byref(self.part, 4 * i))
            with self.lock:
                for k in range(n):
                    if self.matches >= self.limit:
                        break
                    self.matches += 1
                    s = seeds[k]
                    s = s - (1 << 64) if s >= 1 << 63 else s
                    self.found.emit(s, info[4 * k], info[4 * k + 1], info[4 * k + 2],
                                    info[4 * k + 3])
                if self.matches >= self.limit:
                    self.stop()
            try:
                self.progress.emit(self.tried)
            except RuntimeError:  # the window was closed
                return


class CondRow(QWidget):
    removed = pyqtSignal(object)
    changed = pyqtSignal()

    def __init__(self, finder, kind=COND_BIOME, ident=None, dist=0, count=1):
        super().__init__()
        self.finder = finder
        lay = QHBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        self.kind = QComboBox()
        for label, k in KINDS:
            self.kind.addItem(label, k)
        self.what = QComboBox()
        self.what.setMinimumWidth(170)
        self.count = QSpinBox()
        self.count.setRange(1, 20)
        self.count.setPrefix("at least ")
        self.count.setValue(count)
        self.dist = QSpinBox()
        self.dist.setRange(0, 30000)
        self.dist.setSingleStep(50)
        self.dist.setValue(dist)
        self.dist.setPrefix("within ")
        self.dist.setSuffix(" blocks")
        self.dist.setToolTip("0 means right at the spot (or right below it).")
        rm = QPushButton("Remove")
        rm.clicked.connect(lambda: self.removed.emit(self))
        for w in (self.kind, self.what, self.count, self.dist):
            lay.addWidget(w)
        lay.addWidget(rm)
        lay.addStretch(1)
        self.kind.setCurrentIndex([k for _, k in KINDS].index(kind))
        self.kind.currentIndexChanged.connect(self.refresh)
        self.what.currentIndexChanged.connect(self.changed)
        self.dist.valueChanged.connect(self.changed)
        self.count.valueChanged.connect(self.changed)
        self.refresh(want=ident)

    def refresh(self, *_, want=None):
        k = self.kind.currentData()
        keep = want if want is not None else self.what.currentData()
        self.what.blockSignals(True)
        self.what.clear()
        mc, dim = self.finder.mc(), self.finder.dim()
        items = biomes(mc, dim) if k == COND_BIOME else structures(mc, dim) if k == COND_STRUCTURE else []
        for name, ident in items:
            self.what.addItem(name, ident)
        i = self.what.findData(keep)
        if i >= 0:
            self.what.setCurrentIndex(i)
        self.what.blockSignals(False)
        self.what.setVisible(bool(items))
        self.count.setVisible(k == COND_STRUCTURE)
        self.changed.emit()

    def value(self):
        k = self.kind.currentData()
        ident = self.what.currentData() if k in (COND_BIOME, COND_STRUCTURE) else 0
        return (k, int(ident or 0), self.dist.value(), self.count.value())

    def describe(self):
        k, ident, dist, count = self.value()
        where = "at the spot" if dist == 0 else f"within {dist} blocks"
        if k == COND_BIOME:
            return f"{self.what.currentText()} {where}"
        if k == COND_STRUCTURE:
            many = f"{count} x " if count > 1 else ""
            return f"{many}{self.what.currentText()} {where}"
        if k == COND_SPAWN:
            return f"World spawn {where}"
        return f"Slime chunk {where}"


class Finder(QWidget):
    open_seed = pyqtSignal(object, int, int)  # seed, spot x, z (opens the map there)

    def __init__(self):
        super().__init__()
        self.version_box = QComboBox()
        for label, mc in core.versions():
            self.version_box.addItem(label, mc)
        self.large_box = QCheckBox("Large biomes")
        self.settings = QSettings("MCOS", "seed-map")
        self.search = None
        self.started = 0.0
        lay = QVBoxLayout(self)

        intro = QLabel("Describe one spot in the world, then look for seeds that have it. "
                       "Distances are across the ground (height does not count). "
                       "Example: in Mushroom Fields, Jungle within 300 blocks, world spawn within "
                       "500, a stronghold within 0 (right below).")
        intro.setWordWrap(True)
        lay.addWidget(intro)

        box = QGroupBox("The spot")
        self.rows_lay = QVBoxLayout(box)
        self.rows = []
        add = QPushButton("Add a condition")
        add.clicked.connect(lambda: self.add_row())
        self.rows_lay.addWidget(add)
        self.warning = QLabel()
        self.warning.setWordWrap(True)
        self.warning.setStyleSheet("color: #d9822b;")
        self.rows_lay.addWidget(self.warning)
        lay.addWidget(box)

        box = QGroupBox("Search")
        form = QFormLayout(box)
        form.addRow("Version", self.version_box)
        form.addRow("", self.large_box)
        self.dim_box = QComboBox()
        for label, d in core.DIMENSIONS:
            self.dim_box.addItem(label, d)
        self.dim_box.currentIndexChanged.connect(self.refresh_rows)
        form.addRow("Spot is in", self.dim_box)
        self.area = QSpinBox()
        self.area.setRange(100, 30000)
        self.area.setSingleStep(500)
        self.area.setValue(3000)
        self.area.setSuffix(" blocks of 0, 0")
        self.area.setPrefix("within ")
        self.area.setToolTip("Where the spot may be, unless a World spawn condition says it.")
        form.addRow("Look", self.area)
        self.mode = QComboBox()
        self.mode.addItem("Random seeds", "random")
        self.mode.addItem("Seeds counting up from…", "count")
        self.mode.addItem("Only this seed (where is the spot?)", "one")
        self.start_seed = QLineEdit("0")
        self.mode.currentIndexChanged.connect(
            lambda: self.start_seed.setEnabled(self.mode.currentData() != "random"))
        self.start_seed.setEnabled(False)
        row = QHBoxLayout()
        row.addWidget(self.mode, 1)
        row.addWidget(self.start_seed, 1)
        form.addRow("Seeds", row)
        self.limit = QSpinBox()
        self.limit.setRange(1, 1000)
        self.limit.setValue(20)
        self.limit.setSuffix(" seeds")
        form.addRow("Stop after", self.limit)
        self.threads = QSpinBox()
        cpus = os.cpu_count() or 2
        self.threads.setRange(1, cpus)
        self.threads.setValue(max(1, cpus - 1))
        form.addRow("CPU threads", self.threads)
        lay.addWidget(box)

        row = QHBoxLayout()
        self.go = QPushButton("Find seeds")
        self.go.setDefault(True)
        self.go.clicked.connect(self.toggle)
        row.addWidget(self.go)
        self.state = QLabel("")
        row.addWidget(self.state, 1)
        lay.addLayout(row)

        self.table = QTableWidget(0, 4)
        self.table.setHorizontalHeaderLabels(["Seed", "Spot (X, Z)", "World spawn", "Version"])
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.cellDoubleClicked.connect(self.open_row)
        self.table.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.table.customContextMenuRequested.connect(self.row_menu)
        lay.addWidget(self.table, 1)
        hint = QLabel("Double-click a seed to see it on the map.")
        hint.setStyleSheet("color: gray;")
        lay.addWidget(hint)

        self.timer = QTimer(self, interval=500)
        self.timer.timeout.connect(self.show_speed)
        self.load()
        self.version_box.currentIndexChanged.connect(self.refresh_rows)

    # --- conditions -------------------------------------------------------------------
    def mc(self):
        return self.version_box.currentData()

    def dim(self):
        return self.dim_box.currentData()

    def add_row(self, kind=COND_BIOME, ident=None, dist=0, count=1):
        r = CondRow(self, kind, ident, dist, count)
        r.removed.connect(self.remove_row)
        r.changed.connect(self.check)
        self.rows.append(r)
        self.rows_lay.insertWidget(len(self.rows) - 1, r)
        self.check()

    def remove_row(self, r):
        self.rows.remove(r)
        r.setParent(None)
        r.deleteLater()
        self.check()

    def refresh_rows(self):
        for r in self.rows:
            r.refresh()
        self.check()

    def conds(self):
        return [r.value() for r in self.rows]

    def check(self):
        """Explains conditions that can never all be met."""
        msgs = []
        conds = self.conds()
        spawn = [c[2] for c in conds if c[0] == COND_SPAWN]
        sh = [c[2] for c in conds if c[0] == COND_STRUCTURE and c[1] == STRONGHOLD]
        if spawn and sh and self.mc() >= core.lib.sm_version(b"1.9"):
            if min(spawn) + min(sh) < 1000:
                msgs.append("Strongholds are never closer than about 1,280 blocks to 0, 0 and the "
                            "world spawn is always close to 0, 0, so a spot this near to both "
                            "almost never exists. Try a bigger spawn distance (about 1,500).")
        if spawn and self.dim() != core.OVERWORLD:
            msgs.append("The world spawn is in the Overworld: pick the Overworld for the spot.")
        biomes_at = {c[1] for c in conds if c[0] == COND_BIOME and c[2] == 0}
        if len(biomes_at) > 1:
            msgs.append("The spot can only be in one biome at a time (two biomes 'within 0').")
        if not conds:
            msgs.append("Add at least one condition.")
        self.warning.setText("\n".join(msgs))
        self.warning.setVisible(bool(msgs))
        return not msgs or msgs == [msgs[0]] and "almost never" in msgs[0]

    # --- search -----------------------------------------------------------------------
    def toggle(self):
        if self.search:
            self.search.stop()
            self.go.setEnabled(False)
            self.go.setText("Stopping…")
            return
        if not self.check():
            return
        mode = self.mode.currentData()
        start = 0
        if mode != "random":
            start = core.parse_seed(self.start_seed.text() or "0")
            self.start_seed.setText(str(start))
        self.save()
        self.table.setRowCount(0)
        self.search = Search(self.mc(), self.large_box.isChecked(), self.dim(), self.conds(),
                             self.area.value(), mode, start, self.limit.value(),
                             self.threads.value())
        self.search.found.connect(self.add_result)
        self.search.done.connect(self.finished)
        self.started = time.time()
        self.go.setText("Stop")
        self.timer.start()
        self.search.run()

    def show_speed(self):
        if not self.search:
            return
        dt = max(0.001, time.time() - self.started)
        t = self.search.tried
        rate = t / dt
        speed = f"{rate:,.0f} a second" if rate >= 1 else \
            f"about {self.search.current_part():.0%} through the current seeds"
        self.state.setText(f"{t:,} seeds tried, {speed}, {self.table.rowCount()} found")

    def finished(self, msg):
        self.show_speed()
        self.timer.stop()
        self.state.setText(self.state.text() + ". " + msg)
        self.search = None
        self.go.setText("Find seeds")
        self.go.setEnabled(True)

    def add_result(self, seed, x, z, sx, sz):
        r = self.table.rowCount()
        self.table.insertRow(r)
        items = [str(seed), f"{x}, {z}", f"{sx}, {sz}", self.version_box.currentText()]
        for c, text in enumerate(items):
            it = QTableWidgetItem(text)
            it.setData(Qt.ItemDataRole.UserRole, (seed, x, z))
            self.table.setItem(r, c, it)

    def open_row(self, r, _c=0):
        seed, x, z = self.table.item(r, 0).data(Qt.ItemDataRole.UserRole)
        self.open_seed.emit(seed, x, z)

    def row_menu(self, pos):
        it = self.table.itemAt(pos)
        if not it:
            return
        seed, x, z = it.data(Qt.ItemDataRole.UserRole)
        clip = QGuiApplication.clipboard()
        m = QMenu(self)
        m.addAction("Show on the map", lambda: self.open_seed.emit(seed, x, z))
        m.addAction("Copy seed", lambda: clip.setText(str(seed)))
        m.addAction("Copy teleport command to the spot", lambda: clip.setText(f"/tp @s {x} ~ {z}"))
        m.exec(self.table.viewport().mapToGlobal(pos))

    # --- settings ---------------------------------------------------------------------
    def save(self):
        s = self.settings
        s.setValue("finder/conds", json.dumps(self.conds()))
        s.setValue("finder/dim", self.dim_box.currentIndex())
        s.setValue("finder/version", self.version_box.currentIndex())
        s.setValue("finder/large", self.large_box.isChecked())
        s.setValue("finder/area", self.area.value())
        s.setValue("finder/limit", self.limit.value())

    def load(self):
        s = self.settings
        self.version_box.setCurrentIndex(int(s.value("finder/version", 0)))
        self.large_box.setChecked(s.value("finder/large", False, bool))
        self.dim_box.setCurrentIndex(int(s.value("finder/dim", 0)))
        self.area.setValue(int(s.value("finder/area", 3000)))
        self.limit.setValue(int(s.value("finder/limit", 20)))
        try:
            conds = json.loads(s.value("finder/conds", "") or "null")
        except ValueError:
            conds = None
        if conds is None:  # an example to start from
            conds = [(COND_BIOME, 14, 0, 1), (COND_BIOME, 21, 300, 1), (COND_SPAWN, 0, 2000, 1),
                     (COND_STRUCTURE, STRONGHOLD, 0, 1)]
        for c in conds:
            self.add_row(*c)
