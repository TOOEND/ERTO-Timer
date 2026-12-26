"""Uji otomatis fitur utama ERTO Timer.

Jalankan:  python -m unittest discover -s tests -v
(Di server tanpa layar: set QT_QPA_PLATFORM=offscreen)
"""
import json
import os
import sys
import tempfile
import time
import unittest
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
os.environ.setdefault("ERTO_TIMER_HOME", tempfile.mkdtemp(prefix="erto_test_"))
# Di Windows, mode tanpa layar (offscreen) tidak menemukan huruf sistem sehingga
# angka tergambar sebagai kotak kosong. Arahkan ke folder huruf Windows.
if sys.platform == "win32" and os.environ.get("QT_QPA_PLATFORM") == "offscreen":
    os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ.get("WINDIR", r"C:\Windows"), "Fonts"))

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QColor  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402
from PySide6.QtWidgets import QApplication  # noqa: E402

from timer_app.engine import FINISHED, IDLE, PAUSED, RUNNING, TimerEngine, format_time  # noqa: E402
from timer_app.sounds import END_SOUNDS, TICK_SOUNDS, SoundPlayer, _scaled_wav, builtin_wav  # noqa: E402
from timer_app.storage import SettingsStore  # noqa: E402
from timer_app.control import MainWindow  # noqa: E402

app = QApplication.instance() or QApplication(sys.argv)


class FakeClock:
    def __init__(self):
        self.t = 1000.0

    def __call__(self):
        return self.t

    def advance(self, dt):
        self.t += dt


class RecordingSound(SoundPlayer):
    """Mencatat permintaan bunyi tanpa benar-benar memutar suara."""

    def __init__(self):
        super().__init__()
        self.stops = 0

    def play(self, slot):
        self.history.append(slot)

    def stop_all(self):
        self.stops += 1


def new_window(tmp, clock=None):
    store = SettingsStore(Path(tmp) / "settings.json")
    win = MainWindow(store, sound_player=RecordingSound(), clock=clock)
    win.message_sink = []          # pesan ke daftar, bukan kotak dialog
    return win


def run_clock(win, clock, seconds, step=0.05):
    for _ in range(int(round(seconds / step))):
        clock.advance(step)
        win.engine.poll()


class TestFormat(unittest.TestCase):
    def test_format(self):
        self.assertEqual(format_time(600), "10:00")
        self.assertEqual(format_time(599.2), "10:00")     # ceil
        self.assertEqual(format_time(59.01), "01:00")
        self.assertEqual(format_time(0.4), "00:01")
        self.assertEqual(format_time(0), "00:00")
        self.assertEqual(format_time(-0.5), "00:00")
        self.assertEqual(format_time(-15.2), "+00:15")
        self.assertEqual(format_time(3725), "1:02:05")


