"""
Design tokens for the "Frosted cipher" glass UI (see UI_OVERHAUL_PLAN.md §3).
Shared by Image Encryptor and (later) Enigmatrix.
"""
import ctypes
import os
import sys

from PyQt6.QtCore import QSettings
from PyQt6.QtGui import QColor, QFont, QFontDatabase

# ---------------------------------------------------------------- colors
ABYSS = "#0E1A24"        # window backdrop base
DEEP_TEAL = "#1F6F7A"    # backdrop blob
INK_INDIGO = "#2B3A6B"   # backdrop blob
FROST = "#DCEBF2"        # glass tint / edge highlight
PLAINTEXT = "#E8F1F5"    # primary text
HAZE = "#8AA3B0"         # secondary text
AMBER = "#F2B544"        # the only accent
AMBER_TEXT = "#1A1206"   # text on amber
VERIFIED = "#6FD6B5"     # success only
FAULT = "#F0656B"        # error / destructive only


def qc(hex_color: str, alpha: float = 1.0) -> QColor:
    c = QColor(hex_color)
    c.setAlphaF(max(0.0, min(1.0, alpha)))
    return c


# glass alphas
TINT_FLAT = 0.07
TINT = 0.10
TINT_RAISED = 0.14
EDGE_TOP = 0.22
EDGE_BOTTOM = 0.05

# ---------------------------------------------------------------- shape
R_WINDOW = 16
R_PANEL = 14
R_CONTROL = 10
R_PILL = 999

# ---------------------------------------------------------------- motion (ms)
D_PRESS_IN = 90
D_PRESS_OUT = 160
D_FOCUS = 120
D_HOVER = 140
D_SHEET = 220
D_TOAST = 200
D_ERROR = 280
D_LAUNCH = 600
D_SETTLE = 700

# ---------------------------------------------------------------- type
FONT_UI = "Geist"
FONT_MONO = "Geist Mono"
SIZE_XS, SIZE_S, SIZE_M, SIZE_L, SIZE_XL = 12, 14, 16, 20, 28

_FONTS_LOADED = False


def resource_dir() -> str:
    return os.path.join(os.path.dirname(os.path.abspath(__file__)), "fonts")


def load_fonts() -> None:
    global _FONTS_LOADED, FONT_UI, FONT_MONO
    if _FONTS_LOADED:
        return
    families = set()
    fdir = resource_dir()
    if os.path.isdir(fdir):
        for name in os.listdir(fdir):
            if name.lower().endswith((".ttf", ".otf")):
                fid = QFontDatabase.addApplicationFont(os.path.join(fdir, name))
                families.update(QFontDatabase.applicationFontFamilies(fid))
    if "Geist" not in families:
        FONT_UI = "Segoe UI"
    if "Geist Mono" not in families:
        FONT_MONO = "Consolas"
    _FONTS_LOADED = True


def font(size: int = SIZE_S, weight: int = 400, mono: bool = False) -> QFont:
    f = QFont(FONT_MONO if mono else FONT_UI)
    f.setPixelSize(size)
    f.setWeight(QFont.Weight.DemiBold if weight >= 600 else QFont.Weight.Normal)
    f.setHintingPreference(QFont.HintingPreference.PreferNoHinting)
    return f


# ---------------------------------------------------------------- reduce motion
_settings = None


def settings() -> QSettings:
    global _settings
    if _settings is None:
        _settings = QSettings("SyedUsama", "ImageEncryptor")
    return _settings


def system_animations_enabled() -> bool:
    """Windows 'Show animations in Windows' (SPI_GETCLIENTAREAANIMATION)."""
    if sys.platform != "win32":
        return True
    try:
        val = ctypes.c_bool(True)
        ctypes.windll.user32.SystemParametersInfoW(0x1042, 0, ctypes.byref(val), 0)
        return bool(val.value)
    except Exception:
        return True


def reduce_motion() -> bool:
    if os.environ.get("GLASSKIT_REDUCE_MOTION") == "1":
        return True
    if settings().value("reduce_motion", False, type=bool):
        return True
    return not system_animations_enabled()


def set_reduce_motion(on: bool) -> None:
    settings().setValue("reduce_motion", bool(on))


def dur(ms: int) -> int:
    """Animation duration honoring reduce-motion (0 => jump)."""
    return 0 if reduce_motion() else ms


QSS = f"""
QToolTip {{
    background: #1B2A36; color: {PLAINTEXT}; border: 1px solid rgba(220,235,242,0.18);
    border-radius: 8px; padding: 6px 9px; font-family: "{{ui}}"; font-size: 12px;
}}
QMenu {{
    background: #162430; color: {PLAINTEXT}; border: 1px solid rgba(220,235,242,0.16);
    border-radius: 12px; padding: 6px; font-family: "{{ui}}"; font-size: 14px;
}}
QMenu::item {{ padding: 8px 28px 8px 14px; border-radius: 8px; }}
QMenu::item:selected {{ background: rgba(220,235,242,0.10); }}
QMenu::item:disabled {{ color: {HAZE}; }}
QMenu::separator {{ height: 1px; background: rgba(220,235,242,0.10); margin: 5px 8px; }}
QMenu::indicator {{ width: 14px; height: 14px; left: 6px; }}
QLineEdit {{
    background: transparent; border: none; color: {PLAINTEXT};
    selection-background-color: rgba(242,181,68,0.35); selection-color: {PLAINTEXT};
}}
QScrollBar {{ background: transparent; width: 8px; height: 8px; }}
QScrollBar::handle {{ background: rgba(220,235,242,0.22); border-radius: 4px; min-height: 30px; min-width: 30px; }}
QScrollBar::add-line, QScrollBar::sub-line, QScrollBar::add-page, QScrollBar::sub-page {{ background: none; border: none; }}
QMessageBox, QFileDialog {{ background: #162430; color: {PLAINTEXT}; }}
"""


def stylesheet() -> str:
    return QSS.replace("{ui}", FONT_UI)
