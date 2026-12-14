"""
Controls: GlassButton (primary / secondary / ghost / danger), IconButton, plus
the shared `animate` helper. Focus rings are painted outside the control's
visual body (inside a 3px inset) so focusing never shifts layout.
"""
from PyQt6.QtCore import (QEasingCurve, QPropertyAnimation, QRectF, QSize, Qt,
                          pyqtProperty, pyqtSignal)
from PyQt6.QtGui import QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QAbstractButton, QSizePolicy, QWidget

from . import theme
from .icons import draw_icon

RING = 3  # px reserved around every control for the focus ring


def animate(obj, prop: bytes, end, ms: int, curve=QEasingCurve.Type.OutCubic, start=None):
    """Run a property animation, keeping a reference so it is not GC'd.
    Honors reduce-motion: duration 0 jumps straight to `end`."""
    key = "_anim_" + prop.decode()
    old = getattr(obj, key, None)
    if old is not None:
        old.stop()
    ms = theme.dur(ms)
    if ms <= 0:
        obj.setProperty(prop.decode(), end)
        return None
    a = QPropertyAnimation(obj, prop, obj)
    a.setDuration(ms)
    a.setEasingCurve(curve)
    if start is not None:
        a.setStartValue(start)
    a.setEndValue(end)
    setattr(obj, key, a)
    a.start()
    return a


