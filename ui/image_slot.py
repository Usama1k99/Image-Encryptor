"""
ImageSlot: one image pane on the stage (original or result), with caption.

Canvas states: empty -> image -> running (cipher veil) -> settling -> image.
The original pane accepts drag-and-drop; double-click opens the compare view.
"""
import os

from PIL import Image
from PyQt6.QtCore import QRectF, QSize, Qt, QTimer, pyqtProperty, pyqtSignal
from PyQt6.QtGui import QImage, QPainter, QPainterPath, QPen, QPixmap
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QSizePolicy, QVBoxLayout, QWidget

from glasskit import GlassButton, GlassPanel, Veil, animate, theme
from glasskit.icons import draw_icon

IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".bmp", ".gif", ".tif", ".tiff", ".webp", ".ico", ".ppm", ".tga"}
PREVIEW_MAX = 1800


def pil_to_qpixmap(img: Image.Image, max_side: int = None) -> QPixmap:
    if max_side and max(img.size) > max_side:
        img = img.copy()
        img.thumbnail((max_side, max_side), Image.Resampling.BILINEAR)
    img = img.convert("RGB") if img.mode != "RGB" else img
    w, h = img.size
    data = img.tobytes()
    qimg = QImage(data, w, h, 3 * w, QImage.Format.Format_RGB888).copy()
    return QPixmap.fromImage(qimg)


def fit_rect(outer: QRectF, w: int, h: int) -> QRectF:
    if w <= 0 or h <= 0:
        return outer
    s = min(outer.width() / w, outer.height() / h)
    fw, fh = w * s, h * s
    return QRectF(outer.center().x() - fw / 2, outer.center().y() - fh / 2, fw, fh)