class TestEngine(unittest.TestCase):
    def setUp(self):
        self.clock = FakeClock()
        self.e = TimerEngine(clock=self.clock)
        self.e.set_duration(10)

    def test_start_pause_resume_reset(self):
        e, c = self.e, self.clock
        self.assertEqual(e.state, IDLE)
        e.start()
        self.assertEqual(e.state, RUNNING)
        c.advance(3.2)
        self.assertAlmostEqual(e.remaining(), 6.8)
        e.pause()
        self.assertEqual(e.state, PAUSED)
        c.advance(100)                                   # waktu jeda tidak dihitung
        self.assertAlmostEqual(e.remaining(), 6.8)
        e.toggle()
        self.assertEqual(e.state, RUNNING)
        c.advance(1.8)
        self.assertAlmostEqual(e.remaining(), 5.0)
        e.reset()
        self.assertEqual(e.state, IDLE)
        self.assertEqual(e.remaining(), 10)

    def test_adjust(self):
        e, c = self.e, self.clock
        e.adjust(60)                                     # saat diam -> ubah durasi
        self.assertEqual(e.duration, 70)
        e.start()
        c.advance(5)
        e.adjust(60)
        self.assertAlmostEqual(e.remaining(), 125)
        e.adjust(-10)
        self.assertAlmostEqual(e.remaining(), 115)
        e.pause()
        e.adjust(-30)
        self.assertAlmostEqual(e.remaining(), 85)
        e.adjust(-1000)                                  # tidak minus
        self.assertEqual(e.remaining(), 0)

    def test_finish_once_and_overtime(self):
        e, c = self.e, self.clock
        fired = []
        e.finished.connect(lambda: fired.append(1))
        e.overtime = True
        e.start()
        for _ in range(300):
            c.advance(0.05)
            e.poll()
        self.assertEqual(fired, [1])
        self.assertEqual(e.state, FINISHED)
        self.assertAlmostEqual(e.remaining(), -5, places=3)
        self.assertEqual(format_time(e.remaining()), "+00:05")
        e.adjust(60)                                     # tambah waktu setelah habis
        self.assertEqual(e.state, RUNNING)
        self.assertAlmostEqual(e.remaining(), 55, places=3)

    def test_no_overtime_stops_at_zero(self):
        e, c = self.e, self.clock
        e.overtime = False
        e.start()
        c.advance(12)
        e.poll()
        self.assertEqual(e.state, FINISHED)
        self.assertFalse(e.is_running)
        self.assertEqual(e.remaining(), 0)


class TestRealTime(unittest.TestCase):
    """Timer memakai jam nyata: event loop yang macet tidak memperlambatnya."""

    def test_blocked_event_loop(self):
        e = TimerEngine()
        e.set_duration(2)
        seen = []
        e.updated.connect(seen.append)
        e.start()
        time.sleep(1.3)                 # simulasi komputer sibuk / jendela diseret
        QTest.qWait(60)
        self.assertLess(seen[-1], 0.75)
        self.assertGreater(seen[-1], 0.5)
        self.assertEqual(format_time(seen[-1]), "00:01")
        fired = []
        e.finished.connect(lambda: fired.append(time.monotonic()))
        QTest.qWait(900)
        self.assertEqual(len(fired), 1)