class _AnimatedButton(QAbstractButton):
    def __init__(self, parent=None):
        super().__init__(parent)
        self._hover = 0.0
        self._press = 0.0
        self._ring = 0.0
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_Hover, True)

    def _get_hover(self): return self._hover
    def _set_hover(self, v): self._hover = v; self.update()
    hover = pyqtProperty(float, _get_hover, _set_hover)

    def _get_press(self): return self._press
    def _set_press(self, v): self._press = v; self.update()
    press = pyqtProperty(float, _get_press, _set_press)

    def _get_ring(self): return self._ring
    def _set_ring(self, v): self._ring = v; self.update()
    ring = pyqtProperty(float, _get_ring, _set_ring)

    def enterEvent(self, e):
        animate(self, b"hover", 1.0, theme.D_HOVER)
        super().enterEvent(e)

    def leaveEvent(self, e):
        animate(self, b"hover", 0.0, theme.D_HOVER)
        super().leaveEvent(e)

    def mousePressEvent(self, e):
        animate(self, b"press", 1.0, theme.D_PRESS_IN)
        super().mousePressEvent(e)

    def mouseReleaseEvent(self, e):
        animate(self, b"press", 0.0, theme.D_PRESS_OUT)
        super().mouseReleaseEvent(e)

    def focusInEvent(self, e):
        if e.reason() in (Qt.FocusReason.TabFocusReason, Qt.FocusReason.BacktabFocusReason,
                          Qt.FocusReason.ShortcutFocusReason):
            animate(self, b"ring", 1.0, theme.D_FOCUS)
        super().focusInEvent(e)

    def focusOutEvent(self, e):
        animate(self, b"ring", 0.0, theme.D_FOCUS)
        super().focusOutEvent(e)

    def changeEvent(self, e):
        super().changeEvent(e)
        self.update()

    def _body(self) -> QRectF:
        return QRectF(self.rect()).adjusted(RING, RING, -RING, -RING)

    def _apply_press(self, p: QPainter):
        s = 1.0 - 0.03 * self._press
        c = QRectF(self.rect()).center()
        p.translate(c)
        p.scale(s, s)
        p.translate(-c)

    def _paint_ring(self, p: QPainter, body: QRectF, radius: float):
        if self._ring > 0.01:
            p.setPen(QPen(theme.qc(theme.AMBER, 0.95 * self._ring), 2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(body.adjusted(-2, -2, 2, 2), radius + 2, radius + 2)


class GlassButton(_AnimatedButton):
    """Text button. variant: primary / secondary / ghost / danger. size: "md" (40px) or "sm" (32px).
    Pass `menu_builder` (callable returning a QMenu) to make it a dropdown with a chevron."""
    PRIMARY, SECONDARY, GHOST, DANGER = "primary", "secondary", "ghost", "danger"

    def __init__(self, text="", variant="secondary", icon: str = None, parent=None, size="md",
                 menu_builder=None):
        super().__init__(parent)
        self.setText(text)
        self._variant = variant
        self._icon = icon
        self._sm = size == "sm"
        self._menu_builder = menu_builder
        self.setFont(theme.font(13 if self._sm else theme.SIZE_S, 600))
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.setAccessibleName(text)
        if menu_builder is not None:
            self.clicked.connect(self._open_menu)

    def set_variant(self, v):
        self._variant = v
        self.update()

    def _open_menu(self):
        from PyQt6.QtCore import QPoint
        menu = self._menu_builder()
        if menu is None:
            return
        style_menu(menu)
        menu.adjustSize()
        below = self.mapToGlobal(QPoint(RING, self.height() - RING + 4))
        menu.exec(below)
        animate(self, b"hover", 0.0, theme.D_HOVER)

    def _metrics(self):
        pad = 12 if self._sm else 18
        icon_w = (16 + 7) if self._icon else 0
        chev_w = 16 if self._menu_builder else 0
        return pad, icon_w, chev_w

    def sizeHint(self):
        fm = self.fontMetrics()
        pad, icon_w, chev_w = self._metrics()
        w = fm.horizontalAdvance(self.text()) + 2 * pad + icon_w + chev_w
        h = 32 if self._sm else 40
        return QSize(max(w, 64 if self._sm else 88) + 2 * RING, h + 2 * RING)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        body = self._body()
        rad = 8 if self._sm else theme.R_CONTROL
        enabled = self.isEnabled()
        self._paint_ring(p, body, rad)
        self._apply_press(p)
        h = self._hover if enabled else 0.0
        v = self._variant
        path = QPainterPath()
        path.addRoundedRect(body, rad, rad)
        if not enabled:
            # disabled: every variant becomes quiet glass, so nothing looks "half on"
            if v != self.GHOST:
                p.fillPath(path, theme.qc(theme.FROST, 0.04))
                p.setPen(QPen(theme.qc(theme.FROST, 0.10), 1))
                p.drawRoundedRect(body.adjusted(0.5, 0.5, -0.5, -0.5), rad, rad)
            fg = theme.qc(theme.HAZE, 0.55)
        elif v == self.PRIMARY:
            p.fillPath(path, theme.qc(theme.AMBER).lighter(100 + int(8 * h)))
            fg = theme.qc(theme.AMBER_TEXT)
        elif v == self.DANGER:
            p.fillPath(path, theme.qc(theme.FAULT, 0.16 + 0.10 * h))
            p.setPen(QPen(theme.qc(theme.FAULT, 0.55), 1))
            p.drawPath(path)
            fg = theme.qc("#FFD9DB")
        elif v == self.GHOST:
            p.fillPath(path, theme.qc(theme.FROST, 0.10 * h))
            fg = theme.qc(theme.PLAINTEXT, 0.86 + 0.14 * h)
        else:
            p.fillPath(path, theme.qc(theme.FROST, 0.06 + 0.06 * h))
            p.setPen(QPen(theme.qc(theme.FROST, 0.20 + 0.12 * h), 1))
            p.drawRoundedRect(body.adjusted(0.5, 0.5, -0.5, -0.5), rad, rad)
            fg = theme.qc(theme.PLAINTEXT)
        p.setFont(self.font())
        fm = self.fontMetrics()
        pad, icon_w, chev_w = self._metrics()
        tw = fm.horizontalAdvance(self.text())
        total = tw + icon_w + chev_w
        x = body.center().x() - total / 2
        cy = body.center().y()
        if self._icon:
            draw_icon(p, self._icon, QRectF(x, cy - 8, 16, 16), fg)
            x += icon_w
        p.setPen(fg)
        p.drawText(QRectF(x, body.y(), tw + 2, body.height()), Qt.AlignmentFlag.AlignVCenter, self.text())
        if self._menu_builder:
            draw_icon(p, "chevron-down", QRectF(x + tw + 4, cy - 6, 12, 12), fg)
        p.end()


def style_menu(menu):
    menu.setWindowFlag(Qt.WindowType.FramelessWindowHint, True)
    menu.setWindowFlag(Qt.WindowType.NoDropShadowWindowHint, True)
    menu.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
    return menu


class Segmented(QWidget):
    """Segmented switch with a sliding highlight. Arrow keys move between options."""
    changed = pyqtSignal(int)

    def __init__(self, options, parent=None):
        super().__init__(parent)
        self._options = list(options)
        self._index = 0
        self._pos = 0.0
        self._ring = 0.0
        self.setFont(theme.font(13, 600))
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        fm = self.fontMetrics()
        self._seg_w = max(fm.horizontalAdvance(o) for o in self._options) + 28
        self.setFixedSize(int(self._seg_w * len(self._options)) + 8 + 2 * RING, 40 + 2 * RING)

    def index(self):
        return self._index

    def set_index(self, i, emit=True):
        i = max(0, min(len(self._options) - 1, i))
        if i == self._index:
            return
        self._index = i
        animate(self, b"slide", float(i), 200)
        if emit:
            self.changed.emit(i)
        self.update()

    def _get_pos(self): return self._pos
    def _set_pos(self, v): self._pos = v; self.update()
    slide = pyqtProperty(float, _get_pos, _set_pos)

    def _get_ring(self): return self._ring
    def _set_ring(self, v): self._ring = v; self.update()
    ring = pyqtProperty(float, _get_ring, _set_ring)

    def mousePressEvent(self, e):
        x = e.position().x() - RING - 4
        self.set_index(int(x // self._seg_w))

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_Left:
            self.set_index(self._index - 1)
        elif e.key() == Qt.Key.Key_Right:
            self.set_index(self._index + 1)
        else:
            super().keyPressEvent(e)

    def focusInEvent(self, e):
        if e.reason() in (Qt.FocusReason.TabFocusReason, Qt.FocusReason.BacktabFocusReason):
            animate(self, b"ring", 1.0, theme.D_FOCUS)
        super().focusInEvent(e)

    def focusOutEvent(self, e):
        animate(self, b"ring", 0.0, theme.D_FOCUS)
        super().focusOutEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        body = QRectF(self.rect()).adjusted(RING, RING, -RING, -RING)
        rad = theme.R_CONTROL
        if self._ring > 0.01:
            p.setPen(QPen(theme.qc(theme.AMBER, 0.95 * self._ring), 2))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawRoundedRect(body.adjusted(-2, -2, 2, 2), rad + 2, rad + 2)
        p.setPen(QPen(theme.qc(theme.FROST, 0.14), 1))
        p.setBrush(theme.qc("#06121A", 0.35))
        p.drawRoundedRect(body.adjusted(0.5, 0.5, -0.5, -0.5), rad, rad)
        pill = QRectF(body.x() + 4 + self._pos * self._seg_w, body.y() + 4, self._seg_w, body.height() - 8)
        p.setPen(QPen(theme.qc(theme.FROST, 0.22), 1))
        p.setBrush(theme.qc(theme.FROST, 0.14))
        p.drawRoundedRect(pill, rad - 3, rad - 3)
        p.setFont(self.font())
        for i, o in enumerate(self._options):
            r = QRectF(body.x() + 4 + i * self._seg_w, body.y(), self._seg_w, body.height())
            near = max(0.0, 1.0 - abs(self._pos - i))
            p.setPen(theme.qc(theme.PLAINTEXT) if near > 0.5 else theme.qc(theme.HAZE))
            p.drawText(r, Qt.AlignmentFlag.AlignCenter, o)
        p.end()


class IconButton(_AnimatedButton):
    def __init__(self, icon: str, tooltip: str = "", size: int = 34, parent=None, checkable=False):
        super().__init__(parent)
        self._icon = icon
        self._size = size
        self.setToolTip(tooltip)
        self.setAccessibleName(tooltip)
        self.setCheckable(checkable)
        self.setFixedSize(size + 2 * RING, size + 2 * RING)

    def set_icon(self, name: str):
        self._icon = name
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        body = self._body()
        rad = body.height() / 2 if self._size <= 34 else theme.R_CONTROL
        enabled = self.isEnabled()
        p.setOpacity(1.0 if enabled else 0.35)
        self._paint_ring(p, body, rad)
        self._apply_press(p)
        h = self._hover if enabled else 0.0
        bg = 0.12 * h + (0.10 if self.isChecked() else 0.0)
        if bg > 0.001:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(theme.qc(theme.FROST, bg))
            p.drawRoundedRect(body, rad, rad)
        col = theme.qc(theme.PLAINTEXT, 0.72 + 0.28 * h)
        isz = min(20, body.width() * 0.6)
        draw_icon(p, self._icon, QRectF(body.center().x() - isz / 2, body.center().y() - isz / 2, isz, isz), col)
        p.end()
