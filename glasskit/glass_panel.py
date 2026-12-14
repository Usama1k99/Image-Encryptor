"""
GlassPanel: one definition of frosted glass, used everywhere (plan §3.3).

paint:
  1. region of the pre-blurred backdrop under the panel (true frost)
  2. frost tint (flat 7% / normal 10% / raised 14%)
  3. cached noise tile @ ~3% (kills banding)
  4. 1px inner stroke, light top -> dim bottom
  5. soft shadow, floating panels only (painted inside `shadow_margin`)
"""
import numpy as np
from PyQt6.QtCore import QPoint, QPointF, QRectF, Qt, pyqtProperty
from PyQt6.QtGui import QBrush, QImage, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap
from PyQt6.QtWidgets import QWidget

from . import theme
from .backdrop import FROST_SCALE, find_backdrop

_NOISE = None


def noise_pixmap() -> QPixmap:
    global _NOISE
    if _NOISE is None:
        rng = np.random.default_rng(42)
        v = rng.integers(0, 256, (128, 128), dtype=np.uint8)
        a = np.full((128, 128), 9, np.uint8)  # ~3.5% alpha
        # premultiplied ARGB (BGRA in memory)
        pv = (v.astype(np.uint16) * a // 255).astype(np.uint8)
        arr = np.ascontiguousarray(np.dstack([pv, pv, pv, a]))
        img = QImage(arr.data, 128, 128, 512, QImage.Format.Format_ARGB32_Premultiplied).copy()
        _NOISE = QPixmap.fromImage(img)
    return _NOISE


def paint_glass(p: QPainter, widget: QWidget, rect: QRectF, radius: float, tint: float,
                edge: bool = True, backdrop=None):
    """Paint a glass surface for `rect` (widget coordinates) onto painter `p`."""
    path = QPainterPath()
    path.addRoundedRect(rect, radius, radius)
    p.save()
    p.setClipPath(path)
    bd = backdrop or find_backdrop(widget)
    if bd is not None and not bd.frosted().isNull():
        off = widget.mapTo(bd, QPoint(0, 0)) if bd is not widget else QPoint(0, 0)
        src = QRectF((rect.x() + off.x()) / FROST_SCALE, (rect.y() + off.y()) / FROST_SCALE,
                     rect.width() / FROST_SCALE, rect.height() / FROST_SCALE)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        p.drawImage(rect, bd.frosted(), src)
    p.fillPath(path, theme.qc(theme.FROST, tint))
    p.drawTiledPixmap(rect, noise_pixmap())
    p.restore()
    if edge:
        g = QLinearGradient(rect.topLeft(), rect.bottomLeft())
        g.setColorAt(0.0, theme.qc(theme.FROST, theme.EDGE_TOP))
        g.setColorAt(1.0, theme.qc(theme.FROST, theme.EDGE_BOTTOM))
        p.setPen(QPen(QBrush(g), 1.0))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(rect.adjusted(0.5, 0.5, -0.5, -0.5), radius, radius)


def paint_shadow(p: QPainter, rect: QRectF, radius: float, spread: int = 22, dy: int = 10, strength: float = 0.45):
    p.save()
    p.setPen(Qt.PenStyle.NoPen)
    steps = 10
    for i in range(steps, 0, -1):
        f = i / steps
        grow = spread * f
        a = strength * (1 - f) ** 2 / steps * 2.2
        p.setBrush(theme.qc("#02070B", a))
        r = rect.adjusted(-grow, -grow + dy, grow, grow + dy)
        p.drawRoundedRect(r, radius + grow, radius + grow)
    p.restore()


class GlassPanel(QWidget):
    FLAT, NORMAL, RAISED = "flat", "normal", "raised"

    def __init__(self, parent=None, level: str = "normal", radius: int = theme.R_PANEL,
                 floating: bool = False, shadow_margin: int = 0):
        super().__init__(parent)
        self._radius = radius
        self._level = level
        self._floating = floating
        self._margin = shadow_margin if floating else 0
        self._tint = {"flat": theme.TINT_FLAT, "normal": theme.TINT, "raised": theme.TINT_RAISED}[level]
        self._accent = 0.0   # 0..1 amber edge (drop target, etc.)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        if self._margin:
            self.setContentsMargins(self._margin, self._margin - 4, self._margin, self._margin + 8)

    def glass_rect(self) -> QRectF:
        m = self._margin
        return QRectF(self.rect()).adjusted(m, m - 4, -m, -(m + 8)) if m else QRectF(self.rect())

    # animatable
    def get_tint(self):
        return self._tint

    def set_tint(self, v):
        self._tint = v
        self.update()

    tint = pyqtProperty(float, get_tint, set_tint)

    def get_accent(self):
        return self._accent

    def set_accent(self, v):
        self._accent = v
        self.update()

    accent = pyqtProperty(float, get_accent, set_accent)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = self.glass_rect()
        if self._floating:
            paint_shadow(p, r, self._radius)
        paint_glass(p, self, r, self._radius, self._tint)
        if self._accent > 0.001:
            p.setPen(QPen(theme.qc(theme.AMBER, 0.9 * self._accent), 1.5))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(r.adjusted(1, 1, -1, -1), self._radius - 1, self._radius - 1)
        self.paint_content(p, r)
        p.end()

    def paint_content(self, p: QPainter, r: QRectF):
        """Override for custom drawing on top of the glass."""
