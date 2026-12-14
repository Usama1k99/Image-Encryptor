"""
CoreRunner: Qt-side handle to the core worker process (see core_process.py).

The process is started once (pre-warmed after launch) and reused. Results come
back through a Queue that the UI thread polls every 30 ms; big images travel
through shared memory (see core_process.py) so receiving them costs the UI thread
only one memory copy. Cancel terminates the process; the next job starts a fresh
one. Messages from cancelled jobs are ignored by job id.
"""
import itertools
import multiprocessing as mp
import queue
import time
from multiprocessing import shared_memory

from PIL import Image
from PyQt6.QtCore import QObject, QTimer, pyqtSignal

from .core_process import serve


def _take_image(mode, size, shm_name, nbytes) -> Image.Image:
    shm = shared_memory.SharedMemory(name=shm_name, track=False)
    try:
        img = Image.frombytes(mode, size, bytes(shm.buf[:nbytes]))
    finally:
        shm.close()
    return img


class CoreRunner(QObject):
    progress = pyqtSignal(str, float)              # stage, fraction
    finished = pyqtSignal(object, object, float)   # PIL image, preview PIL image, seconds
    failed = pyqtSignal(str)

    def __init__(self, parent=None):
        super().__init__(parent)
        self._ctx = mp.get_context("spawn")
        self._proc = None
        self._req = None
        self._res = None
        self._ids = itertools.count(1)
        self._job = None
        self._t0 = 0.0
        self._poll = QTimer(self, interval=30)
        self._poll.timeout.connect(self._drain)

    @property
    def busy(self) -> bool:
        return self._job is not None

    def warm_up(self):
        if self._proc is None or not self._proc.is_alive():
            self._req = self._ctx.Queue()
            self._res = self._ctx.Queue()
            self._proc = self._ctx.Process(target=serve, args=(self._req, self._res), daemon=True)
            self._proc.start()

    def run(self, op: str, img: Image.Image, key: str):
        self.warm_up()
        self._job = next(self._ids)
        self._t0 = time.perf_counter()
        self._req.put((self._job, op, img.mode, img.size, img.tobytes(), key))
        self._poll.start()

    def cancel(self):
        self._job = None
        self._poll.stop()
        self._kill()

    def shutdown(self):
        self._job = None
        self._poll.stop()
        if self._proc is not None and self._proc.is_alive():
            try:
                self._req.put(None)
                self._proc.join(0.5)
            except Exception:
                pass
        self._kill()

    def _kill(self):
        if self._proc is not None:
            if self._proc.is_alive():
                self._proc.terminate()
                self._proc.join(1.0)
            self._proc = None
        for q in (self._req, self._res):
            if q is not None:
                q.cancel_join_thread()
                q.close()
        self._req = self._res = None

    def _drain(self):
        if self._res is None:
            return
        try:
            while True:
                msg = self._res.get_nowait()
                kind, job_id = msg[0], msg[1]
                if job_id != self._job:
                    continue
                if kind == "progress":
                    self.progress.emit(msg[2], float(msg[3]))
                elif kind == "done":
                    _, _, mode, size, name, nbytes, psize, pname, pbytes = msg
                    self._job = None
                    self._poll.stop()
                    img = _take_image(mode, size, name, nbytes)
                    prev = _take_image(mode, psize, pname, pbytes)
                    self.finished.emit(img, prev, time.perf_counter() - self._t0)
                    return
                elif kind == "error":
                    self._job = None
                    self._poll.stop()
                    self.failed.emit(msg[2])
                    return
        except queue.Empty:
            pass
        if self._job is not None and (self._proc is None or not self._proc.is_alive()):
            self._job = None
            self._poll.stop()
            self.failed.emit("The encryption worker stopped unexpectedly.")
