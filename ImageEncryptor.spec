# PyInstaller spec for the PyQt6 Image Encryptor.
#   .venv\Scripts\pyinstaller ImageEncryptor.spec --noconfirm
# Output: dist\ImageEncryptor\ImageEncryptor.exe (+ _internal\)
#
# The app only uses QtCore/QtGui/QtWidgets, numpy and Pillow, so everything
# else that PyInstaller would pull in is excluded or pruned below.

PY_EXCLUDES = [
    # GUI toolkits / Qt modules we don't use
    "tkinter", "_tkinter", "PIL.ImageTk", "PIL.ImageQt", "PIL._imagingtk",
    "PyQt6.QtNetwork", "PyQt6.QtSvg", "PyQt6.QtOpenGL", "PyQt6.QtOpenGLWidgets", "PyQt6.QtDBus",
    "PyQt6.QtPrintSupport", "PyQt6.QtQml", "PyQt6.QtQuick", "PyQt6.QtMultimedia", "PyQt6.QtPdf",
    "PyQt6.QtSql", "PyQt6.QtTest", "PyQt6.QtWebEngineCore", "PyQt6.QtXml", "PyQt6.QtBluetooth",
    # Pillow extras: AVIF codec (7.6 MB), colour management
    "PIL._avif", "PIL.AvifImagePlugin", "PIL._imagingcms", "PIL.ImageCms",
    # stdlib not used by the app
    "unittest", "doctest", "pdb", "pydoc", "pydoc_data", "http", "xmlrpc", "sqlite3", "asyncio",
    "ssl", "_ssl", "ftplib", "smtplib", "imaplib", "poplib", "curses", "lib2to3", "idlelib",
    # numpy extras
    "numpy.f2py", "numpy.distutils", "numpy.testing", "numpy._pyinstaller",
    # dev tools
    "pytest", "_pytest", "setuptools", "pkg_resources",
]

# Files dropped after analysis (matched against their path inside the bundle)
DROP = (
    "opengl32sw.dll",              # 20 MB software OpenGL: the app never uses OpenGL
    "Qt6Network.dll", "Qt6Svg.dll",
    "/translations/",              # Qt's own UI translations (the app is English only)
    "/plugins/generic/", "/plugins/iconengines/", "/plugins/styles/",
    "qminimal.dll", "qoffscreen.dll",
    "qgif.dll", "qicns.dll", "qjpeg.dll", "qsvg.dll", "qtga.dll", "qtiff.dll", "qwbmp.dll", "qwebp.dll",
    "libssl-3", "_ssl.pyd",
    "libcrypto-3", "_hashlib.pyd",  # OpenSSL: hashlib/hmac fall back to Python's built-in hashes
)


def keep(entry):
    path = entry[0].replace("\\", "/")
    return not any(d in path for d in DROP)


a = Analysis(
    ["main.pyw"],
    pathex=["."],
    datas=[
        ("img", "img"),
        ("glasskit/fonts", "glasskit/fonts"),
    ],
    hiddenimports=["ui.core_process"],
    excludes=PY_EXCLUDES,
    noarchive=False,
    optimize=1,
)
a.binaries = [b for b in a.binaries if keep(b)]
a.datas = [d for d in a.datas if keep(d)]

pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="ImageEncryptor",
    icon="img/enc.ico",
    console=False,
    upx=False,
)
coll = COLLECT(exe, a.binaries, a.datas, name="ImageEncryptor", upx=False)
