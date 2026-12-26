"""Titik masuk aplikasi ERTO Timer.

Jalankan:  python main.py
"""
import sys

from PySide6.QtGui import QIcon
from PySide6.QtWidgets import QApplication

from timer_app import config
from timer_app.control import MainWindow
from timer_app.storage import SettingsStore


def resource_path(name: str) -> str:
    from pathlib import Path
    base = Path(getattr(sys, "_MEIPASS", Path(__file__).resolve().parent))
    return str(base / name)


def main() -> int:
    if sys.platform == "win32":
        try:  # ikon taskbar sendiri (bukan ikon Python)
            import ctypes
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("ERTO.Timer")
        except Exception:
            pass
    app = QApplication(sys.argv)
    app.setApplicationName(config.APP_NAME)
    app.setOrganizationName(config.APP_COMPANY)
    app.setApplicationVersion(config.APP_VERSION)
    app.setStyle("Fusion")
    app.setWindowIcon(QIcon(resource_path(config.ICON_FILE)))
    win = MainWindow(SettingsStore())
    win.show()
    if "--selftest" in sys.argv:               # uji otomatis aplikasi/EXE yang sudah jadi
        from timer_app import selftest
        out = sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else None
        return selftest.run(app, win, out)
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
