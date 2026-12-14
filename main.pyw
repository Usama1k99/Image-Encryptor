"""
XOR Image Encryptor
"""
import multiprocessing
import os
import sys


def base_dir() -> str:
    # PyInstaller onedir puts data files next to the bundled modules (sys._MEIPASS)
    return getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))


def install_error_log():
    """Log unexpected UI errors instead of letting PyQt6 abort the app (its default when
    sys.excepthook is untouched). Errors go to ImageEncryptor-errors.log in the temp folder."""
    import tempfile
    import traceback

    log_path = os.path.join(tempfile.gettempdir(), "ImageEncryptor-errors.log")

    def hook(exc_type, exc, tb):
        text = "".join(traceback.format_exception(exc_type, exc, tb))
        try:
            with open(log_path, "a", encoding="utf-8") as f:
                f.write(text + "\n")
        except OSError:
            pass
        if sys.stderr:
            sys.stderr.write(text)

    sys.excepthook = hook


def selftest() -> int:
    """`ImageEncryptor.exe --selftest`: checks a packaged build end to end without showing a window.
    Encrypts and decrypts a generated image through the real worker process and compares the
    result with calling the core directly. Exit code 0 = pass. Result also written to
    ImageEncryptor-selftest.txt in the temp folder (the windowed exe has no console)."""
    import tempfile
    import time

    import numpy as np
    from PIL import Image
    from PyQt6.QtCore import QCoreApplication, QEventLoop, QTimer

    import imgxor
    from ui.worker import CoreRunner

    app = QCoreApplication(sys.argv)  # no window, no platform plugin needed
    y, x = np.mgrid[0:61, 0:47]
    img = Image.fromarray(np.stack([(x * 7) % 256, (y * 5) % 256, (x ^ y) % 256], -1).astype("uint8"), "RGB")
    key = "[17,203,5,88,140,251,0,64,9,199]"
    runner = CoreRunner()
    out = {}
    runner.finished.connect(lambda res, prev, secs: out.update(img=res))
    runner.failed.connect(lambda msg: out.update(err=msg))

    def wait():
        t0 = time.time()
        while "img" not in out and "err" not in out and time.time() - t0 < 60:
            loop = QEventLoop()
            QTimer.singleShot(30, loop.quit)
            loop.exec()

    lines = []
    runner.run("encrypt", img, key)
    wait()
    enc = out.pop("img", None)
    ok_enc = enc is not None and enc.tobytes() == imgxor.encrypt_image(img, key).tobytes()
    lines.append(f"encrypt via worker matches core: {ok_enc} {out.get('err', '')}")
    if enc is not None:
        runner.run("decrypt", enc, key)
        wait()
    dec = out.pop("img", None)
    ok_dec = dec is not None and dec.tobytes() == img.tobytes()
    lines.append(f"decrypt round trip: {ok_dec} {out.get('err', '')}")
    from glasskit import theme
    fonts = sorted(f for f in os.listdir(theme.resource_dir()) if f.endswith(".ttf")) \
        if os.path.isdir(theme.resource_dir()) else []
    icon = os.path.exists(os.path.join(base_dir(), "img", "enc.ico"))
    lines.append(f"fonts bundled: {fonts}")
    lines.append(f"icon found: {icon}")
    runner.shutdown()
    passed = ok_enc and ok_dec and len(fonts) == 3 and icon
    lines.append("PASS" if passed else "FAIL")
    with open(os.path.join(tempfile.gettempdir(), "ImageEncryptor-selftest.txt"), "w") as f:
        f.write("\n".join(lines) + "\n")
    return 0 if passed else 1


def main():
    # Qt is imported here, not at module level, so the core worker process
    # (multiprocessing "spawn" re-imports this file) never loads Qt.
    from PyQt6.QtCore import Qt
    from PyQt6.QtWidgets import QApplication

    from glasskit import theme
    from encryptor import ImageEncryptor

    install_error_log()

    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setApplicationName("Image Encryptor")
    app.setStyle("Fusion")
    theme.load_fonts()
    app.setFont(theme.font(theme.SIZE_S))
    app.setStyleSheet(theme.stylesheet())

    if sys.platform == "win32":
        try:  # own taskbar icon instead of python's
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("SyedUsama.ImageEncryptor")
        except Exception:
            pass

    window = ImageEncryptor(icon_path=os.path.join(base_dir(), "img", "enc.ico"))
    window.show()
    window.play_intro()
    sys.exit(app.exec())


if __name__ == "__main__":
    multiprocessing.freeze_support()
    if "--selftest" in sys.argv:
        sys.exit(selftest())
    main()
