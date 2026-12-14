"""
Overlays that live inside the window (so they can sample the backdrop and stay frosted):
  - Toast / ToastHost: bottom-right notifications, auto-dismiss, pause on hover
  - Popover: anchored confirm card with dimmed background; Esc / outside click cancels
  - OverlayLayer: base for full-window layers (e.g. the compare view)
"""
from PyQt6.QtCore import QEasingCurve, QPoint, QRect, QRectF, Qt, QTimer, pyqtProperty, pyqtSignal
from PyQt6.QtGui import QKeySequence, QPainter, QShortcut
from PyQt6.QtWidgets import QGraphicsOpacityEffect, QHBoxLayout, QLabel, QVBoxLayout, QWidget

from . import theme
from .controls import GlassButton, animate
from .glass_panel import GlassPanel
from .icons import draw_icon


class _Fader:
    """Mixin-ish helper: opacity via QGraphicsOpacityEffect, removed when fully opaque."""

    @staticmethod
    def fade(w: QWidget, start: float, end: float, ms: int, on_done=None):
        eff = w.graphicsEffect()
        if not isinstance(eff, QGraphicsOpacityEffect):
            eff = QGraphicsOpacityEffect(w)
            w.setGraphicsEffect(eff)
        eff.setOpacity(start)
        a = animate(eff, b"opacity", end, ms, start=start)

        def remove_effect():
            # deferred: the effect owns the animation that is still emitting `finished`
            try:
                if w.graphicsEffect() is eff:
                    w.setGraphicsEffect(None)
            except RuntimeError:  # widget already deleted
                pass

        def done():
            if end >= 1.0:
                QTimer.singleShot(0, remove_effect)
            if on_done:
                on_done()
        if a is None:
            done()
        else:
            a.finished.connect(done)


