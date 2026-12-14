"""
Progress visuals.

SmoothProgress: turns coarse stage milestones (e.g. 0.05 -> 0.15 -> 0.60) into a
smooth displayed value. Within a long stage it creeps toward the next expected
milestone without ever reaching it, so the veil never appears to stall.

Veil: "Cipher veil" painter (plan §6.1): a frost veil advances over an image with
real progress; behind its edge, blocks dissolve into shimmering noise. When
the result arrives, `settle` (0..1) reveals it tile by tile in a pseudo-random order.
"""
import random

import numpy as np
from PyQt6.QtCore import QObject, QRectF, Qt, QTimer, pyqtSignal
from PyQt6.QtGui import QColor, QImage, QLinearGradient, QPainter, QPixmap

from . import theme


class SmoothProgress(QObject):
    changed = pyqtSignal(float)

    def __init__(self, milestones, parent=None):
        super().__init__(parent)
        self.milestones = sorted(milestones)
        self.target = 0.0
        self.value = 0.0
        self._timer = QTimer(self, interval=33)
        self._timer.timeout.connect(self._step)

    def start(self):
        self.target = self.value = 0.0
        self._timer.start()

    def stop(self):
        self._timer.stop()

    def report(self, fraction: float):
        self.target = max(self.target, fraction)

    def _next_milestone(self):
        for m in self.milestones:
            if m > self.target + 1e-6:
                return m
        return 1.0

    def _step(self):
        if self.value < self.target:
            self.value += max(0.004, (self.target - self.value) * 0.25)
            self.value = min(self.value, self.target)
        else:
            ceiling = self.target + (self._next_milestone() - self.target) * 0.85
            self.value += (ceiling - self.value) * 0.03
        self.changed.emit(self.value)


def _noise_tile(seed: int, cols: int, rows: int) -> QImage:
    rng = np.random.default_rng(seed)
    a = rng.integers(0, 256, (rows, cols, 3), dtype=np.uint8)
    # bias toward the palette so the noise feels like ours, not TV static
    a[..., 0] = (a[..., 0] * 0.55 + 20).astype(np.uint8)
    a[..., 1] = (a[..., 1] * 0.75 + 25).astype(np.uint8)
    a[..., 2] = (a[..., 2] * 0.85 + 30).astype(np.uint8)
    a = np.ascontiguousarray(a)
    return QImage(a.data, cols, rows, cols * 3, QImage.Format.Format_RGB888).copy()


class Veil:
    BLOCK = 10  # px per noise block on screen

    def __init__(self):
        self._seed = 0
        self._noise = None
        self._noise_key = None
        self._order = None
        self._order_key = None

    def shimmer(self):
        """Advance the noise pattern (call ~10x/s while running)."""
        self._seed += 1
        self._noise = None

    def _noise_for(self, rect: QRectF) -> QImage:
        cols = max(1, int(rect.width() // self.BLOCK) + 1)
        rows = max(1, int(rect.height() // self.BLOCK) + 1)
        key = (cols, rows, self._seed)
        if self._noise is None or self._noise_key != key:
            self._noise = _noise_tile(self._seed, cols, rows)
            self._noise_key = key
        return self._noise

    def paint_running(self, p: QPainter, rect: QRectF, source: QPixmap, progress: float):
        """Source image on the right of the edge, dissolving noise on the left."""
        if source is not None and not source.isNull():
            p.drawPixmap(rect, source, QRectF(source.rect()))
            p.fillRect(rect, theme.qc(theme.ABYSS, 0.35))
        edge_x = rect.x() + rect.width() * max(0.0, min(1.0, progress))
        left = QRectF(rect.x(), rect.y(), edge_x - rect.x(), rect.height())
        if left.width() > 0:
            p.save()
            p.setClipRect(left)
            p.drawImage(rect, self._noise_for(rect))
            p.fillRect(left, theme.qc(theme.ABYSS, 0.25))
            p.restore()
        # leading edge: amber glow
        g = QLinearGradient(edge_x - 36, 0, edge_x + 2, 0)
        g.setColorAt(0.0, theme.qc(theme.AMBER, 0.0))
        g.setColorAt(1.0, theme.qc(theme.AMBER, 0.35))
        p.fillRect(QRectF(edge_x - 36, rect.y(), 38, rect.height()), g)
        p.fillRect(QRectF(edge_x - 1, rect.y(), 2, rect.height()), theme.qc(theme.AMBER, 0.95))

    def paint_settle(self, p: QPainter, rect: QRectF, result: QPixmap, settle: float):
        """Noise everywhere, result revealed tile by tile as settle goes 0 -> 1."""
        p.drawImage(rect, self._noise_for(rect))
        p.fillRect(rect, theme.qc(theme.ABYSS, 0.25))
        if result is None or result.isNull():
            return
        tile = 24
        cols = max(1, int(rect.width() // tile) + 1)
        rows = max(1, int(rect.height() // tile) + 1)
        key = (cols, rows)
        if self._order_key != key:
            rnd = random.Random(99)
            self._order = [rnd.random() for _ in range(cols * rows)]
            self._order_key = key
        sx = result.width() / rect.width()
        sy = result.height() / rect.height()
        for i, thr in enumerate(self._order):
            local = (settle - thr * 0.7) / 0.3
            if local <= 0:
                continue
            c, r = i % cols, i // cols
            t = QRectF(rect.x() + c * tile, rect.y() + r * tile, tile, tile).intersected(rect)
            if t.isEmpty():
                continue
            src = QRectF((t.x() - rect.x()) * sx, (t.y() - rect.y()) * sy, t.width() * sx, t.height() * sy)
            p.setOpacity(min(1.0, local))
            p.drawPixmap(t, result, src)
        p.setOpacity(1.0)
