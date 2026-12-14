"""
UI smoke test (run directly, not via pytest, because the core runs in a spawned process):

    python tests/ui_smoke.py [--shots DIR] [--image PATH]

Drives the real window: load image -> encrypt -> verify against the core ->
use result as original -> decrypt -> verify round trip -> cancel path -> clear.
Saves screenshots of each state when --shots is given. Exit code 0 = pass.
"""
import argparse
import hashlib
import os
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
sys.path.insert(0, ROOT)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--shots")
    ap.add_argument("--image", default=os.path.join(HERE, "fixtures", "square_101.png"))
    ap.add_argument("--big", action="store_true", help="also test cancel on a large generated image")
    args = ap.parse_args()

    from PIL import Image
    from PyQt6.QtCore import QEventLoop, QTimer
    from PyQt6.QtWidgets import QApplication

    import imgxor
    from encryptor import ImageEncryptor
    from glasskit import theme

    app = QApplication(sys.argv)
    theme.load_fonts()
    app.setFont(theme.font(theme.SIZE_S))
    app.setStyleSheet(theme.stylesheet())
    w = ImageEncryptor(os.path.join(ROOT, "img", "enc.ico"))
    w.resize(1200, 760)
    w.show()
    w.play_intro()

    def pump(ms):
        loop = QEventLoop()
        QTimer.singleShot(ms, loop.quit)
        loop.exec()

    def wait_until(cond, timeout=60.0):
        t0 = time.time()
        while not cond():
            pump(30)
            if time.time() - t0 > timeout:
                raise TimeoutError("condition not met")

    def shot(name):
        if args.shots:
            os.makedirs(args.shots, exist_ok=True)
            w.grab().save(os.path.join(args.shots, f"{name}.png"))

    def sha(img):
        return hashlib.sha256(img.convert("RGB").tobytes()).hexdigest()

    failures = []
    errors = []

    def hook(t, v, tb):
        import traceback
        errors.append("".join(traceback.format_exception(t, v, tb)))
    sys.excepthook = hook  # also stops PyQt6 from aborting, so errors are reported, not crashes

    def step(name):
        if os.environ.get("SMOKE_STEPS"):
            print("  ..", name, flush=True)

    def check(cond, msg):
        print(("PASS " if cond else "FAIL ") + msg)
        if not cond:
            failures.append(msg)

    pump(900)
    shot("01_empty")
    check(not w.btn_encrypt.isEnabled(), "encrypt disabled with no image")

    w.load_image(args.image)
    pump(200)
    check(w.orig_img is not None, "image loaded")
    check(not w.btn_encrypt.isEnabled(), "encrypt disabled with no key")
    w.key.generate()
    check(w.key.is_locked() and w.key.key().startswith("["), "random key generated and locked")
    check(w.btn_encrypt.isEnabled(), "encrypt enabled with image + key")
    shot("02_loaded")

    key = w.key.key()
    original = Image.open(args.image).convert("RGB")
    w.run("encrypt")
    pump(60)
    shot("03_running")
    wait_until(lambda: w.running_op is None)
    pump(900)
    shot("04_encrypted")
    check(w.res_img is not None and sha(w.res_img) == sha(imgxor.encrypt_image(original, key)),
          "UI encrypt output == core output")

    step("use result as original")
    w.use_result_as_input()
    step("pump")
    pump(100)
    step("run decrypt")
    w.run("decrypt")
    step("wait decrypt")
    wait_until(lambda: w.running_op is None)
    step("decrypt finished")
    pump(900)
    shot("05_decrypted")
    check(w.res_img is not None and sha(w.res_img) == sha(original), "decrypt round trip restores original")

    w.open_compare()
    pump(500)
    shot("06_compare")
    from ui.compare_view import CompareView
    for c in w.backdrop.findChildren(CompareView):
        c.close_layer()
    pump(400)

    w.show_settings  # menu is modal; just make sure it exists
    w._confirm(w.btn_clear, "Clear both images and the key?", "Clear", w.clear, danger=True)
    pump(400)
    shot("07_confirm")
    from glasskit import Popover
    pops = w.backdrop.findChildren(Popover)
    check(len(pops) == 1, "clear asks for confirmation")
    pops[0]._ok.click()
    pump(600)
    check(w.orig_img is None and w.key.key() == "", "clear resets everything")
    shot("08_cleared")

    w.key.edit.setText("")
    w.load_image(args.image)
    w.run("encrypt")  # no key -> shake + toast, must not start
    pump(300)
    check(w.running_op is None, "run without key is refused")
    shot("09_no_key")

    if args.big:
        import numpy as np
        big = os.path.join(HERE, "fixtures", "_big_tmp.png")
        Image.fromarray(np.random.default_rng(0).integers(0, 255, (3000, 4000, 3), dtype=np.uint8)).save(big)
        w.load_image(big)
        w.key.generate()
        w.run("encrypt")
        pump(700)
        shot("10_big_running")
        w.cancel()
        pump(300)
        check(w.running_op is None and w.res_img is None, "cancel stops a running job")
        w.key.generate()
        t0 = time.time()
        w.run("encrypt")
        # measure UI responsiveness while the core runs
        gaps, last = [], time.time()
        while w.running_op is not None:
            pump(16)
            now = time.time()
            gaps.append(now - last)
            last = now
        check(max(gaps) < 0.25, f"UI stays responsive during 12 MP encrypt (max frame gap {max(gaps)*1000:.0f} ms, "
                                f"total {time.time()-t0:.1f} s)")
        os.remove(big)

    w.close()
    check(not errors, f"no exceptions inside Qt callbacks ({len(errors)} raised)")
    for e in errors[:3]:
        print(e)
    print("FAILURES:", len(failures))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