class ImageCanvas(QWidget):
    file_dropped = pyqtSignal(str)
    double_clicked = pyqtSignal()
    empty_clicked = pyqtSignal()

    EMPTY, IMAGE, RUNNING, SETTLING = range(4)

    def __init__(self, empty_text: str, accepts_drop: bool, parent=None):
        super().__init__(parent)
        self._accent = 0.0
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        self.setMinimumSize(260, 200)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)
        self._empty_text = empty_text
        self._accepts = accepts_drop
        self.setAcceptDrops(accepts_drop)
        self.state = self.EMPTY
        self.pixmap = None          # preview of current image
        self.source = None          # what the veil covers while running
        self.incoming = None        # result preview while settling
        self._img_size = (0, 0)
        self._cache = None
        self._cache_key = None
        self._cache_src = None
        self._progress = 0.0
        self._settle = 0.0
        self.veil = Veil()
        self._shimmer = QTimer(self, interval=110)
        self._shimmer.timeout.connect(lambda: (self.veil.shimmer(), self.update()))
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._sync_cursor()

    # -------------------------------------------------------- animatable
    def _get_accent(self): return self._accent
    def _set_accent(self, v): self._accent = v; self.update()
    accent = pyqtProperty(float, _get_accent, _set_accent)

    def _get_progress(self): return self._progress
    def _set_progress(self, v): self._progress = v; self.update()
    progress = pyqtProperty(float, _get_progress, _set_progress)

    def _get_settle(self): return self._settle
    def _set_settle(self, v): self._settle = v; self.update()
    settle = pyqtProperty(float, _get_settle, _set_settle)

    # -------------------------------------------------------- state changes
    def set_image(self, img: Image.Image):
        self._shimmer.stop()
        if img is None:
            self.pixmap = None
            self.state = self.EMPTY
            self._img_size = (0, 0)
        else:
            self.pixmap = pil_to_qpixmap(img, PREVIEW_MAX)
            self._img_size = img.size
            self.state = self.IMAGE
        self._cache = None
        self._sync_button()
        self.update()

    def start_running(self, source_pixmap: QPixmap, size):
        self.source = source_pixmap
        self._img_size = size
        self.state = self.RUNNING
        self._progress = 0.0
        self._cache = None
        if not theme.reduce_motion():
            self._shimmer.start()
        self._sync_button()
        self.update()

    def finish_running(self, img: Image.Image, preview: Image.Image = None, on_done=None):
        self.incoming = pil_to_qpixmap(preview if preview is not None else img, PREVIEW_MAX)
        self._img_size = img.size
        self.state = self.SETTLING
        self._settle = 0.0
        a = animate(self, b"settle", 1.0, theme.D_SETTLE, start=0.0)

        def done():
            self.pixmap = self.incoming
            self.incoming = self.source = None
            self.state = self.IMAGE
            self._shimmer.stop()
            self._cache = None
            self.update()
            if on_done:
                on_done()
        if a is None:
            done()
        else:
            a.finished.connect(done)

    def abort_running(self, previous: Image.Image):
        self._shimmer.stop()
        self.source = self.incoming = None
        self.set_image(previous)

    def _sync_button(self):
        self._sync_cursor()

    def _sync_cursor(self):
        if self._accepts and self.state == self.EMPTY:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
        elif self.state == self.IMAGE:
            self.setCursor(Qt.CursorShape.ArrowCursor)
            self.setToolTip("Double-click to compare and zoom")
            return
        else:
            self.unsetCursor()
        self.setToolTip("")

    def mouseReleaseEvent(self, e):
        if self._accepts and self.state == self.EMPTY and e.button() == Qt.MouseButton.LeftButton:
            self.empty_clicked.emit()

    # -------------------------------------------------------- input
    def dragEnterEvent(self, e):
        if self._accepts and self._first_image_path(e.mimeData()):
            e.acceptProposedAction()
            animate(self, b"accent", 1.0, 300)
        else:
            e.ignore()

    def dragLeaveEvent(self, e):
        animate(self, b"accent", 0.0, 300)

    def dropEvent(self, e):
        animate(self, b"accent", 0.0, 300)
        path = self._first_image_path(e.mimeData())
        if path:
            e.acceptProposedAction()
            self.file_dropped.emit(path)

    @staticmethod
    def _first_image_path(mime):
        if not mime.hasUrls():
            return None
        for url in mime.urls():
            p = url.toLocalFile()
            if p and os.path.isfile(p):
                return p
        return None

    def mouseDoubleClickEvent(self, e):
        if self.state == self.IMAGE:
            self.double_clicked.emit()

    # -------------------------------------------------------- painting
    def _scaled(self, target: QRectF) -> QPixmap:
        # key on the pixmap object itself (not id(), which Python can reuse)
        key = (int(target.width()), int(target.height()), self.devicePixelRatioF())
        if self._cache is None or self._cache_key != key or self._cache_src is not self.pixmap:
            dpr = self.devicePixelRatioF()
            self._cache = self.pixmap.scaled(QSize(int(target.width() * dpr), int(target.height() * dpr)),
                                             Qt.AspectRatioMode.IgnoreAspectRatio,
                                             Qt.TransformationMode.SmoothTransformation)
            self._cache.setDevicePixelRatio(dpr)
            self._cache_key = key
            self._cache_src = self.pixmap
        return self._cache

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        r = QRectF(self.rect())
        if self._accent > 0.001:
            pen = QPen(theme.qc(theme.AMBER, 0.9 * self._accent), 1.5, Qt.PenStyle.DashLine)
            p.setPen(pen)
            p.setBrush(theme.qc(theme.AMBER, 0.05 * self._accent))
            p.drawRoundedRect(r.adjusted(8, 8, -8, -8), 10, 10)
        self._paint(p, r)
        p.end()

    def _paint(self, p: QPainter, r: QRectF):
        inner = r.adjusted(16, 16, -16, -10)
        if self.state == self.EMPTY:
            self._paint_empty(p, r)
            return
        w, h = self._img_size
        target = fit_rect(inner, w, h)
        clip = QPainterPath()
        clip.addRoundedRect(target, 8, 8)
        p.save()
        p.setClipPath(clip)
        p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
        if self.state == self.IMAGE and self.pixmap is not None:
            p.drawPixmap(target.topLeft(), self._scaled(target))
        elif self.state == self.RUNNING:
            self.veil.paint_running(p, target, self.source, self._progress)
        elif self.state == self.SETTLING:
            self.veil.paint_settle(p, target, self.incoming, self._settle)
        p.restore()

    def _paint_empty(self, p: QPainter, r: QRectF):
        c = r.center()
        draw_icon(p, "image", QRectF(c.x() - 18, c.y() - 44, 36, 36), theme.qc(theme.HAZE, 0.75))
        p.setFont(theme.font(theme.SIZE_S))
        p.setPen(theme.qc(theme.HAZE))
        p.drawText(QRectF(r.x() + 20, c.y() + 2, r.width() - 40, 24), Qt.AlignmentFlag.AlignCenter, self._empty_text)