class TestWindow(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="pt_win_")
        self.clock = FakeClock()
        self.win = new_window(self.tmp, self.clock)
        self.win.show()
        QTest.qWaitForWindowExposed(self.win)

    def tearDown(self):
        self.win.close()
        self.win.deleteLater()
        QTest.qWait(20)

    def test_warning_ticks_colors_end_sound(self):
        w = self.win
        w._set_spins(0, 0, 12)
        w.warn_spin.setValue(5)
        w.engine.start()
        run_clock(w, self.clock, 6.5)                   # sisa 5.5 -> tampil 6
        self.assertEqual(w.sound.history, [])
        self.assertEqual(w.preview.mode, "normal")
        run_clock(w, self.clock, 1.0)                   # sisa 4.5 -> masa peringatan
        self.assertEqual(w.preview.mode, "warning")
        self.assertEqual(w.preview.text, "00:05")
        run_clock(w, self.clock, 5.0)
        self.assertEqual(w.sound.history, ["tick"] * 5 + ["end"])   # 5,4,3,2,1 lalu bunyi akhir
        self.assertEqual(w.preview.mode, "finished")
        self.assertEqual(w.preview.status, "WAKTU HABIS")
        run_clock(w, self.clock, 3.0)
        self.assertEqual(w.preview.text, "+00:03")
        self.assertEqual(w.sound.history.count("end"), 1)

    def test_warning_types_can_be_disabled(self):
        w = self.win
        w.s["warning"].update(tick_enabled=False, color_enabled=False, end_sound_enabled=False)
        w.apply_settings()
        w._set_spins(0, 0, 4)
        w.warn_spin.setValue(10)
        w.engine.start()
        run_clock(w, self.clock, 2)
        self.assertEqual(w.preview.mode, "normal")
        run_clock(w, self.clock, 3)
        self.assertEqual(w.sound.history, [])

    def test_blink(self):
        w = self.win
        w.s["warning"]["blink_enabled"] = True
        w._set_spins(0, 0, 3)
        w.engine.start()
        states = set()
        for _ in range(20):
            self.clock.advance(0.05)
            w.engine.poll()
            states.add(w.preview.blink_hidden)
        self.assertEqual(states, {True, False})

    def test_shortcuts(self):
        w = self.win
        w.activateWindow()
        QTest.qWaitForWindowActive(w)
        w.spin_m.setFocus()                              # fokus di kotak angka pun tetap jalan
        QTest.keyClick(w.spin_m, Qt.Key_Space)
        self.assertEqual(w.engine.state, RUNNING)
        QTest.keyClick(w.spin_m, Qt.Key_Space)
        self.assertEqual(w.engine.state, PAUSED)
        QTest.keyClick(w, Qt.Key_Space)
        self.assertEqual(w.engine.state, RUNNING)
        QTest.keyClick(w, Qt.Key_R)
        self.assertEqual(w.engine.state, IDLE)
        dur = w.engine.duration
        QTest.keyClick(w, Qt.Key_Plus)
        self.assertEqual(w.engine.duration, dur + 60)
        QTest.keyClick(w, Qt.Key_Minus)
        self.assertEqual(w.engine.duration, dur)
        # F11 -> layar penuh, Esc -> keluar
        QTest.keyClick(w, Qt.Key_F11)
        QTest.qWait(50)
        self.assertTrue(w.display_window.isVisible())
        self.assertTrue(w.display_window.isFullScreen())
        # pintasan juga bekerja saat jendela tampilan yang aktif (satu layar)
        w.display_window.activateWindow()
        QTest.qWaitForWindowActive(w.display_window)
        QTest.keyClick(w.display_window, Qt.Key_Space)
        self.assertEqual(w.engine.state, RUNNING)
        QTest.keyClick(w.display_window, Qt.Key_Escape)
        QTest.qWait(50)
        self.assertFalse(w.display_window.isVisible())
        # mengetik judul: Space & R masuk sebagai teks, bukan perintah
        w.activateWindow()
        QTest.qWaitForWindowActive(w)
        w.engine.reset()
        w.title_edit.setFocus()
        w.title_edit.clear()
        QTest.keyClicks(w.title_edit, "Rapat Q R")
        self.assertEqual(w.title_edit.text(), "Rapat Q R")
        self.assertEqual(w.engine.state, IDLE)
        self.assertEqual(w.s["appearance"]["title"], "Rapat Q R")

    def test_windowed_display_and_esc(self):
        w = self.win
        w.show_display_windowed()
        self.assertTrue(w.display_window.isVisible())
        self.assertFalse(w.display_window.isFullScreen())
        w.toggle_fullscreen()
        self.assertTrue(w.display_window.isFullScreen())
        self.assertTrue(w.exit_fullscreen())             # kembali ke mode jendela
        self.assertTrue(w.display_window.isVisible())
        self.assertFalse(w.display_window.isFullScreen())
        w.hide_display()
        self.assertFalse(w.display_window.isVisible())
        self.assertGreaterEqual(w.screen_combo.count(), 1)

    def test_presets_persist(self):
        w = self.win
        w._set_spins(0, 7, 30)
        w.title_edit.setText("Diskusi Panel")
        w.warn_spin.setValue(10)
        self.assertTrue(w.save_new_preset("Panel 7,5 menit"))
        w._set_spins(0, 1, 0)
        self.assertTrue(w.load_preset("Panel 7,5 menit", confirm=False))
        self.assertEqual((w.spin_h.value(), w.spin_m.value(), w.spin_s.value()), (0, 7, 30))
        self.assertEqual(w.engine.duration, 450)
        self.assertTrue(w.load_preset("Sesi Tanya Jawab 5 menit", confirm=False))
        self.assertEqual(w.engine.duration, 300)
        self.assertEqual(w.s["appearance"]["title"], "Sesi Tanya Jawab")
        w.save_settings()
        data = json.loads((Path(self.tmp) / "settings.json").read_text(encoding="utf-8"))
        names = [p["name"] for p in data["presets"]]
        self.assertIn("Panel 7,5 menit", names)
        self.assertIn("Presentasi 10 menit", names)
        # hapus
        w.refresh_presets(select="Panel 7,5 menit")
        self.assertTrue(w.delete_preset(confirm=False))
        self.assertNotIn("Panel 7,5 menit", [p["name"] for p in w.s["presets"]])

    def test_settings_persist_and_render(self):
        w = self.win
        w._set("appearance", "background_color", "#123456")
        w._set("appearance", "digit_color", "#00FF00")
        w._set("appearance", "show_progress", False)
        w.sound_ui["end"]["slider"].setValue(35)
        w._set_spins(0, 2, 15)
        w.save_settings()
        w2 = new_window(self.tmp)
        try:
            self.assertEqual(w2.s["appearance"]["background_color"], "#123456")
            self.assertEqual(w2.s["sound"]["end"]["volume"], 35)
            self.assertEqual(w2.sound_ui["end"]["slider"].value(), 35)
            self.assertEqual(w2.engine.duration, 135)
            w2.preview.resize(640, 360)
            from PySide6.QtGui import QFontInfo
            self.assertTrue(QFontInfo(w2.preview._base_font(50)).family(),
                            "Tidak ada huruf yang bisa dipakai untuk menggambar angka")
            img = w2.preview.grab().toImage()
            self.assertEqual(QColor(img.pixel(3, 3)).name(), "#123456")
            # Hitung piksel berwarna angka (toleran terhadap anti-aliasing & jenis huruf;
            # di Windows mode offscreen huruf dirender lebih tipis).
            total = greens = 0
            for x in range(0, img.width(), 2):
                for y in range(0, img.height(), 2):
                    c = QColor(img.pixel(x, y))
                    total += 1
                    if c.green() > 180 and c.red() < 100 and c.blue() < 100:
                        greens += 1
            self.assertGreater(greens / total, 0.02)     # angka besar benar-benar tergambar
        finally:
            w2.close()

    def test_reset_appearance(self):
        w = self.win
        w._set("appearance", "digit_color", "#ABCDEF")
        w.reset_appearance()
        self.assertEqual(w.s["appearance"]["digit_color"], "#FFFFFF")


