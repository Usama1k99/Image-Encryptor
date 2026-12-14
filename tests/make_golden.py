"""
Generates the golden reference hashes for the encryption core.

Run ONCE against the untouched core (master's imgxor.py / utils.py):
    python tests/make_golden.py

It writes deterministic fixture images to tests/fixtures/ and the SHA-256 of
every encrypt/decrypt output to tests/golden.json. test_golden.py then checks
that the current core still produces exactly these bytes.
"""
import hashlib
import json
import os
import sys

import numpy as np
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import imgxor  # noqa: E402

FIXTURES = os.path.join(HERE, "fixtures")
GOLDEN = os.path.join(HERE, "golden.json")

# Fixed keys: a JSON int list (what the random key button produces) and a plain text key.
KEYS = {
    "list_key": "[17,203,5,88,140,251,0,64,9,199,33,77,128,250,3,41,166,92,58,111,240,7,180,25,99,210,14,63,155,201]",
    "text_key": "correct horse battery staple",
    "short_key": "a",
}


def fixture_images():
    """Deterministic images (arithmetic patterns, no RNG) with odd/even/non-square sizes."""
    specs = {"even_64x48": (64, 48), "odd_33x77": (33, 77), "square_101": (101, 101)}
    imgs = {}
    for name, (w, h) in specs.items():
        y, x = np.mgrid[0:h, 0:w]
        r = (x * 7 + y * 3) % 256
        g = (x * x + y * 11) % 256
        b = ((x ^ y) * 5) % 256
        arr = np.stack([r, g, b], axis=-1).astype("uint8")
        imgs[name] = Image.fromarray(arr, "RGB")
    return imgs


def sha(img: Image.Image) -> str:
    return hashlib.sha256(img.tobytes()).hexdigest()


def compute(imgs):
    out = {}
    for iname, img in imgs.items():
        for kname, key in KEYS.items():
            enc = imgxor.encrypt_image(img, key)
            dec = imgxor.decrypt_image(enc, key)
            out[f"{iname}/{kname}"] = {"encrypt": sha(enc), "decrypt_of_encrypt": sha(dec), "original": sha(img)}
    return out


if __name__ == "__main__":
    os.makedirs(FIXTURES, exist_ok=True)
    imgs = fixture_images()
    for name, img in imgs.items():
        img.save(os.path.join(FIXTURES, f"{name}.png"))
    with open(GOLDEN, "w") as f:
        json.dump(compute(imgs), f, indent=2)
    print(f"wrote {GOLDEN}")
