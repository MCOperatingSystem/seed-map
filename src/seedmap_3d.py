# SPDX-License-Identifier: GPL-3.0-or-later
"""3D view of a seed: the approximate ground around a spot, coloured by biome, with
water at sea level and pillars on structures. Heights come from cubiomes, which
works them out 4 blocks at a time, so it shows the lie of the land, not single blocks."""

import ctypes
import math
import os
import sys

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QColor, QGuiApplication
from PyQt6.QtOpenGLWidgets import QOpenGLWidget


def _match_qt_gl():
    """PyOpenGL has to talk to the same kind of OpenGL context as Qt (GLX on X11, EGL
    on Wayland). Left alone it guesses from XDG_SESSION_TYPE, which is wrong when Qt
    runs on XWayland or uses EGL on X11, and then every GL call fails."""
    if os.environ.get("PYOPENGL_PLATFORM"):
        return
    name = QGuiApplication.platformName() if QGuiApplication.instance() else ""
    if (name.startswith("wayland") or name.startswith("eglfs")
            or os.environ.get("QT_XCB_GL_INTEGRATION") == "xcb_egl"):
        os.environ["PYOPENGL_PLATFORM"] = "egl"
    elif name == "xcb":
        os.environ["PYOPENGL_PLATFORM"] = "glx"


_match_qt_gl()
import numpy as np  # noqa: E402
from OpenGL import GL  # noqa: E402

import seedmap_core as core  # noqa: E402

SEA = 63