class TestSoundsAndStorage(unittest.TestCase):
    def test_builtin_sounds_are_valid_wav(self):
        for key in list(TICK_SOUNDS) + list(END_SOUNDS):
            p = builtin_wav(key)
            with wave.open(str(p)) as r:
                self.assertEqual(r.getframerate(), 44100)
                self.assertGreater(r.getnframes(), 500)

    def test_volume_scaling(self):
        """Kurva volume v1.2: gain = (v/100)^1.5 relatif terhadap puncak maksimum
        (−0,5 dBFS); 100% = level maksimum tanpa clipping."""
        import array
        from timer_app.sounds import PEAK, volume_gain
        src = builtin_wav("bel")

        def peak(p):
            with wave.open(str(p)) as r:
                a = array.array("h")
                a.frombytes(r.readframes(r.getnframes()))
            return max(abs(x) for x in a)
        full = peak(_scaled_wav(src, 1.0))
        half = peak(_scaled_wav(src, 0.5))
        self.assertAlmostEqual(full / 32767, PEAK, delta=0.002)
        self.assertLess(full, 32767)                               # tidak clipping
        self.assertAlmostEqual(half / full, volume_gain(50), delta=0.01)

    def test_corrupt_settings_fallback(self):
        tmp = Path(tempfile.mkdtemp())
        (tmp / "settings.json").write_text("{rusak", encoding="utf-8")
        st = SettingsStore(tmp / "settings.json")
        self.assertEqual(st["duration"]["m"], 10)
        self.assertTrue((tmp / "settings.rusak.json").exists())


if __name__ == "__main__":
    unittest.main(verbosity=2)
