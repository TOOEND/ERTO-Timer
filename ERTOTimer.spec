# -*- mode: python ; coding: utf-8 -*-
# Spesifikasi PyInstaller untuk ERTO Timer (satu file .exe, tanpa konsol).
# Build:  pyinstaller --noconfirm --clean ERTOTimer.spec   ->  dist\ERTO Timer.exe

EXCLUDES = [
    "PySide6.QtMultimedia", "PySide6.QtMultimediaWidgets", "PySide6.QtNetwork",
    "PySide6.QtQml", "PySide6.QtQuick", "PySide6.QtQuickWidgets", "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets", "PySide6.QtWebChannel", "PySide6.QtPdf", "PySide6.QtPdfWidgets",
    "PySide6.Qt3DCore", "PySide6.QtCharts", "PySide6.QtDataVisualization", "PySide6.QtSql",
    "PySide6.QtOpenGL", "PySide6.QtOpenGLWidgets", "PySide6.QtSvg", "PySide6.QtBluetooth",
    "PySide6.QtPositioning", "PySide6.QtSerialPort", "PySide6.QtDesigner", "PySide6.QtHelp",
    "tkinter", "numpy", "PIL", "unittest", "pydoc",
]

a = Analysis(
    ["main.py"],
    pathex=[],
    datas=[("assets/ERTO-Timer-04.ico", "assets")],
    hiddenimports=[],
    excludes=EXCLUDES,
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, a.binaries, a.datas, [],
    name="ERTO Timer",
    icon="assets/ERTO-Timer-04.ico",
    console=False,
    upx=False,
    version="version_info.txt",
)
