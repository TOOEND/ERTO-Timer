"""Dijalankan oleh test_v12.TestMultiScreen dalam proses terpisah dengan dua layar
virtual (Qt offscreen + configfile). Menulis hasil JSON ke argv[1]."""
import json
import os
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ["ERTO_TIMER_HOME"] = tempfile.mkdtemp(prefix="erto_ms_")

from PySide6.QtWidgets import QApplication  # noqa: E402

app = QApplication(sys.argv[:1])
from timer_app.control import MainWindow  # noqa: E402
from timer_app.selftest import wait, wait_until  # noqa: E402
from timer_app.sounds import SoundPlayer  # noqa: E402
from timer_app.storage import SettingsStore  # noqa: E402


class Silent(SoundPlayer):
    def play(self, slot):
        self.history.append(slot)


res = {}
win = MainWindow(SettingsStore(Path(os.environ["ERTO_TIMER_HOME"]) / "s.json"), sound_player=Silent())
win.message_sink = []
win.show()
wait(100)
screens = app.screens()
res["screens"] = [s.name() for s in screens]
res["default_target"] = win.target_screen().name()

# Hitung mundur 3 detik; tampil penuh di proyektor; jendela kendali dipindah, diminimalkan,
# event loop ditahan; tampilan dipindah antar-layar saat berjalan.
win._set_spins(0, 0, 3)
fin = {}
win.engine.finished.connect(lambda: fin.setdefault("t", time.monotonic()))
t0 = time.monotonic()
win.engine.start()
win.show_display_fullscreen()
wait(150)
dw = win.display_window
res["display_screen"] = dw.screen().name()
res["display_geometry_ok"] = dw.geometry() == win.target_screen().geometry() and dw.isFullScreen()
for x in (50, 400, 1500, 2000):            # seret jendela kendali, termasuk ke monitor kedua
    win.move(x, 40)
    wait(20)
win.showMinimized()
time.sleep(0.7)                            # event loop tertahan
wait(50)
res["rem_after_block"] = win.engine.remaining()
res["expected_after_block"] = 3.0 - (time.monotonic() - t0)
win.showNormal()
win.screen_combo.setCurrentIndex(0)        # pindah tampilan ke layar laptop saat berjalan
wait(100)
res["display_screen_after_switch"] = dw.screen().name()
win.screen_combo.setCurrentIndex(1)
wait(100)
res["display_screen_back"] = dw.screen().name()
wait_until(lambda: "t" in fin, 4000)
res["finish_elapsed"] = fin.get("t", 0) - t0

# Stopwatch di monitor kedua, jendela diminimalkan
win.request_mode("stopwatch")
t1 = time.monotonic()
win.stopwatch.start()
win.showMinimized()
time.sleep(0.5)
wait(50)
res["sw_elapsed"] = win.stopwatch.elapsed()
res["sw_expected"] = time.monotonic() - t1
res["sw_display_text"] = dw.display.text
win.close()
Path(sys.argv[1]).write_text(json.dumps(res), encoding="utf-8")
