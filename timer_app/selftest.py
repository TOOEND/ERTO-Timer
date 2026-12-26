"""Uji otomatis pada aplikasi/EXE yang sudah jadi:  "ERTO Timer.exe" --selftest --out <folder>

Menjalankan aplikasi sungguhan (jendela, tombol, suara, tema, layar penuh) dengan
jam nyata, lalu menulis laporan (laporan.txt / laporan.json) dan tangkapan layar
ke <folder>. Pengaturan pengguna tidak disentuh bila ERTO_TIMER_HOME diarahkan
ke folder sementara (build_windows.bat melakukannya).
"""
from __future__ import annotations

import json
import shutil
import tempfile
import time
import traceback
from pathlib import Path

from PySide6.QtCore import QEventLoop, QTimer
from PySide6.QtGui import QColor, QGuiApplication


def wait(ms: int) -> None:
    loop = QEventLoop()
    QTimer.singleShot(ms, loop.quit)
    loop.exec()


def wait_until(cond, timeout_ms: int, step_ms: int = 20) -> bool:
    end = time.monotonic() + timeout_ms / 1000.0
    while time.monotonic() < end:
        if cond():
            return True
        wait(step_ms)
    return cond()


class Report:
    def __init__(self, out: Path):
        self.out = out
        self.items = []

    def check(self, name: str, ok: bool, detail: str = ""):
        self.items.append({"uji": name, "ok": bool(ok), "detail": detail})
        return ok

    def shot(self, widget, fname: str):
        try:
            widget.grab().save(str(self.out / fname))
        except Exception:
            pass

    @property
    def ok(self):
        return all(i["ok"] for i in self.items)

    def write(self, extra: dict):
        data = {"ok": self.ok, "hasil": self.items, **extra}
        (self.out / "laporan.json").write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        lines = [f"HASIL: {'LULUS' if self.ok else 'GAGAL'}  ({sum(i['ok'] for i in self.items)}/{len(self.items)})"]
        for k, v in extra.items():
            lines.append(f"{k}: {v}")
        lines.append("")
        for i in self.items:
            lines.append(f"[{'OK ' if i['ok'] else 'GAGAL'}] {i['uji']}  {i['detail']}")
        (self.out / "laporan.txt").write_text("\n".join(lines) + "\n", encoding="utf-8")


