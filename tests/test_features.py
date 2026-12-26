"""Uji fitur versi 1.1: status tombol, suara file sendiri, ekspor/impor preset,
migrasi pengaturan lama, branding ERTO Timer, dan tab Peringatan.

Jalankan:  python -m unittest discover -s tests -v
"""
import array
import json
import math
import os
import struct
import sys
import tempfile
import unittest
import wave
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from test_app import FakeClock, app, new_window, run_clock  # noqa: E402,F401

from PySide6.QtCore import Qt  # noqa: E402
from PySide6.QtTest import QTest  # noqa: E402

from timer_app import config  # noqa: E402
from timer_app.engine import FINISHED, IDLE, PAUSED, RUNNING  # noqa: E402
from timer_app.presets_io import import_presets  # noqa: E402
from timer_app.sound_library import sounds_dir  # noqa: E402
from timer_app.sounds import builtin_wav  # noqa: E402
from timer_app.storage import SettingsStore  # noqa: E402


# ------------------------------------------------------------------ helper
def make_wav(path, rate=44100, channels=1, bits=16, seconds=0.5, tag=1, freq=440.0, frames=None):
    """Tulis WAV dengan format bebas (termasuk 8/24-bit, float, kompresi palsu)."""
    n = int(rate * seconds) if frames is None else frames
    width = bits // 8
    out = bytearray()
    for i in range(n):
        v = 0.6 * math.sin(2 * math.pi * freq * i / rate)
        for _c in range(channels):
            if tag == 3:
                out += struct.pack("<f", v)
            elif width == 1:
                out += bytes([int(v * 127) + 128])
            elif width == 2:
                out += struct.pack("<h", int(v * 32767))
            elif width == 3:
                out += int(v * 8388607).to_bytes(3, "little", signed=True)
            else:
                out += struct.pack("<i", int(v * 2147483647))
    block = width * channels
    fmt = struct.pack("<HHIIHH", tag, channels, rate, rate * block, block, bits)
    body = b"WAVE" + b"fmt " + struct.pack("<I", len(fmt)) + fmt + b"data" + struct.pack("<I", len(out)) + bytes(out)
    Path(path).write_bytes(b"RIFF" + struct.pack("<I", len(body)) + body)
    return Path(path)


def wav_info(path):
    with wave.open(str(path)) as r:
        return r.getnchannels(), r.getsampwidth(), r.getframerate(), r.getnframes()


class Base(unittest.TestCase):
    def setUp(self):
        self.home = Path(tempfile.mkdtemp(prefix="erto_home_"))
        self._old_home = os.environ.get("ERTO_TIMER_HOME")
        os.environ["ERTO_TIMER_HOME"] = str(self.home)
        self.tmp = Path(tempfile.mkdtemp(prefix="erto_files_"))
        self.clock = FakeClock()
        self.win = new_window(self.home, self.clock)

    def tearDown(self):
        self.win.close()
        self.win.deleteLater()
        QTest.qWait(10)
        if self._old_home is None:
            os.environ.pop("ERTO_TIMER_HOME", None)
        else:
            os.environ["ERTO_TIMER_HOME"] = self._old_home

    def messages(self):
        return self.win.message_sink


