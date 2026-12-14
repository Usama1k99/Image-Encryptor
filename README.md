# Image Encryptor

***
v6.0.0

An Image encryption / decryption tool built using python, Pillow, NumPy and GUI using PyQt6.

The encryption algorithm (`imgxor.py`, `utils.py`) is unchanged from v6.0.0; the UI was rebuilt with a
glass design (`glasskit/`, `ui/`, `encryptor.py`). See `UI_OVERHAUL_PLAN.md`.

## Run from source

```
pip install -r requirements.txt
python main.pyw
```

## Tests

```
pip install -r requirements-dev.txt
pytest tests                      # golden tests: core output must match v6.0.0 byte for byte
python tests/ui_smoke.py --big    # drives the real window end to end
```

## Build the exe

```
pyinstaller ImageEncryptor.spec --noconfirm
dist\ImageEncryptor\ImageEncryptor.exe --selftest   # checks the packaged build, exit code 0 = pass
```
