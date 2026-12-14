"""
Guardrail: the encryption core must produce byte-identical output to the
golden hashes recorded from the untouched v6.0.0 core (see make_golden.py),
with and without a progress callback.
"""
import json
import os
import sys

import pytest
from PIL import Image

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import imgxor  # noqa: E402
from make_golden import FIXTURES, GOLDEN, KEYS, sha  # noqa: E402

with open(GOLDEN) as f:
    EXPECTED = json.load(f)

CASES = sorted(EXPECTED)


def load(name):
    return Image.open(os.path.join(FIXTURES, f"{name}.png")).convert("RGB")


@pytest.mark.parametrize("case", CASES)
def test_fixture_unchanged(case):
    iname, _ = case.split("/")
    assert sha(load(iname)) == EXPECTED[case]["original"]


@pytest.mark.parametrize("case", CASES)
def test_encrypt_decrypt_match_golden(case):
    iname, kname = case.split("/")
    img, key = load(iname), KEYS[kname]
    enc = imgxor.encrypt_image(img, key)
    assert sha(enc) == EXPECTED[case]["encrypt"]
    dec = imgxor.decrypt_image(enc, key)
    assert sha(dec) == EXPECTED[case]["decrypt_of_encrypt"] == EXPECTED[case]["original"]


@pytest.mark.parametrize("case", CASES)
def test_progress_callback_does_not_change_output(case):
    iname, kname = case.split("/")
    img, key = load(iname), KEYS[kname]
    seen = []
    cb = lambda stage, frac: seen.append((stage, frac))
    enc = imgxor.encrypt_image(img, key, on_progress=cb)
    assert sha(enc) == EXPECTED[case]["encrypt"]
    assert seen[-1] == ("done", 1.0)
    assert [f for _, f in seen] == sorted(f for _, f in seen)
    seen.clear()
    dec = imgxor.decrypt_image(enc, key, on_progress=cb)
    assert sha(dec) == EXPECTED[case]["original"]
    assert seen[-1] == ("done", 1.0)
    assert [f for _, f in seen] == sorted(f for _, f in seen)


def test_wrong_key_does_not_decrypt():
    img = load("even_64x48")
    enc = imgxor.encrypt_image(img, KEYS["list_key"])
    assert sha(imgxor.decrypt_image(enc, KEYS["text_key"])) != sha(img)