# ------------------------------------------------------------------ toast
class Toast(QWidget):
    """Self-painted toast (no child widgets, no QGraphicsEffect): icon, text, optional action link."""
    closed = pyqtSignal(object)
    KIND_COLORS = {"info": theme.AMBER, "success": theme.VERIFIED, "error": theme.FAULT}
    KIND_ICONS = {"info": None, "success": "check", "error": "alert"}
    M = 18          # shadow margin around the glass
    TEXT_W = 300    # max text width

    def __init__(self, parent, text, kind="info", action_text=None, action=None, timeout=4000):
        super().__init__(parent)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMouseTracking(True)
        self._text, self._kind = text, kind
        self._action_text, self._action = action_text, action
        self._opacity = 0.0
        self._hover_action = False
        self._closing = False
        self._font = theme.font(theme.SIZE_S)
        self._afont = theme.font(theme.SIZE_S, 600)
        self._layout()
        self._timer = QTimer(self, singleShot=True, interval=timeout)
        self._timer.timeout.connect(self.dismiss)
        self._timer.start()
        self.setCursor(Qt.CursorShape.PointingHandCursor)

    def _get_opacity(self): return self._opacity
    def _set_opacity(self, v): self._opacity = v; self.update()
    opacity = pyqtProperty(float, _get_opacity, _set_opacity)

    def _layout(self):
        from PyQt6.QtGui import QFontMetrics
        fm = QFontMetrics(self._font)
        flags = int(Qt.TextFlag.TextWordWrap)
        tw = min(self.TEXT_W, fm.horizontalAdvance(self._text) + 2)
        br = fm.boundingRect(0, 0, tw, 1000, flags, self._text)
        self._tw, self._th = tw, br.height()
        self._aw = QFontMetrics(self._afont).horizontalAdvance(self._action_text) + 20 if self._action_text else 0
        w = 44 + self._tw + (12 + self._aw if self._aw else 18)
        h = max(44, self._th + 24)
        self._glass = QRectF(self.M, self.M - 4, w, h)
        self.setFixedSize(int(w + 2 * self.M), int(h + 2 * self.M + 4))

    def glass_rect(self):
        return self._glass

    def _action_rect(self):
        g = self._glass
        return QRectF(g.right() - self._aw - 6, g.center().y() - 15, self._aw, 30)

    def paintEvent(self, e):
        from .glass_panel import paint_glass, paint_shadow
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setOpacity(self._opacity)
        g = self._glass
        paint_shadow(p, g, theme.R_PANEL, spread=16, dy=8, strength=0.4)
        paint_glass(p, self, g, theme.R_PANEL, theme.TINT_RAISED)
        col = theme.qc(self.KIND_COLORS.get(self._kind, theme.AMBER))
        icon = self.KIND_ICONS.get(self._kind)
        cy = g.center().y()
        if icon:
            draw_icon(p, icon, QRectF(g.x() + 15, cy - 9, 18, 18), col)
        else:
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(col)
            p.drawEllipse(QRectF(g.x() + 20, cy - 4, 8, 8))
        p.setFont(self._font)
        p.setPen(theme.qc(theme.PLAINTEXT))
        p.drawText(QRectF(g.x() + 44, cy - self._th / 2, self._tw, self._th),
                   int(Qt.TextFlag.TextWordWrap) | int(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter),
                   self._text)
        if self._aw:
            ar = self._action_rect()
            if self._hover_action:
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(theme.qc(theme.FROST, 0.10))
                p.drawRoundedRect(ar, 8, 8)
            p.setFont(self._afont)
            p.setPen(theme.qc(theme.AMBER))
            p.drawText(ar, Qt.AlignmentFlag.AlignCenter, self._action_text)
        p.end()

    def mouseMoveEvent(self, e):
        h = bool(self._aw) and self._action_rect().contains(e.position())
        if h != self._hover_action:
            self._hover_action = h
            self.update()

    def enterEvent(self, e):
        self._timer.stop()

    def leaveEvent(self, e):
        self._hover_action = False
        self.update()
        if not self._closing:
            self._timer.start(1800)

    def mousePressEvent(self, e):
        if self._aw and self._action_rect().contains(e.position()) and self._action:
            QTimer.singleShot(0, self._action)
        self.dismiss()

    def fade_in(self):
        animate(self, b"opacity", 1.0, theme.D_TOAST, start=0.0)

    def dismiss(self):
        if self._closing:
            return
        self._closing = True
        self._timer.stop()
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, True)
        a = animate(self, b"opacity", 0.0, theme.D_TOAST)

        def done():
            self.hide()
            self.closed.emit(self)
            self.deleteLater()
        if a is None:
            done()
        else:
            a.finished.connect(lambda: QTimer.singleShot(0, done))


class ToastHost:
    def __init__(self, root: QWidget, top_offset: int = 56):
        """Toasts stack downward from the top-right corner, below the title bar."""
        self.root = root
        self.toasts = []
        self.top_offset = top_offset

    def show(self, text, kind="info", action_text=None, action=None, timeout=4000):
        t = Toast(self.root, text, kind, action_text, action, timeout)
        t.closed.connect(self._closed)
        self.toasts.append(t)
        if len(self.toasts) > 3:
            self.toasts[0].dismiss()
        t.show()
        t.raise_()
        self.relayout(new=t)
        return t

    def _closed(self, t):
        if t in self.toasts:
            self.toasts.remove(t)
        self.relayout()

    def relayout(self, new=None):
        y = self.top_offset
        for t in reversed(self.toasts):
            t.adjustSize()
            m = t.contentsMargins()
            x = self.root.width() - t.width() + m.right() - 20
            target = QPoint(int(x), int(y - m.top()))
            if t is new:
                t.move(target - QPoint(0, 10))
                animate(t, b"pos", target, theme.D_TOAST)
                t.fade_in()
            else:
                animate(t, b"pos", target, theme.D_TOAST)
            y += int(t.glass_rect().height()) + 8