# ------------------------------------------------------------- tombol kendali
class TestButtons(Base):
    def state(self):
        w = self.win
        return (w.btn_start.text().split()[-1], w.btn_start.isEnabled(),
                w.btn_pause.text().split()[-1], w.btn_pause.isEnabled(), w.btn_reset.isEnabled())

    def test_all_states(self):
        w, e = self.win, self.win.engine
        w._set_spins(0, 0, 10)
        self.assertEqual(self.state(), ("Mulai", True, "Jeda", False, False))       # diam
        QTest.mouseClick(w.btn_start, Qt.LeftButton)
        self.assertEqual(e.state, RUNNING)
        self.assertEqual(self.state(), ("Mulai", False, "Jeda", True, True))        # berjalan
        QTest.mouseClick(w.btn_pause, Qt.LeftButton)
        self.assertEqual(e.state, PAUSED)
        self.assertEqual(self.state(), ("Mulai", False, "Lanjut", True, True))      # dijeda
        self.assertEqual(w.btn_pause.objectName(), "start")                         # hijau
        QTest.mouseClick(w.btn_start, Qt.LeftButton)                                # nonaktif: tidak berbuat apa-apa
        self.assertEqual(e.state, PAUSED)
        QTest.mouseClick(w.btn_pause, Qt.LeftButton)
        self.assertEqual(e.state, RUNNING)
        self.assertEqual(self.state(), ("Mulai", False, "Jeda", True, True))
        self.assertEqual(w.btn_pause.objectName(), "pause")
        run_clock(w, self.clock, 12)                                                # habis, hitung lebih
        self.assertEqual(e.state, FINISHED)
        self.assertEqual(self.state(), ("Mulai", False, "Jeda", True, True))
        w.pause_or_resume()
        self.assertEqual(self.state(), ("Mulai", False, "Lanjut", True, True))
        QTest.mouseClick(w.btn_reset, Qt.LeftButton)
        self.assertEqual(e.state, IDLE)
        self.assertEqual(self.state(), ("Mulai", True, "Jeda", False, False))

    def test_keyboard_keeps_buttons_in_sync(self):
        w = self.win
        w._set_spins(0, 1, 0)
        w.handle_key(Qt.Key_Space)
        self.assertEqual(self.state(), ("Mulai", False, "Jeda", True, True))
        w.handle_key(Qt.Key_Space)
        self.assertEqual(self.state(), ("Mulai", False, "Lanjut", True, True))
        w.handle_key(Qt.Key_R)
        self.assertEqual(self.state(), ("Mulai", True, "Jeda", False, False))

    def test_finished_without_overtime(self):
        w, e = self.win, self.win.engine
        w._set("warning", "overtime", False)
        w._set_spins(0, 0, 3)
        e.start()
        run_clock(w, self.clock, 4)
        self.assertEqual(e.state, FINISHED)
        self.assertEqual(self.state(), ("Mulai", False, "Jeda", False, True))
        # Timer sudah berhenti di 00:00; menambah waktu TIDAK otomatis menjalankannya
        # (perilaku mesin timer versi 1.0 dipertahankan) -> tombol menawarkan "Lanjut".
        e.adjust(60)
        self.assertEqual(e.state, PAUSED)
        self.assertEqual(self.state(), ("Mulai", False, "Lanjut", True, True))
        QTest.mouseClick(w.btn_pause, Qt.LeftButton)
        self.assertEqual(e.state, RUNNING)
        self.assertEqual(self.state(), ("Mulai", False, "Jeda", True, True))

    def test_zero_duration_disables_start(self):
        w = self.win
        w._set_spins(0, 0, 0)
        self.assertFalse(w.btn_start.isEnabled())
        w._set_spins(0, 0, 5)
        self.assertTrue(w.btn_start.isEnabled())

    def test_reset_stops_sound(self):
        w = self.win
        w._set_spins(0, 0, 5)
        w.engine.start()
        before = w.sound.stops
        w.engine.reset()
        self.assertEqual(w.sound.stops, before + 1)


