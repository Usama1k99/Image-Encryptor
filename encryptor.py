"""
Image Encryptor: PyQt6 "Frosted cipher" UI (see UI_OVERHAUL_PLAN.md).

UI only. The encryption core (imgxor.py / utils.py) is called exactly as
before, in a background process (ui/worker.py), so the window never freezes.
"""
import os
import subprocess
import sys
import tempfile

import PIL
from PIL import Image
from PyQt6.QtCore import QByteArray, QPoint, Qt, QTimer
from PyQt6.QtGui import QAction, QIcon, QKeySequence, QShortcut
from PyQt6.QtWidgets import (QApplication, QFileDialog, QHBoxLayout, QLabel, QMenu, QSizePolicy, QVBoxLayout,
                             QWidget)

from glasskit import (Backdrop, EdgeResizer, GlassButton, GlassPanel, IconButton, Popover, SmoothProgress,
                      TitleBar, ToastHost, animate, theme)
from glasskit.controls import Segmented, style_menu
from glasskit.overlay import _Fader
from ui.compare_view import CompareView
from ui.image_slot import ArrowLink, ImageSlot, pil_to_qpixmap
from ui.key_field import KeyField
from ui.worker import CoreRunner

WINDOW_TITLE = "Image Encryptor - App by Syed Usama"

# What the app is doing *after* each stage the core reports (plan §7.1)
NEXT_STAGE = {
    "encrypt": {"start": "Reading key", "key": "Preparing pixels", "read": "Scrambling pixels",
                "scramble": "Applying key", "xor": "Building image"},
    "decrypt": {"start": "Reading key", "key": "Reading pixels", "read": "Applying key",
                "xor": "Unscrambling pixels", "unscramble": "Building image"},
}
MILESTONES = {"encrypt": [0.05, 0.15, 0.60, 0.90, 1.0], "decrypt": [0.05, 0.15, 0.40, 0.90, 1.0]}
PAST = {"encrypt": "Encrypted", "decrypt": "Decrypted"}


def human_size(n: int) -> str:
    for unit in ("bytes", "KB", "MB", "GB"):
        if n < 1024 or unit == "GB":
            return f"{n:.0f} {unit}" if unit == "bytes" else f"{n:.1f} {unit}"
        n /= 1024