def terrain(world, cx, cz, size):
    """(heights[h][w] float32, rgb[h][w][3] uint8) for size*size blocks around cx, cz."""
    n = size // 4
    x0, z0 = (int(cx) - size // 2) >> 2, (int(cz) - size // 2) >> 2
    ys = (ctypes.c_float * (n * n))()
    rgb = ctypes.create_string_buffer(n * n * 3)
    err = core.lib.sm_heights(world.mc, world.dim, int(world.large), core.u64(world.seed),
                              x0, z0, n, n, ys, rgb)
    if err:
        return None
    h = np.frombuffer(ys, dtype=np.float32).reshape(n, n).copy()
    c = np.frombuffer(rgb.raw, dtype=np.uint8).reshape(n, n, 3).copy()
    return h, c, x0 * 4, z0 * 4


class View3D(QOpenGLWidget):
    status = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.mesh = None
        self.water = None
        self.pillars = []
        self.yaw, self.pitch, self.distance = 45.0, 35.0, 700.0
        self.target = np.array([0.0, 70.0, 0.0])
        self.drag = None
        self.vscale = 1.0
        self.failed = False

    def set_scene(self, world, cx, cz, size, marks):
        """marks: [(x, z, colour)] structures and spots to stand pillars on."""
        data = terrain(world, cx, cz, size)
        if data is None:
            self.mesh = None
            self.status.emit("3D needs the Overworld or The End (the Nether has a roof).")
            self.update()
            return
        h, rgb, x0, z0 = data
        n = h.shape[0]
        is_end = world.dim == core.END
        if is_end:
            h = np.where(h <= 0, np.nan, h)
        xs = x0 + np.arange(n) * 4 + 2
        zs = z0 + np.arange(n) * 4 + 2
        gx, gz = np.meshgrid(xs, zs)
        hh = np.nan_to_num(h, nan=0.0)
        # light from the north-west, from the slope of the ground
        dx = np.gradient(hh, axis=1) / 4.0
        dz = np.gradient(hh, axis=0) / 4.0
        nrm = np.stack([-dx, np.ones_like(hh), -dz], axis=-1)
        nrm /= np.linalg.norm(nrm, axis=-1, keepdims=True)
        light = np.array([-0.5, 0.8, -0.35])
        light /= np.linalg.norm(light)
        shade = np.clip(nrm @ light, 0.25, 1.0) * 0.85 + 0.15
        col = (rgb.astype(np.float32) / 255.0) * shade[..., None]
        verts = np.stack([gx, hh, gz], axis=-1).astype(np.float32).reshape(-1, 3)
        cols = col.astype(np.float32).reshape(-1, 3)
        idx = np.arange(n * n, dtype=np.uint32).reshape(n, n)
        a, b, c, d = idx[:-1, :-1], idx[:-1, 1:], idx[1:, :-1], idx[1:, 1:]
        tris = np.stack([a, c, b, b, c, d], axis=-1).reshape(-1, 3)
        if is_end:
            valid = ~np.isnan(h).reshape(-1)
            tris = tris[valid[tris].all(axis=1)]
        self.mesh = (verts, cols, tris.astype(np.uint32).reshape(-1))
        if is_end:
            self.water = None
        else:
            w0, w1 = float(xs[0]), float(xs[-1])
            v0, v1 = float(zs[0]), float(zs[-1])
            self.water = np.array([[w0, SEA, v0], [w1, SEA, v0], [w1, SEA, v1], [w0, SEA, v1]],
                                  dtype=np.float32)
        self.pillars = []
        for x, z, colour in marks:
            i = int((z - z0) // 4)
            j = int((x - x0) // 4)
            if 0 <= i < n and 0 <= j < n:
                base = float(hh[i, j])
                if is_end and base <= 0:
                    continue
                self.pillars.append((x, z, max(base, SEA if not is_end else base), QColor(colour)))
        mid = float(np.nanmedian(h)) if not np.all(np.isnan(h)) else 64.0
        self.target = np.array([float(cx), max(mid, SEA), float(cz)])
        self.distance = size * 0.75
        self.status.emit(f"{size} x {size} blocks around X {int(cx)}, Z {int(cz)}. "
                         "Drag to turn, right-drag to move, scroll to zoom, W A S D to move.")
        self.update()

    # --- GL ---------------------------------------------------------------------------
    def _safe(self, fn, *args):
        """An error in a GL call must not close the app (PyQt aborts on it)."""
        if self.failed:
            return
        try:
            fn(*args)
        except Exception as e:
            self.failed = True
            print("Seed Map 3D:", repr(e), file=sys.stderr)
            self.status.emit(f"3D can't draw on this computer: {e}")

    def initializeGL(self):
        self._safe(self._init)

    def resizeGL(self, w, h):
        self._safe(GL.glViewport, 0, 0, w, h)

    def paintGL(self):
        self._safe(self._paint)

    def _init(self):
        GL.glClearColor(0.53, 0.72, 0.95, 1.0)
        GL.glEnable(GL.GL_DEPTH_TEST)

    def _projection(self):
        w, h = max(1, self.width()), max(1, self.height())
        near, far = 2.0, 20000.0
        f = 1.0 / math.tan(math.radians(60) / 2)
        a = w / h
        return np.array([[f / a, 0, 0, 0], [0, f, 0, 0],
                         [0, 0, (far + near) / (near - far), 2 * far * near / (near - far)],
                         [0, 0, -1, 0]], dtype=np.float64)

    def _eye(self):
        yaw, pitch = math.radians(self.yaw), math.radians(self.pitch)
        off = np.array([math.cos(pitch) * math.sin(yaw), math.sin(pitch),
                        math.cos(pitch) * math.cos(yaw)]) * self.distance
        return self.target + off

    def _view(self):
        eye = self._eye()
        fwd = self.target - eye
        fwd /= np.linalg.norm(fwd)
        right = np.cross(fwd, [0, 1, 0])
        right /= np.linalg.norm(right)
        up = np.cross(right, fwd)
        m = np.identity(4)
        m[0, :3], m[1, :3], m[2, :3] = right, up, -fwd
        m[:3, 3] = -m[:3, :3] @ eye
        return m

    def _paint(self):
        GL.glClear(GL.GL_COLOR_BUFFER_BIT | GL.GL_DEPTH_BUFFER_BIT)
        if self.mesh is None:
            return
        GL.glMatrixMode(GL.GL_PROJECTION)
        GL.glLoadMatrixd(self._projection().T.flatten())
        GL.glMatrixMode(GL.GL_MODELVIEW)
        GL.glLoadMatrixd(self._view().T.flatten())
        GL.glPushMatrix()
        GL.glScaled(1.0, self.vscale, 1.0)
        verts, cols, tris = self.mesh
        if not len(tris):
            return
        GL.glEnableClientState(GL.GL_VERTEX_ARRAY)
        GL.glEnableClientState(GL.GL_COLOR_ARRAY)
        GL.glVertexPointer(3, GL.GL_FLOAT, 0, verts)
        GL.glColorPointer(3, GL.GL_FLOAT, 0, cols)
        GL.glDrawElements(GL.GL_TRIANGLES, len(tris), GL.GL_UNSIGNED_INT, tris)
        GL.glDisableClientState(GL.GL_COLOR_ARRAY)
        GL.glDisableClientState(GL.GL_VERTEX_ARRAY)
        for x, z, base, colour in self.pillars:
            self._pillar(x, z, base, colour)
        if self.water is not None:
            GL.glEnable(GL.GL_BLEND)
            GL.glBlendFunc(GL.GL_SRC_ALPHA, GL.GL_ONE_MINUS_SRC_ALPHA)
            GL.glDepthMask(GL.GL_FALSE)
            GL.glColor4f(0.15, 0.35, 0.85, 0.55)
            GL.glBegin(GL.GL_QUADS)
            for v in self.water:
                GL.glVertex3f(*v)
            GL.glEnd()
            GL.glDepthMask(GL.GL_TRUE)
            GL.glDisable(GL.GL_BLEND)
        GL.glPopMatrix()

    def _pillar(self, x, z, base, colour):
        r, top = 5.0, base + 60.0
        cx, cz = x + 8.0, z + 8.0
        sides = [((-r, -r), (r, -r), 0.9), ((r, -r), (r, r), 0.7), ((r, r), (-r, r), 0.55),
                 ((-r, r), (-r, -r), 0.75)]
        GL.glBegin(GL.GL_QUADS)
        for (ax, az), (bx, bz), k in sides:
            GL.glColor3f(colour.redF() * k, colour.greenF() * k, colour.blueF() * k)
            GL.glVertex3f(cx + ax, base, cz + az)
            GL.glVertex3f(cx + bx, base, cz + bz)
            GL.glVertex3f(cx + bx, top, cz + bz)
            GL.glVertex3f(cx + ax, top, cz + az)
        GL.glColor3f(colour.redF(), colour.greenF(), colour.blueF())
        for ax, az in ((-r, -r), (r, -r), (r, r), (-r, r)):
            GL.glVertex3f(cx + ax, top, cz + az)
        GL.glEnd()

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
            self.yaw -= d.x() * 0.4
            self.pitch = max(5.0, min(89.0, self.pitch + d.y() * 0.3))
        else:
            self._move(-d.x() * self.distance / 600, -d.y() * self.distance / 600)
        self.update()

    def _move(self, right, forward):
        yaw = math.radians(self.yaw)
        fx, fz = -math.sin(yaw), -math.cos(yaw)
        rx, rz = -fz, fx
        self.target[0] += rx * right + fx * forward
        self.target[2] += rz * right + fz * forward

    def wheelEvent(self, e):
        self.distance *= 0.85 if e.angleDelta().y() > 0 else 1 / 0.85
        self.distance = max(30.0, min(8000.0, self.distance))
        self.update()

    def keyPressEvent(self, e):
        step = self.distance / 20
        k = e.key()
        moves = {Qt.Key.Key_W: (0, step), Qt.Key.Key_S: (0, -step), Qt.Key.Key_A: (-step, 0),
                 Qt.Key.Key_D: (step, 0), Qt.Key.Key_Up: (0, step), Qt.Key.Key_Down: (0, -step),
                 Qt.Key.Key_Left: (-step, 0), Qt.Key.Key_Right: (step, 0)}
        if k in moves:
            self._move(*moves[k])
        elif k == Qt.Key.Key_Q:
            self.yaw += 5
        elif k == Qt.Key.Key_E:
            self.yaw -= 5
        else:
            return super().keyPressEvent(e)
        self.update()
