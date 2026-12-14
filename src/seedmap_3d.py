# SPDX-License-Identifier: GPL-3.0-or-later
"""3D view of a seed: the approximate ground around a spot, coloured by biome, with
water at sea level and markers on structures. Heights come from cubiomes, which
works them out 4 blocks at a time, so it shows the lie of the land, not single blocks.

Drawn on the CPU by libmcos-seedmap (sm_render), so it does not depend on the
computer's OpenGL driver."""

import ctypes
import math

from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QImage, QPainter, QPen
from PyQt6.QtWidgets import QSizePolicy, QWidget

import seedmap_core as core

lib = core.lib
_f = ctypes.c_float
lib.sm_heights.argtypes = [ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_uint64, ctypes.c_int,
                           ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_void_p, ctypes.c_void_p]
lib.sm_prepare_scene.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int, ctypes.c_int]
lib.sm_render.argtypes = [ctypes.c_void_p, ctypes.c_void_p, ctypes.c_int, _f, _f, _f, _f, _f, _f,
                          _f, _f, _f, _f, ctypes.c_int, ctypes.c_int, ctypes.c_void_p]

SEA = 63
CELL = 4


class View3D(QWidget):
    status = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self.setMinimumSize(400, 300)
        self.scene = None      # (heights, colours, n, x0, z0)
        self.marks = []        # (x, ground y, z, QColor, label)
        self.yaw, self.pitch, self.distance = math.radians(30), 42.0, 700.0
        self.tx = self.ty = self.tz = 0.0
        self.drag = None
        self.failed = False
        self.fast = False      # lower resolution while moving
        self.sharp = QTimer(self, singleShot=True, interval=200)
        self.sharp.timeout.connect(self._sharpen)
        self.font_small = QFont(self.font())
        self.font_small.setPixelSize(10)
        self.font_small.setBold(True)

    def set_scene(self, world, cx, cz, size, marks):
        """marks: [(x, z, colour, label)] structures and spots to mark."""
        n = size // CELL
        x0 = (int(cx) - size // 2) >> 2
        z0 = (int(cz) - size // 2) >> 2
        heights = (ctypes.c_float * (n * n))()
        colours = ctypes.create_string_buffer(n * n * 3)
        err = lib.sm_heights(world.mc, world.dim, int(world.large), core.u64(world.seed), x0, z0,
                             n, n, heights, colours)
        if err:
            self.scene = None
            self.status.emit("3D needs the Overworld or The End (the Nether has a roof).")
            self.update()
            return
        is_end = world.dim == core.END
        lib.sm_prepare_scene(heights, colours, n, int(is_end))
        self.scene = (heights, colours, n, x0 * CELL, z0 * CELL)
        ground = sorted(v for v in heights if v > -9999)
        mid = ground[len(ground) // 2] if ground else 64.0
        self.marks = []
        for x, z, colour, label in marks:
            gy = self.ground_at(x + 8, z + 8)
            if gy is not None:
                self.marks.append((x + 8, gy, z + 8, QColor(colour), label))
        self.tx, self.ty, self.tz = float(cx), max(mid, SEA), float(cz)
        self.distance = size * 0.6
        self.status.emit(f"{size} x {size} blocks around X {int(cx)}, Z {int(cz)}. "
                         "Drag to turn, right-drag or W A S D to move, scroll to zoom.")
        self.update()

    def ground_at(self, x, z):
        heights, _c, n, x0, z0 = self.scene
        i, j = int((x - x0) // CELL), int((z - z0) // CELL)
        if 0 <= i < n and 0 <= j < n and heights[j * n + i] > -9999:
            return heights[j * n + i]
        return None

    # --- camera -----------------------------------------------------------------------
    def camera(self, w, h):
        """Camera position, focal length and horizon row for a w*h picture."""
        p = math.radians(self.pitch)
        back = self.distance * math.cos(p)
        cx = self.tx - math.sin(self.yaw) * back
        cz = self.tz + math.cos(self.yaw) * back
        cy = self.ty + self.distance * math.sin(p)
        focal = w * 0.8
        # look down at the target: put it in the middle of the picture
        horizon = h / 2 - (cy - self.ty) / max(back, 1.0) * focal
        return cx, cy, cz, focal, horizon

    def project(self, x, y, z, w, h):
        cx, cy, cz, focal, horizon = self.camera(w, h)
        vx, vz = x - cx, z - cz
        fwd = vx * math.sin(self.yaw) - vz * math.cos(self.yaw)
        side = vx * math.cos(self.yaw) + vz * math.sin(self.yaw)
        if fwd < 1:
            return None
        return QPointF(w / 2 + side / fwd * focal, (cy - y) / fwd * focal + horizon)

    # --- drawing ----------------------------------------------------------------------
    def paintEvent(self, _):
        p = QPainter(self)
        W, H = self.width(), self.height()
        if not self.scene:
            p.fillRect(self.rect(), QColor("#1b1b1b"))
            return
        k = 2 if self.fast else 1
        w, h = max(1, W // k), max(1, H // k)
        heights, colours, n, x0, z0 = self.scene
        cx, cy, cz, focal, horizon = self.camera(w, h)
        buf = ctypes.create_string_buffer(w * h * 3)
        maxdist = max(1500.0, self.distance * 3 + n * CELL)
        lib.sm_render(heights, colours, n, x0, z0, CELL, cx, cy, cz, self.yaw, horizon, focal,
                      maxdist, w, h, buf)
        img = QImage(buf.raw, w, h, 3 * w, QImage.Format.Format_RGB888)
        p.drawImage(QRectF(0, 0, W, H), img)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setFont(self.font_small)
        for x, gy, z, colour, label in self.marks:
            base = self.project(x, gy, z, W, H)
            top = self.project(x, gy + 40, z, W, H)
            if base is None or top is None:
                continue
            p.setPen(QPen(QColor(0, 0, 0, 160), 3))
            p.drawLine(base, top)
            p.setPen(QPen(colour, 1.5))
            p.drawLine(base, top)
            p.setPen(QPen(QColor(0, 0, 0, 200), 1.5))
            p.setBrush(colour)
            p.drawEllipse(top, 9, 9)
            p.setPen(QColor("black") if colour.lightness() > 140 else QColor("white"))
            p.drawText(QRectF(top.x() - 9, top.y() - 9, 18, 18), Qt.AlignmentFlag.AlignCenter,
                       label)
        p.end()

    def _sharpen(self):
        self.fast = False
        self.update()

    def _changed(self):
        self.fast = True
        self.sharp.start()
        self.update()

    # --- input ------------------------------------------------------------------------
    def mousePressEvent(self, e):
        self.drag = (e.position(), e.button())
        self.setFocus()

    def mouseReleaseEvent(self, _):
        self.drag = None

    def mouseMoveEvent(self, e):
        if not self.drag:
            return
        last, button = self.drag
        d = e.position() - last
        self.drag = (e.position(), button)
        if button == Qt.MouseButton.LeftButton:
            self.yaw += math.radians(d.x() * 0.4)
            self.pitch = max(5.0, min(80.0, self.pitch + d.y() * 0.3))
        else:
            self._move(-d.x() * self.distance / 600, d.y() * self.distance / 600)
        self._changed()

    def _move(self, right, forward):
        self.tx += math.cos(self.yaw) * right + math.sin(self.yaw) * forward
        self.tz += math.sin(self.yaw) * right - math.cos(self.yaw) * forward

    def wheelEvent(self, e):
        self.distance *= 0.85 if e.angleDelta().y() > 0 else 1 / 0.85
        self.distance = max(40.0, min(4000.0, self.distance))
        self._changed()

    def keyPressEvent(self, e):
        step = self.distance / 20
        k = e.key()
        moves = {Qt.Key.Key_W: (0, step), Qt.Key.Key_S: (0, -step), Qt.Key.Key_A: (-step, 0),
                 Qt.Key.Key_D: (step, 0), Qt.Key.Key_Up: (0, step), Qt.Key.Key_Down: (0, -step),
                 Qt.Key.Key_Left: (-step, 0), Qt.Key.Key_Right: (step, 0)}
        if k in moves:
            self._move(*moves[k])
        elif k == Qt.Key.Key_Q:
            self.yaw -= math.radians(5)
        elif k == Qt.Key.Key_E:
            self.yaw += math.radians(5)
        else:
            return super().keyPressEvent(e)
        self._changed()