class ImageEncryptor(QWidget):
    def __init__(self, icon_path: str = None):
        super().__init__()
        self.setWindowFlag(Qt.WindowType.FramelessWindowHint, True)
        self.setWindowTitle(WINDOW_TITLE)
        self.icon = QIcon(icon_path) if icon_path and os.path.exists(icon_path) else QIcon()
        self.setWindowIcon(self.icon)
        self.setMinimumSize(940, 620)
        self.resize(1200, 760)

        # ---------------------------------------------------- state
        self.orig_img = None        # PIL image being worked on
        self.orig_path = None       # file it came from / was saved to (None = unsaved)
        self.res_img = None
        self.res_path = None
        self.res_op = None          # "encrypt" / "decrypt"
        self.running_op = None
        self._temp_files = set()
        self.runner = CoreRunner(self)
        self.runner.progress.connect(self._on_progress)
        self.runner.finished.connect(self._on_finished)
        self.runner.failed.connect(self._on_failed)

        self._build()
        self._shortcuts()
        self._restore_geometry()
        self._sync()
        self.resizer = EdgeResizer(self)
        QApplication.instance().installEventFilter(self.resizer)
        QTimer.singleShot(700, self.runner.warm_up)

    # ======================================================== layout
    def _build(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        self.backdrop = Backdrop(self)
        outer.addWidget(self.backdrop)

        root = QVBoxLayout(self.backdrop)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        self.titlebar = TitleBar(self, "Image Encryptor", self.icon)
        root.addWidget(self.titlebar)

        body = QVBoxLayout()
        body.setContentsMargins(28, 22, 28, 18)
        body.setSpacing(18)
        root.addLayout(body, 1)

        stage = QHBoxLayout()
        stage.setSpacing(8)
        self.slot_orig = ImageSlot("Drop an image here, or click to choose one", accepts_drop=True)
        self.slot_res = ImageSlot("Encrypted and decrypted images show up here", accepts_drop=False)
        self.arrow = ArrowLink()
        stage.addWidget(self.slot_orig, 1)
        stage.addWidget(self.arrow)
        stage.addWidget(self.slot_res, 1)
        body.addLayout(stage, 1)
        self.slot_orig.canvas.empty_clicked.connect(self.choose_image)
        self.slot_orig.canvas.file_dropped.connect(self.request_load)
        self.slot_orig.canvas.double_clicked.connect(self.open_compare)
        self.slot_res.canvas.double_clicked.connect(self.open_compare)

        # ---------------- per-image actions (everything the old app had, next to the image it acts on)
        so, sr = self.slot_orig, self.slot_res
        self.btn_choose = so.add_action(GlassButton("Choose…", "ghost", icon="folder", size="sm"))
        self.btn_save_orig = so.add_action(GlassButton("Save…", "ghost", icon="save", size="sm"))
        self.btn_view_orig = so.add_action(GlassButton("View", "ghost", icon="expand", size="sm",
                                                       menu_builder=lambda: self._view_menu("orig")))
        self.btn_use_res = sr.add_action(GlassButton("Use as original", "ghost", icon="swap-left", size="sm"))
        self.btn_save_res = sr.add_action(GlassButton("Save…", "ghost", icon="save", size="sm"))
        self.btn_view_res = sr.add_action(GlassButton("View", "ghost", icon="expand", size="sm",
                                                      menu_builder=lambda: self._view_menu("res")))
        self.btn_choose.setToolTip("Choose an image (Ctrl+O)")
        self.btn_save_res.setToolTip("Save the result as PNG (Ctrl+S)")
        self.btn_use_res.setToolTip("Move the result to the left so you can encrypt or decrypt it again")
        self.btn_choose.clicked.connect(self.choose_image)
        self.btn_save_orig.clicked.connect(self.save_original)
        self.btn_use_res.clicked.connect(self.use_result_as_input)
        self.btn_save_res.clicked.connect(self.save_result)

        # ---------------- dock: key + operations
        self.dock = GlassPanel(level="raised", floating=True, shadow_margin=22)
        self.dock.setSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Fixed)
        self.dock.setMaximumWidth(1080)
        dl = QHBoxLayout(self.dock)
        m = self.dock.contentsMargins()
        dl.setContentsMargins(m.left() + 16, m.top() + 10, m.right() + 16, m.bottom() + 10)
        dl.setSpacing(8)
        key_lbl = QLabel("Key")
        key_lbl.setFont(theme.font(theme.SIZE_S, 600))
        key_lbl.setStyleSheet(f"color:{theme.PLAINTEXT}; background:transparent;")
        dl.addWidget(key_lbl)
        dl.addSpacing(2)
        self.key_mode = Segmented(["Custom", "Random"])
        self.key_mode.setToolTip("Type your own key, or use a randomly generated one")
        self.key_mode.setAccessibleName("Key type")
        dl.addWidget(self.key_mode)
        self.key = KeyField()
        key_lbl.setBuddy(self.key.edit)
        self.key.changed.connect(lambda _: self._sync())
        self.key.copied.connect(lambda ok: self.toasts.show("Key copied" if ok else "There's no key to copy yet",
                                                            "success" if ok else "info"))
        self.key_mode.changed.connect(lambda i: self.key.set_mode("random" if i == 1 else "custom"))
        self.key.mode_changed.connect(lambda mode: self.key_mode.set_index(1 if mode == "random" else 0, emit=False))
        self.key.generated.connect(lambda: self.key_mode.set_index(1, emit=False))
        dl.addWidget(self.key, 1)
        dl.addSpacing(8)
        self.btn_encrypt = GlassButton("Encrypt", "primary", icon="lock")
        self.btn_decrypt = GlassButton("Decrypt", "secondary", icon="unlock")
        self.btn_cancel = GlassButton("Cancel", "danger")
        self.btn_cancel.hide()
        self.btn_encrypt.clicked.connect(lambda: self.run("encrypt"))
        self.btn_decrypt.clicked.connect(lambda: self.run("decrypt"))
        self.btn_cancel.clicked.connect(self.cancel)
        dl.addWidget(self.btn_encrypt)
        dl.addWidget(self.btn_decrypt)
        dl.addWidget(self.btn_cancel)
        div = QWidget()
        div.setFixedSize(1, 26)
        div.setStyleSheet("background: rgba(220,235,242,0.12);")
        dl.addSpacing(4)
        dl.addWidget(div)
        dl.addSpacing(4)
        self.btn_clear = GlassButton("Clear", "ghost", icon="trash")
        self.btn_clear.setToolTip("Clear both images and the key")
        self.btn_clear.clicked.connect(lambda: self._confirm(self.btn_clear, "Clear both images and the key?",
                                                             "Clear", self.clear, danger=True))
        dl.addWidget(self.btn_clear)

        dock_row = QHBoxLayout()
        dock_row.addStretch(1)
        dock_row.addWidget(self.dock, 100)
        dock_row.addStretch(1)
        body.addLayout(dock_row)

        # ---------------- title bar: settings
        self.btn_settings = IconButton("gear", "Settings", size=30)
        self.btn_settings.clicked.connect(self.show_settings)
        self.titlebar.add_widget(self.btn_settings)

        self.toasts = ToastHost(self.backdrop, top_offset=self.titlebar.height() + 14)
        self.progress = SmoothProgress([], self)
        self.progress.changed.connect(self._on_smooth_progress)

        self._intro_targets = [self.slot_orig, self.arrow, self.slot_res, self.dock]

    def _shortcuts(self):
        def sc(seq, fn):
            s = QShortcut(QKeySequence(seq), self)
            s.activated.connect(fn)
        sc("Ctrl+O", self.choose_image)
        sc("Ctrl+E", lambda: self.run("encrypt"))
        sc("Ctrl+D", lambda: self.run("decrypt"))
        sc("Ctrl+S", self.save_result)
        sc("Ctrl+Shift+C", self.key.copy)
        sc("Ctrl+G", self.key.generate)
        sc("Ctrl+K", lambda: self.key.setFocus(Qt.FocusReason.ShortcutFocusReason))

    # ======================================================== intro
    def play_intro(self):
        if theme.reduce_motion():
            self.backdrop.set_intro(1.0)
            return
        animate(self.backdrop, b"intro", 1.0, theme.D_LAUNCH, start=0.0)
        for i, w in enumerate(self._intro_targets):
            _Fader.fade(w, 0.0, 0.0, 0)
            QTimer.singleShot(120 + i * 90, lambda w=w: _Fader.fade(w, 0.0, 1.0, 420))

    # ======================================================== state sync
    def _sync(self):
        has_img = self.orig_img is not None
        has_key = bool(self.key.key())
        running = self.running_op is not None
        can_run = has_img and has_key and not running
        self.btn_encrypt.setEnabled(can_run)
        self.btn_decrypt.setEnabled(can_run)
        why = "" if can_run else ("Choose an image first" if not has_img else
                                  "Enter a key or generate one" if not has_key else "")
        self.btn_encrypt.setToolTip(why or "Encrypt the original (Ctrl+E)")
        self.btn_decrypt.setToolTip(why or "Decrypt the original (Ctrl+D)")
        self.btn_encrypt.setVisible(not running)
        self.btn_decrypt.setVisible(not running)
        self.btn_cancel.setVisible(running)
        self.slot_orig.canvas.setAcceptDrops(not running)

        has_res = self.res_img is not None and not running
        self.btn_choose.setEnabled(not running)
        self.btn_save_orig.setEnabled(has_img and not self.orig_path)
        self.btn_save_orig.setToolTip(f"Already saved at {self.orig_path}" if self.orig_path else
                                      "Save the original as PNG" if has_img else "Choose an image first")
        self.btn_view_orig.setEnabled(has_img)
        self.btn_use_res.setEnabled(has_res)
        self.btn_save_res.setEnabled(has_res)
        self.btn_view_res.setEnabled(has_res)
        self.btn_clear.setEnabled((has_img or has_key or self.res_img is not None) and not running)
        self.key_mode.setEnabled(not running)
        self.key.setEnabled(not running)

        if self.orig_img is None:
            self.slot_orig.set_caption("Original", "")
        else:
            w, h = self.orig_img.size
            name = os.path.basename(self.orig_path) if self.orig_path else "Original (not saved)"
            size = f", {human_size(os.path.getsize(self.orig_path))}" if self.orig_path and os.path.exists(self.orig_path) else ""
            self.slot_orig.set_caption(name, f"{w} × {h}{size}")
        if not running:
            if self.res_img is None:
                self.slot_res.set_caption("Result", "")
            else:
                w, h = self.res_img.size
                saved = os.path.basename(self.res_path) if self.res_path else "not saved yet"
                self.slot_res.set_caption(PAST[self.res_op], f"{w} × {h}, {saved}")

    # ======================================================== loading
    def has_unsaved_result(self):
        return self.res_img is not None and not self.res_path

    def choose_image(self):
        if self.running_op:
            return
        if self.has_unsaved_result():
            self._confirm(self.slot_orig.canvas, "Choose a new image? The unsaved result will be lost.",
                          "Choose image", self._pick_file)
        else:
            self._pick_file()

    def _pick_file(self):
        exts = "*.png *.jpg *.jpeg *.bmp *.gif *.tif *.tiff *.webp"
        path, _ = QFileDialog.getOpenFileName(self, "Choose an image", self._last_dir(),
                                              f"Images ({exts});;All files (*)")
        if path:
            self.load_image(path)

    def request_load(self, path):
        if self.running_op:
            return
        if self.has_unsaved_result():
            self._confirm(self.slot_orig.canvas, "Replace the images? The unsaved result will be lost.",
                          "Replace", lambda: self.load_image(path))
        else:
            self.load_image(path)

    def load_image(self, path: str):
        try:
            img = Image.open(path)
            img.load()
            img = img.convert(mode="RGB") if img.mode != "RGB" else img   # same as the original app
        except (PIL.UnidentifiedImageError, OSError, ValueError):
            self.toasts.show(f"{os.path.basename(path)} isn't an image Image Encryptor can open. "
                             "Choose a PNG, JPEG, BMP or similar file.", "error", timeout=6000)
            return
        self.orig_img, self.orig_path = img, path
        self.res_img = self.res_path = self.res_op = None
        theme.settings().setValue("last_dir", os.path.dirname(path))
        self.slot_orig.canvas.set_image(img)
        self.slot_res.canvas.set_image(None)
        self._sync()

    def _last_dir(self):
        return theme.settings().value("last_dir", os.path.expanduser("~"), type=str)

    # ======================================================== run
    def run(self, op: str):
        if self.running_op:
            return
        if self.orig_img is None:
            self.toasts.show("Choose an image first", "info")
            return
        if not self.key.key():
            self.key.shake()
            self.toasts.show("Enter a key or generate one", "error")
            return
        self.running_op = op
        self._stage = "start"
        self.progress.milestones = MILESTONES[op]
        self.progress.start()
        self.slot_res.canvas.start_running(self.slot_orig.canvas.pixmap, self.orig_img.size)
        self.arrow.set_active(True)
        self._sync()
        self._update_stage_caption(0.0)
        self.runner.run(op, self.orig_img, self.key.key())

    def _on_progress(self, stage: str, fraction: float):
        self._stage = stage
        self.progress.report(fraction)

    def _on_smooth_progress(self, v: float):
        self.slot_res.canvas.progress = v
        self._update_stage_caption(v)

    def _update_stage_caption(self, v):
        if not self.running_op:
            return
        label = NEXT_STAGE[self.running_op].get(self._stage, "Finishing")
        self.slot_res.set_caption(f"{label}…", f"{int(v * 100)}%")

    def _on_finished(self, img, preview, seconds):
        op = self.running_op
        self.progress.stop()
        self.running_op = None
        self.res_img, self.res_path, self.res_op = img, None, op
        self.arrow.set_active(False)
        self.slot_res.canvas.finish_running(img, preview)
        self._sync()
        self.toasts.show(f"{PAST[op]} in {seconds:.1f} s", "success", "Save…", self.save_result)

    def _on_failed(self, msg):
        op = self.running_op
        self.progress.stop()
        self.running_op = None
        self.arrow.set_active(False)
        self.slot_res.canvas.abort_running(self.res_img)
        self._sync()
        self.toasts.show(f"Couldn't {op} the image. {msg}", "error", timeout=7000)

    def cancel(self):
        if not self.running_op:
            return
        op = self.running_op
        self.runner.cancel()
        self.progress.stop()
        self.running_op = None
        self.arrow.set_active(False)
        self.slot_res.canvas.abort_running(self.res_img)
        self._sync()
        self.toasts.show(f"{'Encryption' if op == 'encrypt' else 'Decryption'} cancelled", "info")

    # ======================================================== saving & actions
    @staticmethod
    def _png_path(path: str) -> str:
        # same rule as the original app: always save as .png (lossless keeps encrypted data intact)
        parts = path.split(".")
        if parts[-1].lower() != "png" or len(parts) == 1:
            parts.append("png")
        return ".".join(parts)

    def _suggest_name(self, suffix):
        base = os.path.splitext(os.path.basename(self.orig_path))[0] if self.orig_path else "image"
        return os.path.join(self._last_dir(), f"{base}_{suffix}.png")

    def save_result(self):
        if self.res_img is None or self.running_op:
            if self.res_img is None and not self.running_op:
                self.toasts.show("Encrypt or decrypt an image first, then save the result", "info")
            return
        path, _ = QFileDialog.getSaveFileName(self, "Save result", self._suggest_name(PAST[self.res_op].lower()),
                                              "PNG image (*.png)")
        if not path:
            return
        path = self._png_path(path)
        try:
            self.res_img.save(path)
        except OSError as ex:
            self.toasts.show(f"Couldn't save the result. {ex}", "error", timeout=7000)
            return
        self.res_path = path
        theme.settings().setValue("last_dir", os.path.dirname(path))
        self._sync()
        self.toasts.show(f"Saved {os.path.basename(path)}", "success", "Show in folder",
                         lambda: self._reveal(path))

    def save_original(self):
        if self.orig_img is None:
            return
        if self.orig_path:
            self.toasts.show(f"The original is already saved at {self.orig_path}", "info", "Show in folder",
                             lambda: self._reveal(self.orig_path), timeout=6000)
            return
        path, _ = QFileDialog.getSaveFileName(self, "Save original", self._suggest_name("original"),
                                              "PNG image (*.png)")
        if not path:
            return
        path = self._png_path(path)
        try:
            self.orig_img.save(path)
        except OSError as ex:
            self.toasts.show(f"Couldn't save the original. {ex}", "error", timeout=7000)
            return
        self.orig_path = path
        self._sync()
        self.toasts.show(f"Saved {os.path.basename(path)}", "success", "Show in folder",
                         lambda: self._reveal(path))

    def use_result_as_input(self):
        if self.res_img is None or self.running_op:
            return
        # same behaviour as the original "Select resultant image"
        self.orig_img, self.orig_path = self.res_img, self.res_path
        self.res_img = self.res_path = self.res_op = None
        self.slot_orig.canvas.set_image(self.orig_img)
        self.slot_res.canvas.set_image(None)
        self._sync()
        self.toasts.show("The result is now the original", "info")

    def clear(self):
        if self.running_op:
            self.cancel()
        self.orig_img = self.orig_path = self.res_img = self.res_path = self.res_op = None
        self.slot_orig.canvas.set_image(None)
        self.slot_res.canvas.set_image(None)
        self.key.clear()
        self._cleanup_temp()
        self._sync()
        self.toasts.show("Cleared", "info")

    def open_in_viewer(self, which: str):
        img = self.orig_img if which == "orig" else self.res_img
        path = self.orig_path if which == "orig" else self.res_path
        if img is None:
            return
        if not path:
            fd, path = tempfile.mkstemp(prefix="ImageEncryptor_", suffix=".png")
            os.close(fd)
            img.save(path)
            self._temp_files.add(path)
        try:
            os.startfile(path)
        except OSError as ex:
            self.toasts.show(f"Couldn't open the image viewer. {ex}", "error")

    def open_compare(self):
        if self.orig_img is None and self.res_img is None:
            return
        left = pil_to_qpixmap(self.orig_img) if self.orig_img is not None else None
        right = pil_to_qpixmap(self.res_img) if self.res_img is not None and not self.running_op else None
        view = CompareView(self.backdrop, left, right, "Original", PAST.get(self.res_op, "Result"))
        self.backdrop.set_animating(False)
        view.closed.connect(lambda: self.backdrop.set_animating(True))
        view.open()

    @staticmethod
    def _reveal(path):
        if sys.platform == "win32":
            subprocess.Popen(["explorer", "/select,", os.path.normpath(path)])

    def _confirm(self, anchor, message, confirm_text, on_confirm, danger=False):
        Popover(self.backdrop, anchor, message, confirm_text, on_confirm, danger=danger).open()

    # ======================================================== menus
    def _view_menu(self, which):
        menu = QMenu(self)
        has = (self.orig_img if which == "orig" else self.res_img) is not None
        both = self.orig_img is not None and self.res_img is not None and not self.running_op
        a = menu.addAction("Compare and zoom")
        a.setEnabled(has and not self.running_op)
        a.triggered.connect(self.open_compare)
        if both:
            a.setText("Compare original and result")
        b = menu.addAction("Open in image viewer")
        b.setEnabled(has and not (which == "res" and self.running_op))
        b.triggered.connect(lambda: self.open_in_viewer(which))
        path = self.orig_path if which == "orig" else self.res_path
        c = menu.addAction("Show in folder")
        c.setEnabled(bool(path))
        c.triggered.connect(lambda: self._reveal(path))
        return menu

    def show_settings(self):
        menu = style_menu(QMenu(self))
        rm = menu.addAction("Reduce motion")
        rm.setCheckable(True)
        rm.setChecked(theme.reduce_motion())
        rm.triggered.connect(lambda checked=False: self._toggle_motion())
        menu.addSeparator()
        keys = menu.addMenu("Keyboard shortcuts")
        style_menu(keys)
        for k, v in (("Ctrl+O", "Choose image"), ("Ctrl+E", "Encrypt"), ("Ctrl+D", "Decrypt"),
                     ("Ctrl+S", "Save result"), ("Ctrl+G", "New random key"), ("Ctrl+K", "Focus key"),
                     ("Ctrl+Shift+C", "Copy key"), ("Esc", "Close overlays")):
            act = keys.addAction(f"{v}\t{k}")
            act.setEnabled(False)
        menu.adjustSize()
        menu.exec(self.btn_settings.mapToGlobal(QPoint(self.btn_settings.width() - menu.sizeHint().width(),
                                                       self.btn_settings.height())))

    def _toggle_motion(self):
        theme.set_reduce_motion(not theme.settings().value("reduce_motion", False, type=bool))
        self.backdrop.set_animating(True)
        self.toasts.show("Reduced motion on" if theme.reduce_motion() else "Reduced motion off", "info")

    # ======================================================== window events
    def changeEvent(self, e):
        if e.type() == e.Type.WindowStateChange:
            self.titlebar.sync_state()
            self.backdrop.set_animating(not self.isMinimized())
        elif e.type() == e.Type.ActivationChange:
            self.backdrop.window_focus_changed(self.isActiveWindow())
        super().changeEvent(e)

    def resizeEvent(self, e):
        super().resizeEvent(e)
        self.toasts.relayout()

    def _restore_geometry(self):
        g = theme.settings().value("geometry", None)
        if isinstance(g, QByteArray) and not g.isEmpty():
            self.restoreGeometry(g)

    def _cleanup_temp(self):
        for p in list(self._temp_files):
            try:
                os.remove(p)
            except OSError:
                pass
        self._temp_files.clear()

    def closeEvent(self, e):
        theme.settings().setValue("geometry", self.saveGeometry())
        self.runner.shutdown()
        self._cleanup_temp()
        super().closeEvent(e)
