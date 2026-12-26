"""Stopwatch berbasis waktu nyata (jam monotonic), dengan pencatatan lap.

Seperti mesin hitung mundur, waktu dihitung dari selisih jam sistem, bukan dari
jumlah 'tick' QTimer. Jadi tidak melambat saat jendela dipindah/diminimalkan.
"""
from __future__ import annotations

import time

from PySide6.QtCore import QObject, QTimer, Qt, Signal

from .config import REFRESH_MS

IDLE, RUNNING, PAUSED = "idle", "running", "paused"


def format_elapsed(seconds: float, decimals: int = 2) -> str:
    """00:12.34 / 1:02:03.45 (dibulatkan ke bawah agar tidak 'melompat' maju)."""
    seconds = max(0.0, seconds)
    scale = 10 ** decimals
    total = int(seconds * scale + 1e-6)
    whole, frac = divmod(total, scale)
    h, rem = divmod(whole, 3600)
    m, s = divmod(rem, 60)
    base = f"{h}:{m:02d}:{s:02d}" if h else f"{m:02d}:{s:02d}"
    return f"{base}.{frac:0{decimals}d}" if decimals else base


class Stopwatch(QObject):
    updated = Signal(float)
    state_changed = Signal(str)
    lap_added = Signal(int, float, float)      # nomor, waktu lap, total
    laps_cleared = Signal()

    def __init__(self, clock=time.monotonic, parent=None):
        super().__init__(parent)
        self._clock = clock
        self._acc = 0.0
        self._start = 0.0
        self._running = False
        self._started = False
        self.laps: list[tuple[int, float, float]] = []
        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.PreciseTimer)
        self._timer.setInterval(REFRESH_MS)
        self._timer.timeout.connect(self.poll)

    # ---- status
    def elapsed(self) -> float:
        if self._running:
            return self._acc + (self._clock() - self._start)
        return self._acc

    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def state(self) -> str:
        if not self._started:
            return IDLE
        return RUNNING if self._running else PAUSED

    @property
    def busy(self) -> bool:
        """Ada data yang akan hilang bila di-reset (berjalan, dijeda, atau ada lap)."""
        return self._started or bool(self.laps)

    # ---- perintah
    def start(self) -> None:
        if self._running:
            return
        self._started = True
        self._start = self._clock()
        self._running = True
        self._timer.start()
        self.state_changed.emit(self.state)
        self.poll()

    def pause(self) -> None:
        if not self._running:
            return
        self._acc += self._clock() - self._start
        self._running = False
        self._timer.stop()
        self.state_changed.emit(self.state)
        self.poll()

    def toggle(self) -> None:
        self.pause() if self._running else self.start()

    def reset(self) -> None:
        self._running = False
        self._started = False
        self._acc = 0.0
        self._timer.stop()
        had_laps = bool(self.laps)
        self.laps = []
        if had_laps:
            self.laps_cleared.emit()
        self.state_changed.emit(self.state)
        self.poll()

    def lap(self) -> tuple[int, float, float] | None:
        """Catat waktu antara. Hanya saat berjalan."""
        if not self._running:
            return None
        total = self.elapsed()
        prev = self.laps[-1][2] if self.laps else 0.0
        entry = (len(self.laps) + 1, total - prev, total)
        self.laps.append(entry)
        self.lap_added.emit(*entry)
        return entry

    def poll(self) -> None:
        self.updated.emit(self.elapsed())


def quantize_laps(laps, decimals=2):
    """Bulatkan total ke bawah (seperti tampilan langsung), lalu hitung waktu lap
    dari total yang sudah dibulatkan. Dengan begitu jumlah waktu lap selalu sama
    persis dengan total yang tertulis. Hasil: [(nomor, lap_detik, total_detik)]."""
    scale = 10 ** decimals
    out, prev = [], 0
    for n, _lap, total in laps:
        q = int(total * scale + 1e-6)
        out.append((n, (q - prev) / scale, q / scale))
        prev = q
    return out


def laps_as_rows(laps, decimals=2):
    return [(str(n), format_elapsed(lap, decimals), format_elapsed(total, decimals))
            for n, lap, total in quantize_laps(laps, decimals)]


def laps_to_tsv(laps) -> str:
    lines = ["Lap\tWaktu lap\tTotal"]
    lines += ["\t".join(r) for r in laps_as_rows(laps)]
    return "\n".join(lines) + "\n"


def laps_to_csv(laps) -> str:
    """CSV (pemisah koma, UTF-8). Kolom detik memakai titik desimal agar mudah diolah;
    nilainya sama persis dengan kolom waktu (sama-sama dibulatkan ke 0,01 detik)."""
    import csv
    import io
    buf = io.StringIO()
    w = csv.writer(buf, lineterminator="\r\n")
    w.writerow(["Lap", "Waktu lap", "Total", "Waktu lap (detik)", "Total (detik)"])
    for (n, lap, total), row in zip(quantize_laps(laps), laps_as_rows(laps)):
        w.writerow([n, row[1], row[2], f"{lap:.2f}", f"{total:.2f}"])
    return buf.getvalue()