# ------------------------------------------------------------------ overlay layer
class OverlayLayer(QWidget):
    """Full-size child of the window root. Dims what is beneath; Esc closes."""
    closed = pyqtSignal()

    def __init__(self, root: QWidget, dim: float = 0.08):
        super().__init__(root)
        self._dim_target = dim
        self._dim = 0.0
        self.setGeometry(root.rect())
        root.installEventFilter(self)
        self._esc = QShortcut(QKeySequence(Qt.Key.Key_Escape), self)
        self._esc.activated.connect(self.close_layer)
        self._closing = False

    def _get_dim(self): return self._dim
    def _set_dim(self, v): self._dim = v; self.update()
    dim = pyqtProperty(float, _get_dim, _set_dim)

    def eventFilter(self, obj, e):
        if obj is self.parent() and e.type() == e.Type.Resize:
            self.setGeometry(self.parent().rect())
            self.relayout()
        return False

    def relayout(self):
        pass

    def open(self):
        self.show()
        self.raise_()
        self.setFocus()
        animate(self, b"dim", self._dim_target, theme.D_SHEET)
        self.relayout()

    def close_layer(self):
        if self._closing:
            return
        self._closing = True
        a = animate(self, b"dim", 0.0, theme.D_SHEET)
        self.on_closing()

        def done():
            self.closed.emit()
            self.parent().removeEventFilter(self)
            self.deleteLater()
        if a is None:
            done()
        else:
            a.finished.connect(done)

    def on_closing(self):
        pass

    def paintEvent(self, e):
        if self._dim > 0:
            p = QPainter(self)
            p.fillRect(self.rect(), theme.qc("#02070B", self._dim))
            p.end()


class Popover(OverlayLayer):
    """Anchored confirmation card. `on_confirm` runs only when the user confirms."""

    def __init__(self, root: QWidget, anchor: QWidget, message: str, confirm_text: str,
                 on_confirm, danger: bool = False, cancel_text: str = "Cancel"):
        super().__init__(root, dim=0.08)
        self.anchor = anchor
        self.card = GlassPanel(self, level="raised", floating=True, shadow_margin=18)
        lay = QVBoxLayout(self.card)
        m = self.card.contentsMargins()
        lay.setContentsMargins(m.left() + 16, m.top() + 14, m.right() + 12, m.bottom() + 10)
        lay.setSpacing(10)
        msg = QLabel(message)
        msg.setFont(theme.font(theme.SIZE_S))
        msg.setStyleSheet(f"color:{theme.PLAINTEXT}; background:transparent;")
        msg.setWordWrap(True)
        msg.setMinimumWidth(240)
        msg.setMaximumWidth(320)
        lay.addWidget(msg)
        row = QHBoxLayout()
        row.addStretch(1)
        cancel = GlassButton(cancel_text, "ghost")
        ok = GlassButton(confirm_text, "danger" if danger else "primary")
        cancel.clicked.connect(self.close_layer)
        ok.clicked.connect(lambda: (self.close_layer(), on_confirm()))
        row.addWidget(cancel)
        row.addWidget(ok)
        lay.addLayout(row)
        self.card.adjustSize()
        self._ok = ok

    def relayout(self):
        self.card.adjustSize()
        a = self.anchor
        top_left = a.mapTo(self.parent(), QPoint(0, 0))
        x = top_left.x() + a.width() // 2 - self.card.width() // 2
        x = max(8, min(x, self.width() - self.card.width() - 8))
        y = top_left.y() - self.card.height() + 10
        if y < 40:
            y = top_left.y() + a.height() - 10
        self.card.move(x, y)

    def open(self):
        super().open()
        target = self.card.pos()
        self.card.move(target + QPoint(0, 12))
        animate(self.card, b"pos", target, theme.D_SHEET)
        _Fader.fade(self.card, 0.0, 1.0, theme.D_SHEET)
        self._ok.setFocus(Qt.FocusReason.TabFocusReason)

    def on_closing(self):
        _Fader.fade(self.card, 1.0, 0.0, theme.D_SHEET)

    def mousePressEvent(self, e):
        if not self.card.geometry().contains(e.position().toPoint()):
            self.close_layer()
