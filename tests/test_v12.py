"""Uji fitur versi 1.2: tema panel operator, suara (level & galat), gaya status,
teks kustom, preset lama, stopwatch & lap, pergantian mode, font, ikon,
serta ketepatan waktu pada dua monitor.

Jalankan:  python -m unittest discover -s tests -v
"""
import array
import hashlib
import json
import os
import subprocess
import sys
import tempfile
import unittest
import wave
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_app import FakeClock, app, new_window, run_clock  # noqa: E402,F401
from test_features import Base, make_wav  # noqa: E402

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtGui import QColor, QGuiApplication, QIcon  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from timer_app import config, theme  # noqa: E402
from timer_app.display import STATUS_STYLES, TimerDisplay, fit_text  # noqa: E402
from timer_app.engine import FINISHED, IDLE, PAUSED, RUNNING  # noqa: E402
from timer_app.fonts import digit_font_families, looks_like_symbol_font, resolve_digit_family  # noqa: E402
from timer_app.sounds import (END_SOUNDS, PEAK, TICK_SOUNDS, SoundPlayer, _scaled_wav,  # noqa: E402
                              builtin_wav, volume_gain)
from timer_app.stopwatch import Stopwatch, format_elapsed, laps_to_csv, laps_to_tsv  # noqa: E402
from timer_app.storage import SettingsStore  # noqa: E402


def run_sw(win, clock, seconds, step=0.05):
    """Majukan jam palsu dan biarkan stopwatch memperbarui tampilan (seperti QTimer-nya)."""
    for _ in range(int(round(seconds / step))):
        clock.advance(step)
        win.stopwatch.poll()
        win.engine.poll()


def peak_of(path):
    with wave.open(str(path)) as r:
        a = array.array("h", r.readframes(r.getnframes()))
    return max(abs(x) for x in a), a


def grab_pixels(widget, step=12):
    img = widget.grab().toImage()
    return [QColor(img.pixel(x, y)).name() for x in range(0, img.width(), step) for y in range(0, img.height(), step)]


# =================================================================== tema
class TestTheme(Base):
    def test_three_choices_apply_and_persist(self):
        w = self.win
        for choice, expect in (("light", "light"), ("dark", "dark")):
            w.set_theme(choice)
            self.assertEqual(w.theme_name, expect)
            self.assertEqual(app.palette().window().color().name().upper(), theme.COLORS[expect]["window"].upper())
            self.assertIn(theme.COLORS[expect]["panel"], app.styleSheet())          # QSS seluruh aplikasi
            self.assertTrue(w.theme_buttons[choice].isChecked())
            self.assertTrue(w.theme_actions[choice].isChecked())                   # menu ikut sinkron
        w.set_theme("dark")
        w.save_settings()
        w2 = new_window(self.home)
        try:
            self.assertEqual(w2.s["app"]["theme"], "dark")
            self.assertEqual(w2.theme_name, "dark")
            self.assertTrue(w2.theme_buttons["dark"].isChecked())
        finally:
            w2.close()

    def test_follow_windows(self):
        for dark, expect in ((True, "dark"), (False, "light")):
            self.assertEqual(theme.resolve("system", system_dark=dark), expect)
        store = SettingsStore(self.home / "sys.json")
        store.data["app"]["theme"] = "system"
        w = new_window_with(store, system_dark=True)
        try:
            self.assertEqual(w.theme_name, "dark")
            w._system_dark = False
            w._on_system_scheme_changed()                 # Windows berganti ke terang
            self.assertEqual(w.theme_name, "light")
            self.assertEqual(w.s["app"]["theme"], "system")
        finally:
            w.close()

    def test_contrast_text_disabled_focus(self):
        pairs = [("text", "panel", 4.5), ("text", "window", 4.5), ("muted", "panel", 4.5),
                 ("disabled_text", "disabled_bg", 3.0), ("disabled_text", "panel", 3.0),
                 ("on_color", "start", 4.5), ("on_color", "pause", 4.5), ("on_color", "reset", 4.5),
                 ("on_accent", "accent", 4.5), ("accent_text", "panel", 4.5), ("focus", "panel", 3.0),
                 ("focus", "input", 3.0), ("error_text", "error_bg", 4.5), ("info_text", "info_bg", 4.5),
                 ("on_selection", "selection", 4.5), ("text", "sidebar", 4.5), ("text", "alt_row", 4.5),
                 ("text", "header", 4.5), ("tooltip_text", "tooltip_bg", 4.5)]
        for name, c in theme.COLORS.items():
            for a, b, minimum in pairs:
                self.assertGreaterEqual(theme.contrast(c[a], c[b]), minimum, f"{name}: {a} di atas {b}")
            p = theme.palette(name)
            from PySide6.QtGui import QPalette
            self.assertEqual(p.color(QPalette.Disabled, QPalette.ButtonText).name().upper(),
                             c["disabled_text"].upper())
        qss = theme.stylesheet("dark")
        for sel in ("QPushButton:focus", "QLineEdit:focus", "QTableView:focus", "QMenu::item:selected",
                    "QPushButton:disabled", "QHeaderView::section", "QMessageBox", "QToolButton#mode:focus"):
            self.assertIn(sel, qss)
        self.assertNotIn("{", qss.replace("{ ", "").split("QWidget", 1)[1].split("}")[0])

    def test_theme_does_not_change_projector(self):
        w = self.win
        w._set("appearance", "background_color", "#102030")
        d = w.display_window.display
        d.resize(400, 225)
        w.set_theme("light")
        a = grab_pixels(d)
        w.set_theme("dark")
        b = grab_pixels(d)
        self.assertEqual(a, b)
        self.assertEqual(QColor(d.grab().toImage().pixel(2, 2)).name(), "#102030")
        self.assertEqual(w.preview.grab().toImage().pixelColor(2, 2).name(), "#102030")

    def test_every_widget_gets_theme(self):
        w = self.win
        w.set_theme("dark")
        w.show()
        QTest.qWaitForWindowExposed(w)
        bg = w.lap_table.palette().base().color().name().upper()
        self.assertEqual(bg, theme.DARK["input"].upper())
        self.assertEqual(w.menuBar().palette().window().color().name().upper(), theme.DARK["window"].upper())


