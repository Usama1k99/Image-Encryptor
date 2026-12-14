"""
CompareView: full-window before/after wipe with zoom and pan (replaces the old
"Show image", which opened the OS viewer).

- drag the amber handle: move the wipe
- wheel: zoom around the cursor; drag elsewhere: pan
- 0: fit to window; Esc or the close button: close
"""
from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QPainter, QPainterPath, QPen
from PyQt6.QtWidgets import QWidget

from glasskit import IconButton, OverlayLayer, theme
from glasskit.glass_panel import paint_glass, paint_shadow
from glasskit.overlay import _Fader

from .image_slot import fit_rect


class _Stage(QWidget):
    def __init__(self, left, right, left_label, right_label, parent):
        super().__init__(parent)
        self.left, self.right = left, right
        self.left_label, self.right_label = left_label, right_label
        self.split = 0.5
        self.scale = None
        self.offset = QPointF()
        self._drag = None
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.OpenHandCursor)

    def _base(self):
        return self.left or self.right

    def _view(self) -> QRectF:
        return QRectF(self.rect()).adjusted(20, 20, -20, -20)

    def _image_rect(self) -> QRectF:
        b = self._base()
        view = self._view()
        if self.scale is None:
            return fit_rect(view, b.width(), b.height())
        w, h = b.width() * self.scale, b.height() * self.scale
        c = view.center() + self.offset
        return QRectF(c.x() - w / 2, c.y() - h / 2, w, h)

    def fit(self):
        self.scale = None
        self.offset = QPointF()
        self.update()

    def _current_scale(self):
        b = self._base()
        return self._image_rect().width() / b.width()

    def _visible(self) -> QRectF:
        """Part of the image actually on screen (image rect clipped to the view)."""
        return self._image_rect().intersected(self._view())

    def _split_x(self):
        # split is a fraction of the image width, kept inside the visible part of the image
        rect, vis = self._image_rect(), self._visible()
        x = rect.x() + rect.width() * self.split
        return max(vis.left(), min(vis.right(), x))

    def _set_split_from_x(self, x):
        rect, vis = self._image_rect(), self._visible()
        x = max(vis.left(), min(vis.right(), x))
        self.split = (x - rect.x()) / rect.width() if rect.width() > 0 else 0.5

    def wheelEvent(self, e):
        b = self._base()
        old = self._current_scale()
        factor = 1.15 if e.angleDelta().y() > 0 else 1 / 1.15
        fit_s = fit_rect(self._view(), b.width(), b.height()).width() / b.width()
        new = max(fit_s * 0.5, min(old * factor, 16.0))
        cursor = e.position()
        rect = self._image_rect()
        rel = QPointF((cursor.x() - rect.x()) / rect.width(), (cursor.y() - rect.y()) / rect.height())
        self.scale = new
        w, h = b.width() * new, b.height() * new
        tl = QPointF(cursor.x() - rel.x() * w, cursor.y() - rel.y() * h)
        self.offset = QPointF(tl.x() + w / 2, tl.y() + h / 2) - self._view().center()
        self.update()

    def _near_handle(self, pos):
        return self.left is not None and self.right is not None and abs(pos.x() - self._split_x()) < 14

    def mousePressEvent(self, e):
        if e.button() != Qt.MouseButton.LeftButton:
            return
        if self._near_handle(e.position()):
            self._drag = ("split", None)
        else:
            if self.scale is None:
                self.scale = self._current_scale()
            self._drag = ("pan", e.position() - self.offset)
            self.setCursor(Qt.CursorShape.ClosedHandCursor)

    def mouseMoveEvent(self, e):
        pos = e.position()
        if self._drag is None:
            self.setCursor(Qt.CursorShape.SplitHCursor if self._near_handle(pos) else Qt.CursorShape.OpenHandCursor)
            return
        kind, anchor = self._drag
        if kind == "split":
            self._set_split_from_x(pos.x())
        else:
            self.offset = pos - anchor
        self.update()

    def mouseReleaseEvent(self, e):
        self._drag = None
        self.setCursor(Qt.CursorShape.OpenHandCursor)

    def mouseDoubleClickEvent(self, e):
        self.fit()

    def keyPressEvent(self, e):
        if e.key() == Qt.Key.Key_0:
            self.fit()
        elif e.key() in (Qt.Key.Key_Left, Qt.Key.Key_Right) and self.left and self.right:
            step = self._image_rect().width() * 0.05
            self._set_split_from_x(self._split_x() + (-step if e.key() == Qt.Key.Key_Left else step))
            self.update()
        else:
            super().keyPressEvent(e)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, self._current_scale() < 2.0)
        view = self._view()
        p.setClipRect(view)
        rect = self._image_rect()
        sx = self._split_x()
        if self.left is not None:
            p.save()
            if self.right is not None:
                p.setClipRect(QRectF(view.x(), view.y(), sx - view.x(), view.height()), Qt.ClipOperation.IntersectClip)
            p.drawPixmap(rect, self.left, QRectF(self.left.rect()))
            p.restore()
        if self.right is not None:
            p.save()
            if self.left is not None:
                p.setClipRect(QRectF(sx, view.y(), view.right() - sx, view.height()), Qt.ClipOperation.IntersectClip)
            p.drawPixmap(rect, self.right, QRectF(self.right.rect()))
            p.restore()
        p.setClipping(False)
        if self.left is not None and self.right is not None:
            vis = self._visible()
            p.fillRect(QRectF(sx - 1, vis.y(), 2, vis.height()), theme.qc(theme.AMBER, 0.95))
            hy = vis.center().y()
            p.setBrush(theme.qc(theme.AMBER))
            p.setPen(Qt.PenStyle.NoPen)
            p.drawRoundedRect(QRectF(sx - 7, hy - 22, 14, 44), 7, 7)
            p.setPen(QPen(theme.qc(theme.AMBER_TEXT, 0.7), 1.4))
            for dy in (-6, 0, 6):
                p.drawLine(QPointF(sx - 3, hy + dy), QPointF(sx + 3, hy + dy))
        vis = self._visible()
        self._chip(p, QPointF(vis.x() + 12, vis.y() + 12), self.left_label if self.left else self.right_label, False)
        if self.left is not None and self.right is not None:
            self._chip(p, QPointF(vis.right() - 12, vis.y() + 12), self.right_label, True)
        p.end()

    def _chip(self, p, at, text, right_align):
        p.setFont(theme.font(theme.SIZE_XS, 600))
        fm = p.fontMetrics()
        w = fm.horizontalAdvance(text) + 22
        r = QRectF(at.x() - w if right_align else at.x(), at.y(), w, 26)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(theme.qc("#06121A", 0.6))
        p.drawRoundedRect(r, 13, 13)
        p.setPen(theme.qc(theme.PLAINTEXT))
        p.drawText(r, Qt.AlignmentFlag.AlignCenter, text)