class ArrowLink(QWidget):
    """The small arrow between the panes; turns amber while an operation runs."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setFixedWidth(36)
        self._active = 0.0

    def _get(self): return self._active
    def _set(self, v): self._active = v; self.update()
    active = pyqtProperty(float, _get, _set)

    def set_active(self, on: bool):
        animate(self, b"active", 1.0 if on else 0.0, 240)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        col = theme.qc(theme.HAZE, 0.6)
        if self._active > 0:
            a = theme.qc(theme.AMBER)
            col.setRedF(col.redF() + (a.redF() - col.redF()) * self._active)
            col.setGreenF(col.greenF() + (a.greenF() - col.greenF()) * self._active)
            col.setBlueF(col.blueF() + (a.blueF() - col.blueF()) * self._active)
            col.setAlphaF(0.6 + 0.4 * self._active)
        draw_icon(p, "arrow", QRectF(self.width() / 2 - 10, self.height() / 2 - 30, 20, 20), col)
        p.end()


class ImageSlot(GlassPanel):
    """One glass card: image canvas on top, footer with caption (left) and this image's actions (right)."""

    def __init__(self, empty_text: str, accepts_drop: bool, parent=None):
        super().__init__(parent, level="normal", radius=theme.R_PANEL)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(0)
        self.canvas = ImageCanvas(empty_text, accepts_drop)
        lay.addWidget(self.canvas, 1)
        self.footer = QWidget()
        self.footer.setFixedHeight(64)
        fl = QHBoxLayout(self.footer)
        fl.setContentsMargins(18, 8, 10, 10)
        fl.setSpacing(4)
        cap = QVBoxLayout()
        cap.setSpacing(1)
        self.title = QLabel(" ")
        self.title.setFont(theme.font(theme.SIZE_S, 600))
        self.title.setStyleSheet(f"color:{theme.PLAINTEXT}; background:transparent;")
        self.meta = QLabel(" ")
        self.meta.setFont(theme.font(theme.SIZE_XS))
        self.meta.setStyleSheet(f"color:{theme.HAZE}; background:transparent;")
        for l in (self.title, self.meta):
            l.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        cap.addStretch(1)
        cap.addWidget(self.title)
        cap.addWidget(self.meta)
        cap.addStretch(1)
        fl.addLayout(cap, 1)
        self.actions = QHBoxLayout()
        self.actions.setSpacing(2)
        fl.addLayout(self.actions)
        lay.addWidget(self.footer)
        self._full_title = ""

    def add_action(self, w):
        self.actions.addWidget(w)
        return w

    def paint_content(self, p, r):
        # hairline between image and footer
        y = r.bottom() - self.footer.height() + 0.5
        p.setPen(QPen(theme.qc(theme.FROST, 0.08), 1))
        p.drawLine(int(r.left() + 16), int(y), int(r.right() - 16), int(y))

    def set_caption(self, title: str, meta: str = ""):
        self._full_title = title or ""
        self.meta.setText(meta or " ")
        self._elide()

    def _elide(self):
        fm = self.title.fontMetrics()
        avail = max(60, self.title.width() - 4)
        self.title.setText(fm.elidedText(self._full_title or " ", Qt.TextElideMode.ElideMiddle, avail))
        self.title.setToolTip(self._full_title if fm.horizontalAdvance(self._full_title) > avail else "")

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self._elide()