# --------------------------------------------------------------- suara sendiri
class TestCustomSounds(Base):
    def test_formats_are_converted_and_copied(self):
        w = self.win
        cases = [dict(rate=48000, channels=2, bits=16), dict(rate=22050, bits=8),
                 dict(bits=24, channels=2), dict(bits=32), dict(tag=3, bits=32, channels=2)]
        for i, kw in enumerate(cases):
            src = make_wav(self.tmp / f"suara{i}.wav", seconds=0.4, **kw)
            self.assertTrue(w.choose_sound_file("end", str(src)), (kw, self.messages()))
            cfg = w.s["sound"]["end"]
            stored = sounds_dir() / cfg["file"]
            self.assertTrue(stored.exists())
            ch, sw, rate, frames = wav_info(stored)
            self.assertEqual((ch, sw, rate), (1, 2, kw.get("rate", 44100)))
            self.assertAlmostEqual(frames / rate, 0.4, delta=0.01)
            self.assertEqual(cfg["original_name"], f"suara{i}.wav")

    def test_copy_survives_original_moved(self):
        src = make_wav(self.tmp / "Downloads_bel.wav", seconds=0.3)
        self.assertTrue(self.win.choose_sound_file("end", str(src)))
        src.unlink()                                       # file asal dihapus/dipindah
        self.win.save_settings()
        w2 = new_window(self.home)
        try:
            self.assertEqual(w2.s["sound"]["end"]["source"], "file")
            self.assertEqual(w2.sound.problems["end"], "")
            p = w2.sound.ready_path("end")
            self.assertIsNotNone(p)
            self.assertTrue(str(p).startswith(str(self.home)) or "ERTOTimer_sounds" in str(p))
        finally:
            w2.close()

    def test_tick_and_end_use_different_files(self):
        w = self.win
        a = make_wav(self.tmp / "ketuk.wav", seconds=0.1, freq=1000)
        b = make_wav(self.tmp / "habis.wav", seconds=0.8, freq=300)
        self.assertTrue(w.choose_sound_file("tick", str(a)))
        self.assertTrue(w.choose_sound_file("end", str(b)))
        t, e = w.s["sound"]["tick"], w.s["sound"]["end"]
        self.assertNotEqual(t["file"], e["file"])
        self.assertIn("ketuk.wav", w.sound_ui["tick"]["combo"].currentText())
        self.assertIn("habis.wav", w.sound_ui["end"]["combo"].currentText())
        self.assertNotEqual(w.sound.ready_path("tick"), w.sound.ready_path("end"))

    def test_long_sounds_trimmed(self):
        w = self.win
        src = make_wav(self.tmp / "panjang.wav", seconds=3.0)
        self.assertTrue(w.choose_sound_file("tick", str(src)))
        _, _, rate, frames = wav_info(sounds_dir() / w.s["sound"]["tick"]["file"])
        self.assertLessEqual(frames / rate, 1.0)
        self.assertIn("dipotong", w.statusBar().currentMessage())

    def test_invalid_files_give_clear_messages(self):
        w = self.win
        before = dict(w.s["sound"]["end"])
        (self.tmp / "teks.wav").write_text("ini bukan suara", encoding="utf-8")
        (self.tmp / "lagu.mp3").write_bytes(b"ID3\x03\x00\x00\x00" + b"\x00" * 200)
        (self.tmp / "kosong.wav").write_bytes(b"")
        (self.tmp / "folder.wav").mkdir()
        make_wav(self.tmp / "adpcm.wav", tag=2, bits=16)
        make_wav(self.tmp / "nol.wav", frames=0)
        (self.tmp / "suara.ogg").write_bytes(b"OggS" + b"\x00" * 100)
        cases = {
            "tidak_ada.wav": "tidak ditemukan",
            "teks.wav": "bukan file WAV",
            "lagu.mp3": "MP3",
            "kosong.wav": "kosong",
            "folder.wav": "folder",
            "adpcm.wav": "terkompresi",
            "nol.wav": "tidak berisi suara",
            "suara.ogg": "OGG",
        }
        for name, phrase in cases.items():
            w.message_sink.clear()
            self.assertFalse(w.choose_sound_file("end", str(self.tmp / name)), name)
            self.assertEqual(len(w.message_sink), 1, name)
            kind, title, text = w.message_sink[0]
            self.assertIn(phrase, text, name)
            self.assertEqual(w.s["sound"]["end"], before, name)        # pengaturan tidak berubah

    def test_missing_copy_falls_back_with_message(self):
        w = self.win
        src = make_wav(self.tmp / "alarm_saya.wav")
        self.assertTrue(w.choose_sound_file("end", str(src)))
        w.save_settings()
        (sounds_dir() / w.s["sound"]["end"]["file"]).unlink()           # salinan hilang
        w2 = new_window(self.home)
        try:
            msg = w2.sound.problems["end"]
            self.assertIn("alarm_saya.wav", msg)
            self.assertIn("tidak ditemukan", msg)
            self.assertIn("Bel", msg)                                    # cadangan disebut
            self.assertTrue(w2.sound_ui["end"]["status"].isVisibleTo(w2.sound_ui["end"]["status"].parentWidget()))
            self.assertEqual(w2.tabs.tabText(w2.sound_tab_index), "Suara ⚠")
            self.assertIsNotNone(w2.sound.ready_path("end"))             # tetap berbunyi (bawaan)
            self.assertTrue(w2.choose_sound_file("end", str(src)))       # pilih lagi -> beres
            self.assertEqual(w2.sound.problems["end"], "")
            self.assertEqual(w2.tabs.tabText(w2.sound_tab_index), "Suara")
        finally:
            w2.close()

    def test_corrupted_copy_detected(self):
        w = self.win
        src = make_wav(self.tmp / "x.wav")
        self.assertTrue(w.choose_sound_file("tick", str(src)))
        (sounds_dir() / w.s["sound"]["tick"]["file"]).write_bytes(b"rusak")
        w.apply_settings()
        self.assertIn("x.wav", w.sound.problems["tick"])

    def test_no_sound_option(self):
        w = self.win
        combo = w.sound_ui["tick"]["combo"]
        combo.setCurrentIndex(combo.findData("none"))
        w._on_sound_source_chosen("tick")
        self.assertEqual(w.s["sound"]["tick"]["source"], "none")
        self.assertIsNone(w.sound.ready_path("tick"))
        self.assertFalse(w.sound_ui["tick"]["play"].isEnabled())
        self.assertFalse(w.sound_ui["tick"]["slider"].isEnabled())
        w.preview_sound("tick")
        self.assertNotIn("tick", w.sound.history)
        self.assertIn("Tanpa suara", w.statusBar().currentMessage())

    def test_builtin_choice_and_preview_stop(self):
        w = self.win
        combo = w.sound_ui["end"]["combo"]
        combo.setCurrentIndex(combo.findData("builtin:gong"))
        w._on_sound_source_chosen("end")
        self.assertEqual(w.s["sound"]["end"], dict(w.s["sound"]["end"], source="builtin", builtin="gong"))
        stops = w.sound.stops
        QTest.mouseClick(w.sound_ui["end"]["play"], Qt.LeftButton)
        self.assertEqual(w.sound.history[-1], "end")
        self.assertEqual(w.sound.stops, stops + 1)                      # Dengarkan menghentikan yang lama
        QTest.mouseClick(w.sound_ui["end"]["stop"], Qt.LeftButton)
        self.assertEqual(w.sound.stops, stops + 2)

    def test_choosing_file_item_without_file_cancel_reverts(self):
        w = self.win
        combo = w.sound_ui["tick"]["combo"]
        orig = w.s["sound"]["tick"]["source"]
        w.choose_sound_file = lambda slot, path=None: False              # simulasi dialog dibatalkan
        combo.setCurrentIndex(combo.findData("file"))
        w._on_sound_source_chosen("tick")
        self.assertEqual(w.s["sound"]["tick"]["source"], orig)
        self.assertEqual(combo.currentData(), f"builtin:{w.s['sound']['tick']['builtin']}")

    def test_volume_slider_scales_file(self):
        w = self.win
        w.sound_ui["tick"]["slider"].setValue(30)
        self.assertEqual(w.s["sound"]["tick"]["volume"], 30)
        p = w.sound.ready_path("tick")
        with wave.open(str(p)) as r:
            a = array.array("h", r.readframes(r.getnframes()))
        with wave.open(str(builtin_wav("bip"))) as r:
            b = array.array("h", r.readframes(r.getnframes()))
        self.assertLess(max(map(abs, a)), max(map(abs, b)) * 0.2)
        w.sound_ui["tick"]["slider"].setValue(0)
        self.assertIsNone(w.sound.ready_path("tick"))

    def test_unused_copies_cleaned_but_preset_copies_kept(self):
        w = self.win
        a = make_wav(self.tmp / "a.wav", freq=500)
        b = make_wav(self.tmp / "b.wav", freq=700)
        c = make_wav(self.tmp / "c.wav", freq=900)
        w.choose_sound_file("end", str(a))
        file_a = w.s["sound"]["end"]["file"]
        w.save_new_preset("Pakai A")
        w.choose_sound_file("end", str(b))
        file_b = w.s["sound"]["end"]["file"]
        w.choose_sound_file("end", str(c))
        names = {f.name for f in sounds_dir().glob("snd_*.wav")}
        self.assertIn(file_a, names)            # masih dipakai preset
        self.assertNotIn(file_b, names)         # tidak dipakai lagi -> dihapus


