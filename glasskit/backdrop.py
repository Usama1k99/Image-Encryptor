"""
Backdrop: the dim mineral field every glass panel sits on.

Two blurred blobs drift slowly over an `abyss` base, with a faint lattice of
pixel blocks on top (the "plaintext" the glass hides). The backdrop keeps a
heavily blurred, low-resolution copy of itself (`frosted`) that GlassPanels
sample, which is what makes them look frosted.
"""
import math
import random

import numpy as np
from PyQt6.QtCore import QPointF, QRectF, Qt, QTimer, pyqtProperty, pyqtSignal
from PyQt6.QtGui import QColor, QImage, QPainter, QRadialGradient
from PyQt6.QtWidgets import QWidget

from . import theme

FROST_SCALE = 4          # frosted image is 1/4 of the widget size
FPS = 12                 # slow drift does not need more
IDLE_PAUSE_MS = 30_000   # stop drifting after 30 s without focus


def _box_blur(arr: np.ndarray, radius: int, passes: int = 3) -> np.ndarray:
    """Separable box blur on an HxWx4 float array (3 passes ~ gaussian)."""
    if radius < 1:
        return arr
    k = 2 * radius + 1
    out = arr
    for _ in range(passes):
        for axis in (0, 1):
            pad = [(0, 0)] * 3
            pad[axis] = (radius + 1, radius)
            p = np.pad(out, pad, mode="edge")
            c = np.cumsum(p, axis=axis, dtype=np.float32)
            if axis == 0:
                out = (c[k:] - c[:-k]) / k
            else:
                out = (c[:, k:] - c[:, :-k]) / k
    return out


def _qimage_to_array(img: QImage) -> np.ndarray:
    img = img.convertToFormat(QImage.Format.Format_ARGB32_Premultiplied)
    ptr = img.constBits()
    ptr.setsize(img.sizeInBytes())
    arr = np.frombuffer(ptr, np.uint8).reshape(img.height(), img.bytesPerLine() // 4, 4)
    return arr[:, : img.width()].astype(np.float32)


def _array_to_qimage(arr: np.ndarray) -> QImage:
    a = np.ascontiguousarray(np.clip(arr, 0, 255).astype(np.uint8))
    h, w = a.shape[:2]
    return QImage(a.data, w, h, 4 * w, QImage.Format.Format_ARGB32_Premultiplied).copy()


class Backdrop(QWidget):
    frosted_changed = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_OpaquePaintEvent, True)
        self._t = random.uniform(0, 100)
        self._intro = 0.0 if not theme.reduce_motion() else 1.0
        self._lattice = None
        self._layer = None
        self._frosted = QImage()
        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._idle = QTimer(self, singleShot=True, interval=IDLE_PAUSE_MS)
        self._idle.timeout.connect(self._timer.stop)
        rng = random.Random(7)
        # (cx, cy, rx, ry, phase, color, radius-fraction)
        self._blobs = [
            (0.28, 0.32, 0.18, 0.14, rng.uniform(0, 6), theme.DEEP_TEAL, 0.62),
            (0.74, 0.68, 0.16, 0.18, rng.uniform(0, 6), theme.INK_INDIGO, 0.70),
            (0.62, 0.18, 0.10, 0.08, rng.uniform(0, 6), theme.DEEP_TEAL, 0.32),
        ]
        self.set_animating(True)

    # ------------------------------------------------------------ public
    def frosted(self) -> QImage:
        return self._frosted

    def set_animating(self, on: bool):
        if on and not theme.reduce_motion():
            if not self._timer.isActive():
                self._timer.start(1000 // FPS)
            self._idle.stop()
        else:
            self._timer.stop()

    def window_focus_changed(self, active: bool):
        if active:
            self.set_animating(True)
        else:
            self._idle.start()

    def get_intro(self):
        return self._intro

    def set_intro(self, v):
        self._intro = v
        self.update()

    intro = pyqtProperty(float, get_intro, set_intro)

    # ------------------------------------------------------------ rendering
    def _tick(self):
        self._t += 1.0 / FPS
        self._render_layer()
        self.update()
        self.frosted_changed.emit()

    def resizeEvent(self, e):
        self._build_lattice()
        self._render_layer()
        super().resizeEvent(e)

    def _build_lattice(self):
        """Faint grid of pixel blocks: sharp on the backdrop, frosted under glass."""
        w, h = max(1, self.width()), max(1, self.height())
        img = QImage(w, h, QImage.Format.Format_ARGB32_Premultiplied)
        img.fill(Qt.GlobalColor.transparent)
        p = QPainter(img)
        rng = random.Random(1337)
        cell, gap = 14, 4
        for y in range(0, h, cell + gap):
            for x in range(0, w, cell + gap):
                r = rng.random()
                if r < 0.55:
                    continue
                a = 0.025 + 0.05 * rng.random()
                col = theme.qc(theme.AMBER if r > 0.985 else theme.FROST, a * (2.2 if r > 0.985 else 1))
                p.fillRect(x, y, cell, cell, col)
        p.end()
        self._lattice = img

    def _blob_center(self, b, w, h):
        cx, cy, rx, ry, ph, _, _ = b
        t = self._t / 60.0 * 2 * math.pi  # ~60 s period
        x = (cx + rx * math.sin(t + ph)) * w
        y = (cy + ry * math.sin(2 * t + ph * 1.7)) * h
        return x, y

    def _paint_blobs(self, p: QPainter, w: float, h: float):
        p.fillRect(QRectF(0, 0, w, h), QColor(theme.ABYSS))
        for b in self._blobs:
            x, y = self._blob_center(b, w, h)
            r = b[6] * max(w, h) * 0.6
            g = QRadialGradient(QPointF(x, y), r)
            g.setColorAt(0.0, theme.qc(b[5], 0.85))
            g.setColorAt(0.55, theme.qc(b[5], 0.30))
            g.setColorAt(1.0, theme.qc(b[5], 0.0))
            p.setBrush(g)
            p.setPen(Qt.PenStyle.NoPen)
            p.drawEllipse(QPointF(x, y), r, r)

    def _render_layer(self):
        """Blob layer (smooth, low-res) + frosted copy for glass panels."""
        w, h = max(1, self.width()), max(1, self.height())
        sw, sh = max(1, w // FROST_SCALE), max(1, h // FROST_SCALE)
        layer = QImage(sw, sh, QImage.Format.Format_ARGB32_Premultiplied)
        p = QPainter(layer)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        self._paint_blobs(p, sw, sh)
        p.end()
        self._layer = layer
        # frosted = blobs + lattice, blurred hard
        fro = QImage(layer)
        if self._lattice is not None:
            p = QPainter(fro)
            p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
            p.drawImage(QRectF(0, 0, sw, sh), self._lattice)
            p.end()
        arr = _box_blur(_qimage_to_array(fro), radius=3)
        self._frosted = _array_to_qimage(arr)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        if self._layer is not None:
            p.drawImage(QRectF(self.rect()), self._layer)
        if self._lattice is not None:
            p.drawImage(0, 0, self._lattice)
        if self._intro < 1.0:
            p.fillRect(self.rect(), theme.qc(theme.ABYSS, 1.0 - self._intro))
        p.end()


def find_backdrop(w: QWidget):
    while w is not None:
        if isinstance(w, Backdrop):
            return w
        bd = getattr(w, "backdrop", None)
        if isinstance(bd, Backdrop):
            return bd
        w = w.parentWidget()
    return None