def run(app, win, out_dir: str | None) -> int:
    from . import config
    from . import theme as theme_mod
    from .engine import FINISHED, IDLE, PAUSED, RUNNING
    from .sounds import PEAK, builtin_wav, output_device_status

    out = Path(out_dir) if out_dir else Path(tempfile.mkdtemp(prefix="erto_selftest_"))
    out.mkdir(parents=True, exist_ok=True)
    r = Report(out)
    win.store.save = lambda: None                 # jangan ubah pengaturan pengguna
    win.message_sink = []                         # tanpa kotak dialog; konfirmasi = Ya
    win.show()
    wait(300)
    screens = QGuiApplication.screens()
    extra = {"versi": f"{config.APP_NAME} {config.APP_VERSION}",
             "layar": [f"{s.name()} {s.geometry().width()}x{s.geometry().height()}" for s in screens],
             "perangkat_suara": output_device_status() or "tersedia"}

    def step(name, fn):
        try:
            fn()
        except Exception:
            r.check(name, False, "ERROR: " + traceback.format_exc(limit=3).replace("\n", " | "))

    # 1. identitas
    def ident():
        icon = app.windowIcon()
        sizes = sorted({s.width() for s in icon.availableSizes()})
        r.check("identitas: judul jendela", win.windowTitle() == f"{config.APP_NAME} {config.APP_VERSION}",
                win.windowTitle())
        r.check("identitas: ikon 16/32/48 tersedia", all(x in sizes for x in (16, 32, 48)), f"ukuran {sizes}")
    step("identitas", ident)

    # 2. hitung mundur: Mulai, Jeda, Lanjut, Reset + ketepatan waktu
    def countdown():
        win.request_mode("countdown")
        win._set_spins(0, 0, 3)
        win.s["warning"]["start_seconds"] = 2
        win.sound.history.clear()
        t0 = time.monotonic()
        fin = {}
        win.engine.finished.connect(lambda: fin.setdefault("t", time.monotonic()))
        win.btn_start.click()
        r.check("hitung mundur: Mulai", win.engine.state == RUNNING and not win.btn_start.isEnabled()
                and "Jeda" in win.btn_pause.text())
        wait(600)
        win.btn_pause.click()
        paused_rem = win.engine.remaining()
        r.check("hitung mundur: Jeda", win.engine.state == PAUSED and "Lanjut" in win.btn_pause.text(),
                f"sisa {paused_rem:.2f}s")
        wait(700)
        r.check("hitung mundur: waktu berhenti saat jeda", abs(win.engine.remaining() - paused_rem) < 1e-6)
        win.btn_pause.click()
        r.check("hitung mundur: Lanjut", win.engine.state == RUNNING and "Jeda" in win.btn_pause.text())
        ok = wait_until(lambda: "t" in fin, 4000)
        run_time = fin.get("t", time.monotonic()) - t0 - 0.7
        r.check("hitung mundur: selesai tepat waktu", ok and abs(run_time - 3.0) < 0.2,
                f"durasi berjalan {run_time:.3f}s (target 3,000s)")
        r.check("hitung mundur: bunyi tiap detik & waktu habis diminta",
                win.sound.history.count("tick") == 2 and win.sound.history.count("end") == 1,
                str(win.sound.history))
        r.check("hitung mundur: status waktu habis", win.engine.state == FINISHED and
                win.display_window.display.status == win.status_text("finished"))
        r.shot(win, "01_hitung_mundur_habis.png")
        win.btn_reset.click()
        r.check("hitung mundur: Reset", win.engine.state == IDLE and win.btn_start.isEnabled()
                and not win.btn_pause.isEnabled())
    step("hitung mundur", countdown)

    # 3. jendela diminimalkan / sibuk tetap tepat
    def minimized():
        win._set_spins(0, 0, 2)
        t0 = time.monotonic()
        win.engine.start()
        win.showMinimized()
        time.sleep(0.8)                         # event loop tertahan (komputer sibuk / jendela diseret)
        wait(400)
        rem = win.engine.remaining()
        expect = 2.0 - (time.monotonic() - t0)
        win.showNormal()
        wait(200)
        r.check("ketepatan: saat diminimalkan & sibuk", abs(rem - expect) < 0.1,
                f"sisa {rem:.3f}s, seharusnya ±{expect:.3f}s")
        win.engine.reset()
    step("minimize", minimized)

    # 4. suara: perangkat, bawaan 100% tanpa clipping, file kustom disalin, Dengarkan/Hentikan
    def sound():
        import array
        import wave
        win.sound.errors.clear()
        r.check("suara: perangkat output", not output_device_status(), extra["perangkat_suara"])
        win.sound_ui["end"]["slider"].setValue(100)
        p = win.sound.ready_path("end")
        with wave.open(str(p)) as w:
            a = array.array("h", w.readframes(w.getnframes()))
        pk = max(abs(x) for x in a) / 32767
        r.check("suara: volume 100% = puncak maksimum tanpa clipping", 0.93 <= pk <= PEAK + 0.002,
                f"puncak {pk:.3f} (maks {PEAK:.3f})")
        src = Path(tempfile.mkdtemp()) / "uji_suara_kustom.wav"
        shutil.copy(builtin_wav("lonceng"), src)
        ok = win.choose_sound_file("end", str(src))
        src.unlink()
        win.apply_settings(save=False)
        r.check("suara: file kustom disalin, tetap jalan setelah file asal dihapus",
                ok and win.sound.ready_path("end") is not None and not win.sound.problems["end"])
        win.preview_sound("end")
        wait(400)
        win.stop_sounds()
        win.preview_sound("tick")
        wait(200)
        r.check("suara: Dengarkan & Hentikan tanpa galat", not win.sound.errors, str(win.sound.errors))
    step("suara", sound)

    # 5. tema: Terang / Gelap / Ikuti Windows; proyektor tidak berubah
    def themes():
        win._set_spins(0, 5, 0)
        disp = win.display_window.display
        disp.resize(640, 360)
        before = disp.grab().toImage()
        for choice in ("light", "dark", "system"):
            win.set_theme(choice, save=False)
            wait(150)
            bg = app.palette().window().color().name().upper()
            r.check(f"tema: {choice}", bg == theme_mod.COLORS[win.theme_name]["window"].upper(),
                    f"tema aktif {win.theme_name}, latar {bg}")
            r.shot(win, f"02_tema_{choice}.png")
        after = disp.grab().toImage()
        same = all(QColor(before.pixel(x, y)) == QColor(after.pixel(x, y))
                   for x in range(0, before.width(), 16) for y in range(0, before.height(), 16))
        r.check("tema: warna proyektor tidak berubah", same)
    step("tema", themes)

    # 6. gaya status + teks kustom panjang (tidak terpotong)
    def status():
        disp = win.display_window.display
        disp.resize(1280, 720)
        win._set("appearance", "paused_text", "ISTIRAHAT SEJENAK SEBELUM SESI BERIKUTNYA")
        win._set("appearance", "finished_text", "SESI SELESAI")
        win.engine.start()
        wait(100)
        for st_name, action in (("jeda", win.engine.pause), ("habis", lambda: win.engine.adjust(-9999))):
            action()
            wait(50)
            for style in ("classic", "banner", "full"):
                win._set("appearance", "status_style", style)
                img = disp.grab()
                img.save(str(out / f"03_status_{style}_{st_name}.png"))
                L = disp.last_layout
                rect = L.get("status_rect")
                fits = rect is not None and L["status_text_w"] <= rect.width() + 0.5 and \
                    L["status_text_h"] <= rect.height() + 0.5
                r.check(f"status: {style} / {st_name}", fits and L.get("style") == style,
                        f"{len(L.get('status_lines', []))} baris, {L.get('status_px')} px")
        win.engine.reset()
        win._set("appearance", "status_style", "classic")
    step("status", status)

    # 7. stopwatch + lap + CSV
    def stopwatch():
        sw = win.stopwatch
        r.check("stopwatch: ganti mode", win.request_mode("stopwatch") and win.mode == "stopwatch"
                and win.display_window.display.text == "00:00")
        t0 = time.monotonic()
        win.sw_start.click()
        wait(500)
        win.sw_lap.click()
        wait(300)
        win.sw_lap.click()
        win.sw_pause.click()
        real = time.monotonic() - t0
        r.check("stopwatch: Mulai/Lap/Jeda", sw.state == "paused" and len(sw.laps) == 2 and
                "Lanjut" in win.sw_pause.text() and win.lap_table.rowCount() == 2,
                f"{len(sw.laps)} lap")
        r.check("stopwatch: ketepatan", abs(sw.elapsed() - real) < 0.1, f"{sw.elapsed():.3f}s vs {real:.3f}s")
        win.sw_pause.click()
        wait(200)
        win.sw_pause.click()
        csv_path = out / "04_lap.csv"
        r.check("stopwatch: ekspor CSV", win.export_laps_csv(str(csv_path)) and
                csv_path.read_text(encoding="utf-8-sig").count("\n") == 3)
        r.check("stopwatch: salin", "Waktu lap" in win.copy_laps())
        r.shot(win, "04_stopwatch.png")
        win.sw_reset.click()
        r.check("stopwatch: Reset", sw.state == "idle" and not sw.laps and win.lap_table.rowCount() == 0)
        win.request_mode("countdown")
    step("stopwatch", stopwatch)

    # 8. layar penuh (di layar terpilih; monitor kedua bila ada)
    def fullscreen():
        win._set_spins(0, 5, 0)
        target = win.target_screen()
        win.show_display_fullscreen()
        wait(600)
        dw = win.display_window
        on_target = dw.screen() is not None and dw.screen().name() == target.name()
        r.check("layar penuh: tampil", dw.isVisible() and dw.isFullScreen() and on_target,
                f"layar {dw.screen().name() if dw.screen() else '?'}")
        r.shot(dw, "05_layar_penuh.png")
        from PySide6.QtCore import Qt
        r.check("layar penuh: Esc keluar", win.handle_key(Qt.Key_Escape) and not dw.isFullScreen()
                and not dw.isVisible())
        win.handle_key(Qt.Key_F11)
        wait(300)
        r.check("layar penuh: F11 masuk lagi", dw.isVisible() and dw.isFullScreen())
        win.handle_key(Qt.Key_F11)
        wait(200)
        r.check("layar penuh: F11 keluar", not dw.isVisible())
        if len(screens) > 1:
            r.check("monitor kedua: tersedia & diuji", target is not QGuiApplication.primaryScreen(),
                    f"target {target.name()}")
        else:
            extra["monitor_kedua"] = "TIDAK ADA — bagian monitor kedua belum diuji"
    step("layar penuh", fullscreen)

    r.write(extra)
    win.close()
    return 0 if r.ok else 1
