"""
Frameless window chrome: a glass title bar (drag, Aero snap, double-click
maximize, min/max/close) and edge resizing via QWindow.startSystemResize.
"""
from PyQt6.QtCore import QEvent, QObject, QPoint, QRectF, Qt
from PyQt6.QtGui import QIcon, QPainter, QPen
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QWidget

from . import theme
from .controls import IconButton, _AnimatedButton
from .icons import draw_icon

TITLE_H = 44
EDGE = 6


class _WinButton(_AnimatedButton):
    def __init__(self, icon, tooltip, danger=False, parent=None):
        super().__init__(parent)
        self._icon = icon
        self._danger = danger
        self.setToolTip(tooltip)
        self.setAccessibleName(tooltip)
        self.setFixedSize(46, TITLE_H)
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)

    def set_icon(self, name):
        self._icon = name
        self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        if self._hover > 0.01:
            col = theme.qc(theme.FAULT, 0.85 * self._hover) if self._danger else theme.qc(theme.FROST, 0.10 * self._hover)
            p.fillRect(self.rect(), col)
        c = theme.qc(theme.PLAINTEXT, 0.75 + 0.25 * self._hover)
        draw_icon(p, self._icon, QRectF(self.width() / 2 - 8, self.height() / 2 - 8, 16, 16), c)
        p.end()


class TitleBar(QWidget):
    def __init__(self, window: QWidget, title: str, icon: QIcon = None):
        super().__init__(window)
        self.win = window
        self.setFixedHeight(TITLE_H)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground, True)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(14, 0, 0, 0)
        lay.setSpacing(10)
        self.icon_lbl = QLabel()
        if icon is not None and not icon.isNull():
            self.icon_lbl.setPixmap(icon.pixmap(18, 18))
        lay.addWidget(self.icon_lbl)
        self.title = QLabel(title)
        self.title.setFont(theme.font(theme.SIZE_S, 600))
        self.title.setStyleSheet(f"color:{theme.PLAINTEXT}; background:transparent;")
        lay.addWidget(self.title)
        lay.addStretch(1)
        self.extra = QHBoxLayout()
        self.extra.setSpacing(2)
        lay.addLayout(self.extra)
        lay.addSpacing(6)
        self.btn_min = _WinButton("minimize", "Minimize")
        self.btn_max = _WinButton("maximize", "Maximize")
        self.btn_close = _WinButton("close", "Close", danger=True)
        for b in (self.btn_min, self.btn_max, self.btn_close):
            lay.addWidget(b)
        self.btn_min.clicked.connect(window.showMinimized)
        self.btn_max.clicked.connect(self.toggle_max)
        self.btn_close.clicked.connect(window.close)

    def add_widget(self, w):
        self.extra.addWidget(w)

    def toggle_max(self):
        if self.win.isMaximized():
            self.win.showNormal()
        else:
            self.win.showMaximized()

    def sync_state(self):
        m = self.win.isMaximized()
        self.btn_max.set_icon("restore" if m else "maximize")
        self.btn_max.setToolTip("Restore" if m else "Maximize")

    def mousePressEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            h = self.win.windowHandle()
            if h is not None:
                h.startSystemMove()
        super().mousePressEvent(e)

    def mouseDoubleClickEvent(self, e):
        if e.button() == Qt.MouseButton.LeftButton:
            self.toggle_max()

    def paintEvent(self, e):
        p = QPainter(self)
        p.setPen(QPen(theme.qc(theme.FROST, 0.08), 1))
        p.drawLine(0, self.height() - 1, self.width(), self.height() - 1)
        p.end()


class EdgeResizer(QObject):
    """App-wide event filter: resize a frameless window from its edges."""

    def __init__(self, window: QWidget):
        super().__init__(window)
        self.win = window

    def _edges(self, pos: QPoint):
        if self.win.isMaximized() or self.win.isFullScreen():
            return Qt.Edge(0)
        r = self.win.rect()
        edges = Qt.Edge(0)
        if pos.x() <= EDGE:
            edges |= Qt.Edge.LeftEdge
        if pos.x() >= r.width() - EDGE:
            edges |= Qt.Edge.RightEdge
        if pos.y() <= EDGE:
            edges |= Qt.Edge.TopEdge
        if pos.y() >= r.height() - EDGE:
            edges |= Qt.Edge.BottomEdge
        return edges

    _CURSORS = {
        Qt.Edge.LeftEdge: Qt.CursorShape.SizeHorCursor, Qt.Edge.RightEdge: Qt.CursorShape.SizeHorCursor,
        Qt.Edge.TopEdge: Qt.CursorShape.SizeVerCursor, Qt.Edge.BottomEdge: Qt.CursorShape.SizeVerCursor,
    }

    def eventFilter(self, obj, e):
        t = e.type()
        if t not in (QEvent.Type.MouseMove, QEvent.Type.MouseButtonPress, QEvent.Type.HoverMove):
            return False
        if not isinstance(obj, QWidget) or obj.window() is not self.win:
            return False
        gp = e.globalPosition().toPoint() if hasattr(e, "globalPosition") else None
        if gp is None:
            return False
        edges = self._edges(self.win.mapFromGlobal(gp))
        if t == QEvent.Type.MouseButtonPress and edges and e.button() == Qt.MouseButton.LeftButton:
            self.win.windowHandle().startSystemResize(edges)
            return True
        if t in (QEvent.Type.MouseMove, QEvent.Type.HoverMove) and e.buttons() == Qt.MouseButton.NoButton:
            if edges in (Qt.Edge.LeftEdge | Qt.Edge.TopEdge, Qt.Edge.RightEdge | Qt.Edge.BottomEdge):
                self.win.setCursor(Qt.CursorShape.SizeFDiagCursor)
            elif edges in (Qt.Edge.RightEdge | Qt.Edge.TopEdge, Qt.Edge.LeftEdge | Qt.Edge.BottomEdge):
                self.win.setCursor(Qt.CursorShape.SizeBDiagCursor)
            elif edges in self._CURSORS:
                self.win.setCursor(self._CURSORS[edges])
            else:
                self.win.unsetCursor()
        return False
