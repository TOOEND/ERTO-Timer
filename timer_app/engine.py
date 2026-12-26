"""Mesin hitung mundur berbasis waktu nyata.

Sisa waktu SELALU dihitung dari jam monotonic sistem (time.monotonic):
    sisa = waktu_selesai - sekarang
QTimer hanya dipakai untuk menyegarkan tampilan, jadi bila jendela dipindah,
komputer sibuk, atau event loop sempat tertahan, timer tidak ikut melambat.
"""
from __future__ import annotations

import math
import time

from PySide6.QtCore import QObject, QTimer, Qt, Signal

from .config import REFRESH_MS

IDLE, RUNNING, PAUSED, FINISHED = "idle", "running", "paused", "finished"


def format_time(seconds: float) -> str:
    """Format detik ke 'MM:SS' / 'H:MM:SS'. Nilai negatif = kelebihan waktu (+)."""
    if seconds > 0:
        total = int(math.ceil(seconds - 1e-9))   # 9.3 dtk tampil "00:10"
        sign = ""
    else:
        total = int(math.floor(-seconds + 1e-9))  # kelebihan waktu
        sign = "+" if total > 0 else ""
    h, rem = divmod(total, 3600)
    m, s = divmod(rem, 60)
    if h:
        return f"{sign}{h}:{m:02d}:{s:02d}"
    return f"{sign}{m:02d}:{s:02d}"


class TimerEngine(QObject):
    updated = Signal(float)          # sisa detik (negatif = kelebihan)
    state_changed = Signal(str)
    second_changed = Signal(int)     # detik tampilan (ceil) berubah
    finished = Signal()

    def __init__(self, clock=time.monotonic, parent=None):
        super().__init__(parent)
        self._clock = clock
        self._duration = 600.0
        self._remaining = 600.0      # dipakai saat tidak berjalan
        self._end = 0.0              # dipakai saat berjalan
        self._running = False
        self._started = False
        self._finished_emitted = False
        self._last_second = None
        self.overtime = True
        self._timer = QTimer(self)
        self._timer.setTimerType(Qt.PreciseTimer)
        self._timer.setInterval(REFRESH_MS)
        self._timer.timeout.connect(self.poll)

    # ---- status -----------------------------------------------------------
    @property
    def duration(self) -> float:
        return self._duration

    def remaining(self) -> float:
        if self._running:
            return self._end - self._clock()
        return self._remaining

    @property
    def is_running(self) -> bool:
        return self._running

    @property
    def state(self) -> str:
        if not self._started:
            return IDLE
        if self._finished_emitted:
            return FINISHED
        return RUNNING if self._running else PAUSED

    # ---- perintah ---------------------------------------------------------
    def set_duration(self, seconds: float) -> None:
        self._duration = max(0.0, float(seconds))
        if not self._started:
            self._remaining = self._duration
            self._emit_update()

    def start(self) -> None:
        if self._running:
            return
        if not self._started:
            self._remaining = self._duration
            self._finished_emitted = False
        if self._remaining <= 0 and not (self._finished_emitted and self.overtime):
            return
        self._started = True
        self._end = self._clock() + self._remaining
        self._running = True
        self._last_second = None
        self._timer.start()
        self.state_changed.emit(self.state)
        self.poll()

    def pause(self) -> None:
        if not self._running:
            return
        self._remaining = self._end - self._clock()
        self._running = False
        self._timer.stop()
        self.state_changed.emit(self.state)
        self._emit_update()

    def toggle(self) -> None:
        """Space: mulai bila diam, jeda bila berjalan, lanjut bila dijeda."""
        if self._running:
            self.pause()
        else:
            self.start()

    def reset(self) -> None:
        self._running = False
        self._started = False
        self._finished_emitted = False
        self._timer.stop()
        self._remaining = self._duration
        self._last_second = None
        self.state_changed.emit(self.state)
        self._emit_update()

    def adjust(self, delta: float) -> None:
        """Tambah (+) / kurangi (-) waktu. Saat diam mengubah durasi."""
        if not self._started:
            self.set_duration(max(0.0, self._duration + delta))
            return
        if self._running:
            self._end += delta
            if self._end - self._clock() < 0 and not self._finished_emitted:
                self._end = self._clock()          # langsung habis, tidak minus
        else:
            self._remaining += delta
            if self._remaining < 0 and not self._finished_emitted:
                self._remaining = 0.0
        # menambah waktu setelah habis -> kembali ke hitung mundur
        if self._finished_emitted and self.remaining() > 0:
            self._finished_emitted = False
            self.state_changed.emit(self.state)
        self.poll()

    # ---- loop -------------------------------------------------------------
    def poll(self) -> None:
        rem = self.remaining()
        if rem <= 0 and self._started and not self._finished_emitted:
            self._finished_emitted = True
            if not self.overtime and self._running:
                self._remaining = 0.0
                self._running = False
                self._timer.stop()
                rem = 0.0
            self.state_changed.emit(self.state)
            self._emit_update(rem)
            self.finished.emit()
            return
        self._emit_update(rem)

    def _emit_update(self, rem: float | None = None) -> None:
        rem = self.remaining() if rem is None else rem
        sec = int(math.ceil(rem - 1e-9)) if rem > 0 else 0
        if sec != self._last_second:
            self._last_second = sec
            self.second_changed.emit(sec)
        self.updated.emit(rem)