# --------------------------------------------------------- preset + ekspor/impor
class TestPresetSoundsAndTransfer(Base):
    def test_preset_remembers_sound(self):
        w = self.win
        src = make_wav(self.tmp / "q_and_a.wav")
        w.choose_sound_file("end", str(src))
        w.sound_ui["end"]["slider"].setValue(55)
        w.save_new_preset("Tanya jawab")
        combo = w.sound_ui["end"]["combo"]
        combo.setCurrentIndex(combo.findData("builtin:alarm"))
        w._on_sound_source_chosen("end")
        self.assertTrue(w.load_preset("Tanya jawab", confirm=False))
        self.assertEqual(w.s["sound"]["end"]["source"], "file")
        self.assertEqual(w.s["sound"]["end"]["original_name"], "q_and_a.wav")
        self.assertEqual(w.s["sound"]["end"]["volume"], 55)
        self.assertIn("q_and_a.wav", combo.currentText())

    def test_old_preset_without_sound_keeps_current_sound(self):
        w = self.win
        w.sound_ui["end"]["slider"].setValue(42)
        self.assertTrue(w.load_preset("Presentasi 10 menit", confirm=False))
        self.assertEqual(w.s["sound"]["end"]["volume"], 42)

    def test_export_import_to_another_pc(self):
        w = self.win
        tick = make_wav(self.tmp / "tik.wav", seconds=0.1, freq=1200)
        end = make_wav(self.tmp / "gong_kantor.wav", seconds=0.7, freq=200)
        w.choose_sound_file("tick", str(tick))
        w.choose_sound_file("end", str(end))
        w._set_spins(0, 12, 0)
        w.title_edit.setText("Keynote")
        w.save_new_preset("Keynote 12 menit")
        out = self.tmp / "preset_saya"
        self.assertTrue(w.export_presets_dialog(str(out)))
        exported = Path(str(out) + config.PRESET_EXT)
        self.assertTrue(exported.exists())
        with zipfile.ZipFile(exported) as z:
            names = z.namelist()
        self.assertIn("manifest.json", names)
        self.assertEqual(len([n for n in names if n.startswith("sounds/")]), 2)
        self.assertEqual(w.message_sink[-1][1], "Ekspor selesai")

        # --- "PC lain": folder data aplikasi baru & kosong; file asal tidak ada
        tick.unlink()
        end.unlink()
        other = Path(tempfile.mkdtemp(prefix="erto_pc2_"))
        os.environ["ERTO_TIMER_HOME"] = str(other)
        w2 = new_window(other)
        try:
            self.assertTrue(w2.import_presets_dialog(str(exported)))
            names2 = [p["name"] for p in w2.s["presets"]]
            self.assertIn("Keynote 12 menit", names2)
            self.assertIn("Presentasi 10 menit (impor)", names2)      # bentrok nama -> diganti
            self.assertTrue(w2.load_preset("Keynote 12 menit", confirm=False))
            self.assertEqual(w2.engine.duration, 720)
            for slot, orig in (("tick", "tik.wav"), ("end", "gong_kantor.wav")):
                cfg = w2.s["sound"][slot]
                self.assertEqual((cfg["source"], cfg["original_name"]), ("file", orig))
                self.assertTrue((other / "sounds" / cfg["file"]).exists())
                self.assertEqual(w2.sound.problems[slot], "")
            self.assertFalse([m for m in w2.message_sink if m[1] == "Suara preset bermasalah"])
        finally:
            w2.close()

    def test_export_reports_missing_sound(self):
        w = self.win
        src = make_wav(self.tmp / "hilang.wav")
        w.choose_sound_file("end", str(src))
        w.save_new_preset("P")
        (sounds_dir() / w.s["sound"]["end"]["file"]).unlink()
        self.assertTrue(w.export_presets_dialog(str(self.tmp / "e.ertopreset")))
        kind, title, text = w.message_sink[-1]
        self.assertEqual(kind, "warning")
        self.assertIn("hilang.wav", text)

    def test_import_rejects_bad_files(self):
        w = self.win
        bad = self.tmp / "acak.ertopreset"
        bad.write_bytes(os.urandom(300))
        nomani = self.tmp / "nomani.ertopreset"
        with zipfile.ZipFile(nomani, "w") as z:
            z.writestr("lain.txt", "x")
        wrongfmt = self.tmp / "salah.ertopreset"
        with zipfile.ZipFile(wrongfmt, "w") as z:
            z.writestr("manifest.json", json.dumps({"format": "lain", "presets": []}))
        badjson = self.tmp / "json.ertopreset"
        with zipfile.ZipFile(badjson, "w") as z:
            z.writestr("manifest.json", "{rusak")
        cases = {bad: "bukan file preset", nomani: "manifest", wrongfmt: "bukan file preset",
                 badjson: "rusak", self.tmp / "tidakada.ertopreset": "tidak ditemukan"}
        n = len(w.s["presets"])
        for path, phrase in cases.items():
            w.message_sink.clear()
            self.assertFalse(w.import_presets_dialog(str(path)), path.name)
            kind, title, text = w.message_sink[0]
            self.assertEqual(title, "Impor gagal")
            self.assertIn(phrase, text, path.name)
        self.assertEqual(len(w.s["presets"]), n)

    def test_import_ignores_unsafe_entries_and_bad_sounds(self):
        good = make_wav(self.tmp / "ok.wav").read_bytes()
        manifest = {"format": "erto-timer-presets", "version": 1, "presets": [
            {"name": "Aman", "h": 0, "m": 2, "s": 0, "sound": {
                "end": {"source": "file", "file": "snd_0123456789abcdef.wav", "original_name": "ok.wav", "volume": 80},
                "tick": {"source": "file", "file": "snd_ffffffffffffffff.wav", "original_name": "rusak.wav"}}},
            {"name": "", "h": 1},                                         # tidak valid
            {"name": "Angka aneh", "h": 99, "m": -5, "s": "x"},           # tidak valid (s)
        ]}
        f = self.tmp / "campur.ertopreset"
        with zipfile.ZipFile(f, "w") as z:
            z.writestr("manifest.json", json.dumps(manifest))
            z.writestr("sounds/snd_0123456789abcdef.wav", good)
            z.writestr("sounds/snd_ffffffffffffffff.wav", b"RIFFrusak")
            z.writestr("sounds/../../jahat.wav", good)
        res = import_presets(f, set())
        self.assertEqual([p["name"] for p in res["presets"]], ["Aman"])
        snd = res["presets"][0]["sound"]
        self.assertEqual(snd["end"]["source"], "file")
        self.assertTrue((sounds_dir() / snd["end"]["file"]).exists())
        self.assertEqual(snd["tick"]["source"], "builtin")               # suara rusak -> bawaan
        text = "\n".join(res["warnings"])
        self.assertIn("jahat.wav", text)
        self.assertIn("rusak.wav", text)
        self.assertFalse((self.home.parent / "jahat.wav").exists())
        self.assertFalse((self.home / "jahat.wav").exists())


