"""
Runs the encryption core in a separate process so the UI never freezes.

Kept free of Qt imports on purpose: the child process only loads numpy, Pillow
and the core (imgxor / utils). The core is called exactly as before, plus the
optional `on_progress` callback, which only reports progress.

Results are written into shared memory blocks; only their names travel
through the queue, so the UI process never has to unpickle a large image.
"""


def _to_shm(data: bytes, held: list):
    from multiprocessing import shared_memory
    shm = shared_memory.SharedMemory(create=True, size=max(1, len(data)), track=False)
    shm.buf[: len(data)] = data
    # On Windows a block disappears when its last handle closes, so keep ours
    # open until the next job (the UI reads it as soon as "done" arrives).
    held.append(shm)
    return shm.name, len(data)


def _release(held: list):
    for shm in held:
        try:
            shm.close()
            shm.unlink()
        except Exception:
            pass
    held.clear()


def serve(requests, results, preview_max=1800):
    import imgxor
    from PIL import Image

    held = []
    while True:
        job = requests.get()
        _release(held)
        if job is None:
            break
        job_id, op, mode, size, data, key = job
        try:
            img = Image.frombytes(mode, size, data)

            def report(stage, fraction, _id=job_id):
                results.put(("progress", _id, stage, fraction))

            fn = imgxor.encrypt_image if op == "encrypt" else imgxor.decrypt_image
            out = fn(img, key, on_progress=report)
            # UI-only: a downscaled preview, made here so the UI thread never has to
            prev = out.copy()
            prev.thumbnail((preview_max, preview_max), Image.Resampling.BILINEAR)
            name, nbytes = _to_shm(out.tobytes(), held)
            pname, pbytes = _to_shm(prev.tobytes(), held)
            results.put(("done", job_id, out.mode, out.size, name, nbytes, prev.size, pname, pbytes))
        except Exception as ex:  # report, never crash the worker
            results.put(("error", job_id, f"{type(ex).__name__}: {ex}"))