def new_window_with(store, system_dark=None):
    from test_app import RecordingSound
    from timer_app.control import MainWindow
    win = MainWindow(store, sound_player=RecordingSound(), system_dark=system_dark)
    win.message_sink = []
    return win


# ================================================================== suara
class TestSoundLevel(Base):
    def test_builtin_sounds_max_level_no_clipping(self):
        for key in list(TICK_SOUNDS) + list(END_SOUNDS):
            pk, a = peak_of(builtin_wav(key))
            self.assertAlmostEqual(pk / 32767, PEAK, delta=0.002, msg=key)
            self.assertEqual(sum(1 for x in a if abs(x) >= 32767), 0, key)     # tidak clipping

    def test_quiet_custom_file_reaches_full_level_at_100(self):
        src = make_wav(self.tmp / "pelan.wav", seconds=0.3)
        # buat sangat pelan (−26 dB)
        with wave.open(str(src)) as r:
            params, a = r.getparams(), array.array("h", r.readframes(r.getnframes()))
        quiet = array.array("h", [x // 20 for x in a])
        with wave.open(str(src), "wb") as wv:
            wv.setparams(params)
            wv.writeframes(quiet.tobytes())
        w = self.win
        self.assertTrue(w.choose_sound_file("end", str(src)))
        w.sound_ui["end"]["slider"].setValue(100)
        pk, _ = peak_of(w.sound.ready_path("end"))
        self.assertAlmostEqual(pk / 32767, PEAK, delta=0.003)
        self.assertLess(pk, 32767)

    def test_separate_volumes(self):
        w = self.win
        w.sound_ui["tick"]["slider"].setValue(100)
        w.sound_ui["end"]["slider"].setValue(40)
        self.assertEqual((w.s["sound"]["tick"]["volume"], w.s["sound"]["end"]["volume"]), (100, 40))
        tick_pk, _ = peak_of(w.sound.ready_path("tick"))
        end_pk, _ = peak_of(w.sound.ready_path("end"))
        self.assertAlmostEqual(tick_pk / 32767, PEAK, delta=0.003)
        self.assertAlmostEqual(end_pk / 32767, PEAK * volume_gain(40), delta=0.003)
        for slot in ("tick", "end"):
            self.assertTrue(w.sound_ui[slot]["play"].isEnabled())
            self.assertTrue(w.sound_ui[slot]["stop"].isEnabled())

    def test_volume_curve(self):
        self.assertEqual(volume_gain(100), 1.0)
        self.assertEqual(volume_gain(0), 0.0)
        self.assertGreater(volume_gain(80), 0.7)          # lebih keras dari kurva lama (0,64)
        src = builtin_wav("bip")
        self.assertIsNot(_scaled_wav(src, 1.0), None)

    def test_windows_volume_never_changed(self):
        src = (ROOT / "timer_app" / "sounds.py").read_text(encoding="utf-8")
        for forbidden in ("waveOutSetVolume", "SetMasterVolume", "IAudioEndpointVolume", "nircmd"):
            self.assertNotIn(forbidden, src)

    def test_no_device_message_and_timer_continues(self):
        import timer_app.sounds as snd
        player = SoundPlayer()
        orig = snd.output_device_status
        snd.output_device_status = lambda: "Tidak ada perangkat output suara yang aktif (uji)."
        try:
            from timer_app.control import MainWindow
            w = MainWindow(SettingsStore(self.home / "nodev.json"), sound_player=player, clock=self.clock)
            w.message_sink = []
            played = []
            player._play_file = lambda p: played.append(p)
            w._set_spins(0, 0, 3)
            w.warn_spin.setValue(2)
            w.engine.start()
            run_clock(w, self.clock, 4)
            self.assertEqual(w.engine.state, FINISHED)                 # timer tetap selesai
            self.assertEqual(played, [])
            self.assertIn("perangkat output suara", w.sound_device_label.text())
            self.assertTrue(w.sound_device_label.isVisibleTo(w.sound_device_label.parentWidget()))
            self.assertEqual(w.tabs.tabText(w.sound_tab_index), "Suara ⚠")
            self.assertIn("perangkat", w.statusBar().currentMessage())
            w.close()
        finally:
            snd.output_device_status = orig

    def test_play_failure_reported_timer_continues(self):
        player = SoundPlayer()
        from timer_app.control import MainWindow
        w = MainWindow(SettingsStore(self.home / "fail.json"), sound_player=player, clock=self.clock)
        w.message_sink = []
        player.device_problem = ""

        def boom(_p):
            raise RuntimeError("Failed to play sound")
        player._play_file = boom
        w._set_spins(0, 0, 3)
        w.warn_spin.setValue(2)
        w.engine.start()
        run_clock(w, self.clock, 4)
        self.assertEqual(w.engine.state, FINISHED)
        self.assertTrue(player.errors)
        self.assertIn("Timer tetap berjalan", w.sound_device_label.text())
        self.assertIn("gagal diputar", w.statusBar().currentMessage())
        w.close()


# ============================================================ gaya status
class TestStatusStyles(Base):
    TEXTS = ["JEDA", "ISTIRAHAT", "SESI SELESAI",
             "ISTIRAHAT SEJENAK SEBELUM SESI BERIKUTNYA DIMULAI DI RUANG UTAMA",
             "SUPERKALIFRAGILISTIKEKSPIALIDOSIUSPANJANGSEKALI"]

    def test_fit_text_never_clips(self):
        from PySide6.QtGui import QFont, QFontMetricsF
        fam = QFont().defaultFamily()
        for text in self.TEXTS:
            for w, h in ((900, 120), (300, 60), (1200, 500), (160, 40)):
                px, lines = fit_text(text, fam, True, w, h, 2)
                f = QFont(fam)
                f.setPixelSize(px)
                f.setBold(True)
                fm = QFontMetricsF(f)
                self.assertLessEqual(max(fm.horizontalAdvance(t) for t in lines), w, (text, w, h))
                self.assertLessEqual(len(lines) * fm.height(), h, (text, w, h))
                self.assertLessEqual(len(lines), 2)
                self.assertEqual(" ".join(lines), " ".join(text.split()))      # tidak ada kata hilang

    def _render(self, disp, style, status, size=(1280, 720)):
        disp.resize(*size)
        a = dict(self.win.s["appearance"], status_style=style)
        disp.set_appearance(a)
        disp.set_state("09:30", status, 0.5, "normal")
        disp.grab()
        return disp.last_layout

    def test_three_styles_layout(self):
        disp = TimerDisplay()
        layouts = {st: self._render(disp, st, "SESI SELESAI") for st in STATUS_STYLES}
        H = 720
        # Klasik: teks status kecil; angka besar
        self.assertLess(layouts["classic"]["status_text_h"], H * 0.11)
        self.assertGreater(layouts["classic"]["digit_px"], layouts["full"]["digit_px"])
        # Banner: angka tetap terbaca (cukup besar) dan teks status jauh lebih besar dari klasik
        self.assertGreater(layouts["banner"]["status_px"], layouts["classic"]["status_px"] * 2)
        self.assertGreater(layouts["banner"]["digits_rect"].height(), H * 0.2)
        self.assertIn("band_rect", layouts["banner"])
        # Teks penuh: teks status jadi fokus (lebih tinggi dari angka), angka di bawah teks
        full = layouts["full"]
        self.assertGreater(full["status_text_h"], full["digits_rect"].height())
        self.assertGreater(full["digits_rect"].top(), full["status_rect"].top())
        for st, L in layouts.items():
            self.assertEqual(L["style"], st)
            self.assertLessEqual(L["status_text_w"], L["status_rect"].width() + 0.5)
            self.assertLessEqual(L["status_text_h"], L["status_rect"].height() + 0.5)

    def test_long_text_wraps_to_two_lines_all_sizes(self):
        disp = TimerDisplay()
        long_text = "ISTIRAHAT SEJENAK SEBELUM SESI BERIKUTNYA DIMULAI"
        for style in ("banner", "full"):
            for size in ((320, 180), (960, 540), (1920, 1080)):    # pratinjau, jendela, layar penuh
                L = self._render(disp, style, long_text, size)
                self.assertEqual(len(L["status_lines"]), 2, (style, size))
                self.assertLessEqual(L["status_text_w"], L["status_rect"].width() + 0.5)

    def test_no_status_means_plain_digits(self):
        disp = TimerDisplay()
        for style in STATUS_STYLES:
            L = self._render(disp, style, "")
            self.assertIsNone(L["style"])
            self.assertNotIn("status_rect", L)

    def test_custom_texts_live_and_display_only(self):
        w = self.win
        w._set_spins(0, 0, 30)
        w.engine.start()
        run_clock(w, self.clock, 5)
        w.engine.pause()
        state_before, rem_before = w.engine.state, w.engine.remaining()
        w.paused_edit.setText("ISTIRAHAT")
        self.assertEqual(w.preview.status, "ISTIRAHAT")
        self.assertEqual(w.display_window.display.status, "ISTIRAHAT")
        self.assertEqual((w.engine.state, w.engine.remaining()), (state_before, rem_before))
        w.paused_edit.setText("   ")                                          # kosong -> bawaan
        self.assertEqual(w.display_window.display.status, "JEDA")
        w.finished_edit.setText("SESI SELESAI")
        w.engine.toggle()
        run_clock(w, self.clock, 30)
        self.assertEqual(w.engine.state, FINISHED)
        self.assertEqual(w.display_window.display.status, "SESI SELESAI")

    def test_preview_simulation_does_not_touch_timer_or_projector(self):
        w = self.win
        w._set_spins(0, 10, 0)
        proj_before = (w.display_window.display.text, w.display_window.display.status)
        for key, expect_status in (("paused", "JEDA"), ("finished", "WAKTU HABIS"), ("idle", ""),
                                   ("running", "")):
            QTest.mouseClick(w.sim_buttons[key], Qt.LeftButton)
            self.assertEqual(w.preview.status, expect_status, key)
            self.assertEqual(w.engine.state, IDLE)
            self.assertEqual((w.display_window.display.text, w.display_window.display.status), proj_before)
        w.set_preview_sim("finished")
        self.assertEqual(w.preview.mode, "finished")
        w.finished_edit.setText("SELESAI")                       # pratinjau ikut berubah langsung
        self.assertEqual(w.preview.status, "SELESAI")
        QTest.mouseClick(w.status_style_buttons["banner"], Qt.LeftButton)
        self.assertEqual(w.s["appearance"]["status_style"], "banner")
        self.assertEqual(w.preview.appearance["status_style"], "banner")
        self.assertEqual(w.display_window.display.appearance["status_style"], "banner")
        w.set_preview_sim("live")
        self.assertEqual(w.preview.status, "")

    def test_style_and_texts_saved_in_settings_and_presets(self):
        w = self.win
        w.status_style_buttons["full"].setChecked(True)
        w.paused_edit.setText("ISTIRAHAT")
        w.finished_edit.setText("SESI SELESAI")
        w.save_new_preset("Sesi panel")
        w.save_settings()
        w2 = new_window(self.home)
        try:
            self.assertEqual(w2.s["appearance"]["status_style"], "full")
            self.assertTrue(w2.status_style_buttons["full"].isChecked())
            self.assertEqual(w2.paused_edit.text(), "ISTIRAHAT")
            p = next(p for p in w2.s["presets"] if p["name"] == "Sesi panel")
            self.assertEqual(p["status"], {"style": "full", "paused_text": "ISTIRAHAT",
                                           "finished_text": "SESI SELESAI"})
            w2.status_style_buttons["banner"].setChecked(True)
            w2.paused_edit.setText("X")
            self.assertTrue(w2.load_preset("Sesi panel", confirm=False))
            self.assertEqual(w2.s["appearance"]["status_style"], "full")
            self.assertTrue(w2.status_style_buttons["full"].isChecked())
            self.assertEqual(w2.paused_edit.text(), "ISTIRAHAT")
        finally:
            w2.close()

    def test_old_presets_load_as_classic(self):
        old = {"presets": [
            {"name": "v1.0", "h": 0, "m": 3, "s": 0, "title": "Lama", "warn": 10},
            {"name": "v1.1", "h": 0, "m": 4, "s": 0, "title": "Lama 2", "warn": 20,
             "sound": {"tick": {"source": "builtin", "builtin": "kayu", "volume": 50},
                       "end": {"source": "none"}}}],
            "appearance": {"paused_text": "ISTIRAHAT"}}
        path = self.home / "lama.json"
        path.write_text(json.dumps(old), encoding="utf-8")
        from test_app import RecordingSound
        from timer_app.control import MainWindow
        w = MainWindow(SettingsStore(path), sound_player=RecordingSound())
        w.message_sink = []
        try:
            self.assertEqual(w.s["appearance"]["status_style"], "classic")
            for name, dur in (("v1.0", 180), ("v1.1", 240)):
                w.status_style_buttons["banner"].setChecked(True)
                self.assertTrue(w.load_preset(name, confirm=False))
                self.assertEqual(w.engine.duration, dur)
                self.assertEqual(w.s["appearance"]["status_style"], "classic", name)
                self.assertEqual(w.paused_edit.text(), "ISTIRAHAT")      # teks lama tidak dirusak
            self.assertEqual(w.s["sound"]["tick"]["builtin"], "kayu")
            self.assertEqual(w.s["sound"]["end"]["source"], "none")
        finally:
            w.close()

    def test_old_export_file_imports(self):
        import zipfile
        f = self.tmp / "v11.ertopreset"
        with zipfile.ZipFile(f, "w") as z:
            z.writestr("manifest.json", json.dumps({"format": "erto-timer-presets", "version": 1, "presets": [
                {"name": "Dari 1.1", "h": 0, "m": 2, "s": 0, "warn": 10}]}))
        w = self.win
        self.assertTrue(w.import_presets_dialog(str(f)))
        w.status_style_buttons["full"].setChecked(True)
        self.assertTrue(w.load_preset("Dari 1.1", confirm=False))
        self.assertEqual(w.s["appearance"]["status_style"], "classic")


# =========================================================== stopwatch
class TestStopwatchEngine(unittest.TestCase):
    def test_counting_pause_resume_lap_reset(self):
        c = FakeClock()
        sw = Stopwatch(clock=c)
        self.assertEqual((sw.state, sw.elapsed()), ("idle", 0.0))
        self.assertIsNone(sw.lap())                                  # lap hanya saat berjalan
        sw.start()
        c.advance(5.25)
        self.assertAlmostEqual(sw.elapsed(), 5.25)
        self.assertEqual(sw.lap(), (1, 5.25, 5.25))
        c.advance(2.5)
        n, lap, total = sw.lap()
        self.assertEqual(n, 2)
        self.assertAlmostEqual(lap, 2.5)
        self.assertAlmostEqual(total, 7.75)
        sw.pause()
        c.advance(100)
        self.assertAlmostEqual(sw.elapsed(), 7.75)
        self.assertIsNone(sw.lap())
        sw.toggle()
        c.advance(1)
        self.assertAlmostEqual(sw.elapsed(), 8.75)
        sw.reset()
        self.assertEqual((sw.state, sw.elapsed(), sw.laps, sw.busy), ("idle", 0.0, [], False))

    def test_format_and_export(self):
        self.assertEqual(format_elapsed(0), "00:00.00")
        self.assertEqual(format_elapsed(12.349), "00:12.34")             # dibulatkan ke bawah
        self.assertEqual(format_elapsed(3723.5, 1), "1:02:03.5")
        laps = [(1, 5.25, 5.25), (2, 2.5, 7.75)]
        tsv = laps_to_tsv(laps)
        self.assertEqual(tsv.splitlines(), ["Lap\tWaktu lap\tTotal", "1\t00:05.25\t00:05.25",
                                            "2\t00:02.50\t00:07.75"])
        csv = laps_to_csv(laps).splitlines()
        self.assertEqual(csv[0], "Lap,Waktu lap,Total,Waktu lap (detik),Total (detik)")
        self.assertEqual(csv[2], "2,00:02.50,00:07.75,2.50,7.75")

    def test_lap_columns_consistent(self):
        """Ditemukan saat uji EXE di Windows: lap 0,49996 dtk tampil 00:00.49 tetapi kolom detik
        0.500, dan jumlah lap ≠ total. Sekarang semua kolom memakai nilai 0,01 dtk yang sama."""
        import csv as csvmod
        laps = [(1, 0.49996, 0.49996), (2, 0.30104, 0.801)]
        rows = list(csvmod.reader(laps_to_csv(laps).splitlines()))[1:]
        self.assertEqual(rows[0], ["1", "00:00.49", "00:00.49", "0.49", "0.49"])
        self.assertEqual(rows[1], ["2", "00:00.31", "00:00.80", "0.31", "0.80"])
        self.assertAlmostEqual(sum(float(r[3]) for r in rows), float(rows[-1][4]))


class TestStopwatchUI(Base):
    def state(self):
        w = self.win
        return (w.sw_start.isEnabled(), w.sw_pause.text().split()[-1], w.sw_pause.isEnabled(),
                w.sw_lap.isEnabled(), w.sw_reset.isEnabled())

    def test_buttons_laps_copy_csv(self):
        w, c = self.win, self.clock
        self.assertTrue(w.request_mode("stopwatch"))
        self.assertEqual(w.mode_stack.currentIndex(), 1)
        self.assertEqual(w.display_window.display.text, "00:00")
        self.assertFalse(w.display_window.display.show_progress)
        self.assertEqual(self.state(), (True, "Jeda", False, False, False))
        QTest.mouseClick(w.sw_start, Qt.LeftButton)
        self.assertEqual(self.state(), (False, "Jeda", True, True, True))
        run_sw(w, c, 65.2, step=0.2)
        self.assertEqual(w.display_window.display.text, "01:05")
        self.assertEqual(w.display_window.display.suffix, ".2")
        QTest.mouseClick(w.sw_lap, Qt.LeftButton)
        run_sw(w, c, 3.0, step=0.2)
        w.handle_key(Qt.Key_L)                                          # pintasan L
        self.assertEqual(w.lap_table.rowCount(), 2)
        self.assertEqual(w.lap_table.item(0, 0).text(), "2")             # terbaru di atas
        self.assertEqual(w.lap_table.item(0, 1).text(), "00:03.00")
        QTest.mouseClick(w.sw_pause, Qt.LeftButton)
        self.assertEqual(self.state(), (False, "Lanjut", True, False, True))
        self.assertEqual(w.display_window.display.status, "JEDA")
        self.assertIn("Waktu lap", w.copy_laps())
        self.assertIn("00:03.00", QGuiApplication.clipboard().text())
        out = self.tmp / "lap"
        self.assertTrue(w.export_laps_csv(str(out)))
        text = (self.tmp / "lap.csv").read_text(encoding="utf-8-sig")
        self.assertEqual(len(text.strip().splitlines()), 3)
        QTest.mouseClick(w.sw_pause, Qt.LeftButton)
        self.assertEqual(self.state(), (False, "Jeda", True, True, True))
        QTest.mouseClick(w.sw_reset, Qt.LeftButton)
        self.assertEqual(self.state(), (True, "Jeda", False, False, False))
        self.assertEqual(w.lap_table.rowCount(), 0)
        self.assertEqual(w.display_window.display.text, "00:00")

    def test_space_r_keys_in_stopwatch(self):
        w = self.win
        w.request_mode("stopwatch")
        w.handle_key(Qt.Key_Space)
        self.assertEqual(w.stopwatch.state, "running")
        self.assertEqual(w.engine.state, IDLE)                           # hitung mundur tidak tersentuh
        w.handle_key(Qt.Key_Space)
        self.assertEqual(w.stopwatch.state, "paused")
        self.assertFalse(w.handle_key(Qt.Key_Plus))                      # +/- tidak berlaku di stopwatch
        w.handle_key(Qt.Key_R)
        self.assertEqual(w.stopwatch.state, "idle")

    def test_export_csv_without_laps_message(self):
        w = self.win
        w.request_mode("stopwatch")
        self.assertFalse(w.export_laps_csv(str(self.tmp / "x.csv")))
        self.assertEqual(w.message_sink[-1][1], "Ekspor lap")


class TestModeSwitch(Base):
    def test_switch_idle_no_confirmation(self):
        w = self.win
        self.assertTrue(w.request_mode("stopwatch"))
        self.assertEqual([m for m in w.message_sink if m[0] == "question"], [])
        self.assertTrue(w.mode_buttons["stopwatch"].isChecked())
        self.assertTrue(w.mode_actions["stopwatch"].isChecked())
        self.assertFalse(w.sim_buttons["finished"].isEnabled())
        self.assertTrue(w.request_mode("countdown"))
        self.assertTrue(w.sim_buttons["finished"].isEnabled())

    def test_running_countdown_asks_and_cancel_keeps_everything(self):
        w = self.win
        w._set_spins(0, 1, 0)
        w.engine.start()
        run_clock(w, self.clock, 5)
        w.auto_answer = False
        self.assertFalse(w.request_mode("stopwatch"))
        self.assertEqual(w.message_sink[-1][0], "question")
        self.assertIn("sedang berjalan", w.message_sink[-1][2])
        self.assertEqual((w.mode, w.engine.state), ("countdown", RUNNING))
        self.assertTrue(w.mode_buttons["countdown"].isChecked())          # pilihan sidebar dikembalikan
        self.assertAlmostEqual(w.engine.remaining(), 55)

    def test_running_countdown_confirm_resets_and_buttons_correct(self):
        w = self.win
        w._set_spins(0, 1, 0)
        w.engine.start()
        run_clock(w, self.clock, 5)
        w.auto_answer = True
        QTest.mouseClick(w.mode_buttons["stopwatch"], Qt.LeftButton)
        self.assertEqual(w.mode, "stopwatch")
        self.assertEqual(w.engine.state, IDLE)
        self.assertEqual(w.display_window.display.text, "00:00")
        self.assertEqual(w.display_window.display.status, "")
        self.assertTrue(w.sw_start.isEnabled())
        self.assertFalse(w.sw_pause.isEnabled())
        # kembali: hitung mundur dalam keadaan siap, tombol benar
        self.assertTrue(w.request_mode("countdown"))
        self.assertEqual(w.display_window.display.text, "01:00")
        self.assertTrue(w.btn_start.isEnabled())
        self.assertFalse(w.btn_pause.isEnabled())
        self.assertFalse(w.btn_reset.isEnabled())

    def test_stopwatch_with_laps_asks(self):
        w = self.win
        w.request_mode("stopwatch")
        w.stopwatch.start()
        run_sw(w, self.clock, 2)
        w.stopwatch.lap()
        w.stopwatch.pause()
        w.auto_answer = False
        self.assertFalse(w.request_mode("countdown"))
        self.assertIn("lap akan dihapus", w.message_sink[-1][2])
        self.assertEqual(len(w.stopwatch.laps), 1)
        w.auto_answer = True
        self.assertTrue(w.request_mode("countdown"))
        self.assertEqual(w.stopwatch.laps, [])

    def test_mode_persisted_and_preset_switches_to_countdown(self):
        w = self.win
        w.request_mode("stopwatch")
        w.save_settings()
        w2 = new_window(self.home)
        try:
            self.assertEqual(w2.mode, "stopwatch")
            self.assertEqual(w2.mode_stack.currentIndex(), 1)
            self.assertTrue(w2.load_preset("Presentasi 10 menit", confirm=False))
            self.assertEqual(w2.mode, "countdown")
            self.assertEqual(w2.engine.duration, 600)
        finally:
            w2.close()

    def test_no_countdown_sounds_in_stopwatch_mode(self):
        w = self.win
        w.request_mode("stopwatch")
        w.stopwatch.start()
        run_sw(w, self.clock, 12)
        self.assertNotIn("tick", w.sound.history)
        self.assertNotIn("end", w.sound.history)


# ================================================================ font & ikon
class TestFontsAndIcon(Base):
    def test_symbol_fonts_not_offered_and_fallback(self):
        fams = digit_font_families()
        self.assertTrue(fams)
        for bad in ("Segoe MDL2 Assets", "Segoe Fluent Icons", "Wingdings", "Webdings", "Marlett"):
            self.assertTrue(looks_like_symbol_font(bad))
            self.assertNotIn(bad, fams)
            used, reason = resolve_digit_family(bad)
            self.assertNotEqual(used, bad)
            self.assertTrue(reason)

    def test_old_settings_with_symbol_font_kept_but_display_uses_digit_font(self):
        w = self.win
        w.s["appearance"]["font_family"] = "Segoe MDL2 Assets"
        w._select_font_item("Segoe MDL2 Assets")
        w.apply_settings()
        self.assertEqual(w.s["appearance"]["font_family"], "Segoe MDL2 Assets")     # tidak dirusak
        self.assertNotEqual(w.display_window.display.family, "Segoe MDL2 Assets")
        self.assertIn("font simbol", w.font_note.text())
        self.assertTrue(w.font_combo.currentText().startswith("Segoe MDL2 Assets"))
        # memilih font normal menghapus catatan
        good = digit_font_families()[0]
        w.font_combo.setCurrentIndex(w.font_combo.findData(good))
        w.font_combo.activated.emit(w.font_combo.currentIndex())
        self.assertEqual(w.s["appearance"]["font_family"], good)
        self.assertEqual(w.font_note.text(), "")

    def test_icon_is_original_file(self):
        ico = ROOT / config.ICON_FILE
        orig = ROOT / "assets" / "ERTO-Timer-04.original.ico"
        digest = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()   # noqa: E731
        self.assertEqual(digest(ico), digest(orig))
        icon = QIcon(str(ico))
        sizes = {s.width() for s in icon.availableSizes()}
        self.assertTrue({16, 32, 48} <= sizes)
        spec = (ROOT / "ERTOTimer.spec").read_text(encoding="utf-8")
        self.assertIn('icon="assets/ERTO-Timer-04.ico"', spec)
        self.assertIn('name="ERTO Timer"', spec)


# ============================================================ dua monitor
class TestMultiScreen(unittest.TestCase):
    """Proses terpisah dengan dua layar virtual: tampilan di monitor kedua, jendela
    dipindah/diminimalkan, event loop tertahan, tampilan dipindah antar-layar."""

    def test_two_screens_timing(self):
        cfg = Path(tempfile.mkdtemp()) / "screens.json"
        cfg.write_text(json.dumps({"screens": [
            {"name": "Laptop", "x": 0, "y": 0, "width": 1366, "height": 768, "logicalDpi": 96,
             "logicalBaseDpi": 96, "dpr": 1},
            {"name": "Proyektor", "x": 1366, "y": 0, "width": 1920, "height": 1080, "logicalDpi": 96,
             "logicalBaseDpi": 96, "dpr": 1}]}), encoding="utf-8")
        out = Path(tempfile.mkdtemp()) / "res.json"
        # Path relatif: Qt memisahkan argumen platform dengan ':' sehingga "C:\..." akan terpotong.
        env = dict(os.environ, QT_QPA_PLATFORM="offscreen:configfile=screens.json")
        proc = subprocess.run([sys.executable, str(Path(__file__).resolve().with_name("multiscreen_check.py")),
                               str(out)], env=env, cwd=str(cfg.parent), capture_output=True, text=True,
                              timeout=120)
        self.assertEqual(proc.returncode, 0, proc.stderr[-2000:])
        r = json.loads(out.read_text(encoding="utf-8"))
        self.assertEqual(r["screens"], ["Laptop", "Proyektor"])
        self.assertEqual(r["default_target"], "Proyektor")                # proyektor dipilih otomatis
        self.assertEqual(r["display_screen"], "Proyektor")
        self.assertTrue(r["display_geometry_ok"])
        self.assertAlmostEqual(r["rem_after_block"], r["expected_after_block"], delta=0.1)
        self.assertEqual(r["display_screen_after_switch"], "Laptop")
        self.assertEqual(r["display_screen_back"], "Proyektor")
        self.assertAlmostEqual(r["finish_elapsed"], 3.0, delta=0.2)
        self.assertAlmostEqual(r["sw_elapsed"], r["sw_expected"], delta=0.1)
        self.assertEqual(r["sw_display_text"], "00:00")


if __name__ == "__main__":
    unittest.main(verbosity=2)