# ------------------------------------------------------------- migrasi & merek
class TestMigrationAndBranding(Base):
    def test_v1_settings_converted(self):
        src = make_wav(self.tmp / "lama.wav")
        old = {"duration": {"h": 0, "m": 7, "s": 0},
               "sound": {"tick_sound": "kayu", "tick_volume": 40, "tick_custom": "",
                         "end_sound": "custom", "end_volume": 65, "end_custom": str(src)},
               "presets": [{"name": "Lama", "h": 0, "m": 1, "s": 0}]}
        path = self.home / "v1.json"
        path.write_text(json.dumps(old), encoding="utf-8")
        st = SettingsStore(path)
        snd = st["sound"]
        self.assertEqual(snd["tick"], {"source": "builtin", "builtin": "kayu", "file": "",
                                       "original_name": "", "volume": 40})
        self.assertEqual((snd["end"]["source"], snd["end"]["original_name"], snd["end"]["volume"]),
                         ("file", "lama.wav", 65))
        self.assertNotIn("tick_sound", snd)
        self.assertEqual(st["duration"]["m"], 7)
        self.assertEqual(st["presets"][0]["name"], "Lama")

    def test_v1_missing_custom_sound_notice(self):
        old = {"sound": {"end_sound": "custom", "end_custom": str(self.tmp / "hilang.wav")}}
        path = self.home / "v1b.json"
        path.write_text(json.dumps(old), encoding="utf-8")
        st = SettingsStore(path)
        self.assertEqual(st["sound"]["end"]["source"], "builtin")
        self.assertTrue(any("tidak ditemukan" in n for n in st.notices))

    def test_legacy_folder_moved(self):
        base = Path(tempfile.mkdtemp())
        saved = {k: os.environ.pop(k, None) for k in ("ERTO_TIMER_HOME", "PRESENTATION_TIMER_HOME")}
        old_x, old_a = os.environ.get("XDG_CONFIG_HOME"), os.environ.get("APPDATA")
        os.environ["XDG_CONFIG_HOME"] = str(base)
        os.environ["APPDATA"] = str(base)
        try:
            (base / "PresentationTimer").mkdir()
            (base / "PresentationTimer" / "settings.json").write_text(
                json.dumps({"appearance": {"title": "Judul lama"}}), encoding="utf-8")
            st = SettingsStore()
            self.assertEqual(st.path, base / "ERTOTimer" / "settings.json")
            self.assertTrue(st.path.exists())
            self.assertEqual(st["appearance"]["title"], "Judul lama")
            self.assertTrue(st.notices)
        finally:
            for k, v in (("XDG_CONFIG_HOME", old_x), ("APPDATA", old_a)):
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v
            for k, v in saved.items():
                if v is not None:
                    os.environ[k] = v

    def test_branding(self):
        w = self.win
        self.assertEqual(w.windowTitle(), f"ERTO Timer {config.APP_VERSION}")
        self.assertIn("ERTO Timer", w.display_window.windowTitle())
        spec = (ROOT / "ERTOTimer.spec").read_text(encoding="utf-8")
        self.assertIn('name="ERTO Timer"', spec)
        ver = (ROOT / "version_info.txt").read_text(encoding="utf-8")
        for needle in ("'ProductName', 'ERTO Timer'", "'FileDescription', 'ERTO Timer'",
                       "'OriginalFilename', 'ERTO Timer.exe'", config.APP_VERSION):
            self.assertIn(needle, ver)
        bat = (ROOT / "build_windows.bat").read_text(encoding="utf-8")
        self.assertIn(r"dist\ERTO Timer.exe", bat)
        self.assertNotIn("Timer Presentasi", spec + ver + bat)


class TestWarningTab(Base):
    def test_summary_and_quick_buttons(self):
        w = self.win
        w.warn_spin.setValue(10)
        self.assertTrue(w.warn_quick[10].isChecked())
        self.assertFalse(w.warn_quick[30].isChecked())
        self.assertIn("10 detik terakhir", w.warning_summary.text())
        QTest.mouseClick(w.warn_quick[60], Qt.LeftButton)
        self.assertEqual(w.s["warning"]["start_seconds"], 60)
        self.assertIn("1 menit terakhir", w.warning_summary.text())
        w._set("warning", "tick_enabled", False)
        w._set("warning", "color_enabled", False)
        self.assertIn("tidak ada peringatan", w.warning_summary.text())
        w._set("warning", "overtime", False)
        self.assertIn("berhenti di 00:00", w.warning_summary.text())


if __name__ == "__main__":
    unittest.main(verbosity=2)