class CompareView(OverlayLayer):
    HEADER = 52

    def __init__(self, root, left_pixmap, right_pixmap, left_label="Original", right_label="Result"):
        super().__init__(root, dim=0.55)
        self.stage = _Stage(left_pixmap, right_pixmap, left_label, right_label, self)
        self.btn_close = IconButton("close", "Close (Esc)", size=34, parent=self)
        self.btn_close.clicked.connect(self.close_layer)
        both = left_pixmap is not None and right_pixmap is not None
        self._hint = ("Drag the handle to compare. Scroll to zoom, drag to pan, 0 to fit." if both
                      else "Scroll to zoom, drag to pan, 0 to fit.")
        self._card = QRectF()

    def relayout(self):
        m = 36
        self._card = QRectF(self.rect()).adjusted(m, 56, -m, -m)
        c = self._card.toRect()
        self.stage.setGeometry(c.adjusted(0, self.HEADER, 0, -6))
        self.btn_close.move(c.right() - self.btn_close.width() - 8, c.top() + (self.HEADER - self.btn_close.height()) // 2)

    def open(self):
        super().open()
        self.stage.setFocus()
        _Fader.fade(self.stage, 0.0, 1.0, theme.D_SHEET)

    def mousePressEvent(self, e):
        # clicking the dimmed area outside the card closes the preview
        if not self._card.contains(e.position()):
            self.close_layer()

    def paintEvent(self, e):
        super().paintEvent(e)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        card = self._card if not self._card.isNull() else QRectF(self.rect())
        paint_shadow(p, card, theme.R_PANEL)
        paint_glass(p, self, card, theme.R_PANEL, theme.TINT_RAISED)
        p.setFont(theme.font(theme.SIZE_XS))
        p.setPen(theme.qc(theme.HAZE))
        p.drawText(QRectF(card.x() + 20, card.y(), card.width() - 100, self.HEADER),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self._hint)
        p.setPen(QPen(theme.qc(theme.FROST, 0.08), 1))
        p.drawLine(int(card.left() + 16), int(card.top() + self.HEADER), int(card.right() - 16), int(card.top() + self.HEADER))
        p.end()
