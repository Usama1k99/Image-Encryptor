"""
KeyField: one control for the encryption key (replaces the old random/custom
radio buttons, Show/Hide and "copy key to clipboard" buttons).

- masked mono input
- eye: show / hide
- copy: copy key
- dice: generate a random key; the field then shows it as locked
- typing while locked replaces the random key (like the old "Use custom key")
"""
from PyQt6.QtCore import QPointF, QRectF, Qt, pyqtProperty, pyqtSignal, QEasingCurve, QPropertyAnimation, QPoint
from PyQt6.QtGui import QKeyEvent, QPainter, QPen
from PyQt6.QtWidgets import QHBoxLayout, QLineEdit, QWidget

import utils
from glasskit import IconButton, animate, theme
from glasskit.controls import RING
from glasskit.icons import draw_icon

KEY_LENGTH = 30  # same as the original app


class KeyField(QWidget):
    changed = pyqtSignal(str)
    copied = pyqtSignal(bool)        # True when something was copied
    generated = pyqtSignal()
    mode_changed = pyqtSignal(str)   # "random" / "custom", when the field itself switches mode

    def __init__(self, parent=None):
        super().__init__(parent)
        self._ring = 0.0
        self._error = 0.0
        self._locked = False
        self.setMinimumWidth(320)
        self.setFixedHeight(40 + 2 * RING)
        lay = QHBoxLayout(self)
        lay.setContentsMargins(RING + 14, RING, RING + 4, RING)
        lay.setSpacing(0)
        self.lock_spacer = QWidget()
        self.lock_spacer.setFixedWidth(0)
        lay.addWidget(self.lock_spacer)
        self.edit = QLineEdit()
        self.edit.setFont(theme.font(theme.SIZE_S, mono=True))
        self.edit.setEchoMode(QLineEdit.EchoMode.Password)
        self.edit.setPlaceholderText("Type your key")
        self.edit.setAccessibleName("Encryption key")
        self.edit.textChanged.connect(self._on_text)
        self.edit.installEventFilter(self)
        lay.addWidget(self.edit, 1)
        self.btn_eye = IconButton("eye", "Show key", size=30)
        self.btn_copy = IconButton("copy", "Copy key", size=30)
        self.btn_dice = IconButton("dice", "New random key (Ctrl+G)", size=30)
        for b in (self.btn_eye, self.btn_copy, self.btn_dice):
            lay.addWidget(b)
        self.btn_eye.clicked.connect(self.toggle_visible)
        self.btn_copy.clicked.connect(self.copy)
        self.btn_dice.clicked.connect(self.generate)
        self.btn_dice.hide()
        self.setFocusProxy(self.edit)
        self._sync_font()

    # ---------------------------------------------------------- api
    def key(self) -> str:
        return self.edit.text()

    def is_locked(self) -> bool:
        return self._locked

    def mode(self) -> str:
        return "random" if self._locked else "custom"

    def set_mode(self, mode: str):
        """Random = original rng_key(); Custom = original cstm_key() (unlock and clear a random key)."""
        if mode == "random":
            self.generate()
        elif self._locked:
            self._set_locked(False)
            self.edit.clear()
            self.edit.setFocus(Qt.FocusReason.OtherFocusReason)
        else:
            self.edit.setFocus(Qt.FocusReason.OtherFocusReason)

    def clear(self):
        self._set_locked(False)
        self.edit.clear()
        if self.edit.echoMode() != QLineEdit.EchoMode.Password:
            self.toggle_visible()

    def toggle_visible(self):
        show = self.edit.echoMode() == QLineEdit.EchoMode.Password
        self.edit.setEchoMode(QLineEdit.EchoMode.Normal if show else QLineEdit.EchoMode.Password)
        self.btn_eye.set_icon("eye-off" if show else "eye")
        self.btn_eye.setToolTip("Hide key" if show else "Show key")

    def copy(self):
        from PyQt6.QtWidgets import QApplication
        k = self.key()
        if k:
            QApplication.clipboard().setText(k)
        self.copied.emit(bool(k))

    def generate(self):
        # identical to the original rng_key()
        random_key = utils.get_compact_key(str(utils.random_KeyGen(KEY_LENGTH)))
        self._set_locked(False)
        self.edit.setText(random_key)
        self._set_locked(True)
        self.generated.emit()

    def shake(self):
        animate(self, b"error", 1.0, 120)
        start = self.pos()
        a = QPropertyAnimation(self, b"pos", self)
        a.setDuration(theme.dur(theme.D_ERROR))
        for t, dx in ((0.0, 0), (0.15, -4), (0.35, 4), (0.55, -4), (0.75, 4), (1.0, 0)):
            a.setKeyValueAt(t, start + QPoint(dx, 0))
        self._shake_anim = a
        a.start()
        from PyQt6.QtCore import QTimer
        QTimer.singleShot(1600, lambda: animate(self, b"error", 0.0, 300))
        self.edit.setFocus(Qt.FocusReason.ShortcutFocusReason)

    # ---------------------------------------------------------- internals
    def _set_locked(self, on: bool):
        self._locked = on
        self.edit.setReadOnly(on)
        self.lock_spacer.setFixedWidth(26 if on else 0)
        self.edit.setToolTip("Random key. Start typing to replace it with your own." if on else "")
        self.btn_dice.setVisible(on)
        self.update()

    def _on_text(self, t):
        self._sync_font()
        self.changed.emit(t)

    def _sync_font(self):
        # keys are code (mono); the placeholder is a sentence (UI font)
        f = theme.font(theme.SIZE_S, mono=bool(self.edit.text()))
        if self.edit.font().family() != f.family():
            self.edit.setFont(f)

    def eventFilter(self, obj, e):
        if obj is self.edit:
            if e.type() == e.Type.FocusIn:
                animate(self, b"ring", 1.0, theme.D_FOCUS)
            elif e.type() == e.Type.FocusOut:
                animate(self, b"ring", 0.0, theme.D_FOCUS)
            elif e.type() == e.Type.KeyPress and self._locked:
                ke: QKeyEvent = e
                mods = ke.modifiers() & ~Qt.KeyboardModifier.ShiftModifier
                editing = ke.key() in (Qt.Key.Key_Backspace, Qt.Key.Key_Delete)
                typing = bool(ke.text()) and ke.text().isprintable() and not mods
                if editing or typing:
                    # same as the original "Use custom key": unlock and clear
                    self._set_locked(False)
                    self.edit.clear()
                    if typing:
                        self.edit.insert(ke.text())
                    self.mode_changed.emit("custom")
                    return True
        return False

    def _get_ring(self): return self._ring
    def _set_ring(self, v): self._ring = v; self.update()
    ring = pyqtProperty(float, _get_ring, _set_ring)

    def _get_error(self): return self._error
    def _set_error(self, v): self._error = v; self.update()
    error = pyqtProperty(float, _get_error, _set_error)

    def paintEvent(self, e):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        body = QRectF(self.rect()).adjusted(RING, RING, -RING, -RING)
        rad = theme.R_CONTROL
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(theme.qc("#06121A", 0.35))
        p.drawRoundedRect(body, rad, rad)
        p.setPen(QPen(theme.qc(theme.FROST, 0.16), 1))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawRoundedRect(body.adjusted(0.5, 0.5, -0.5, -0.5), rad, rad)
        if self._ring > 0.01:
            p.setPen(QPen(theme.qc(theme.AMBER, 0.9 * self._ring), 2))
            p.drawRoundedRect(body.adjusted(-2, -2, 2, 2), rad + 2, rad + 2)
        if self._error > 0.01:
            p.setPen(QPen(theme.qc(theme.FAULT, self._error), 2))
            p.drawLine(QPointF(body.left() + rad, body.bottom() - 1), QPointF(body.right() - rad, body.bottom() - 1))
        if self._locked:
            draw_icon(p, "lock", QRectF(body.x() + 12, body.center().y() - 8, 16, 16), theme.qc(theme.AMBER, 0.9))
        p.end()
