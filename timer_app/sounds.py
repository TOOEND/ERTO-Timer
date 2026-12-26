"""Suara peringatan.

Semua suara bawaan DIBUAT OTOMATIS (sintesis) saat aplikasi berjalan, jadi
tidak perlu file tambahan dan tetap jalan offline. File suara sendiri
dikelola oleh sound_library.py (disalin ke folder data aplikasi).

==> MENAMBAH SUARA BAWAAN BARU <==
1. Buat fungsi yang mengembalikan list sampel float (-1..1) pada RATE Hz.
2. Daftarkan di TICK_SOUNDS atau END_SOUNDS:  "kunci": ("Label", fungsi)
"""
from __future__ import annotations

import array
import math
import os
import random
import struct
import sys
import tempfile
import wave
import zlib
from pathlib import Path

RATE = 44100


# ----------------------------------------------------------------- sintesis
# Catatan kenyaringan: speaker laptop/proyektor hampir tidak memutar nada di bawah
# ~250 Hz, jadi suara bawaan memakai nada 500–3000 Hz dengan peluruhan yang tidak
# terlalu cepat. Semua suara dinormalkan ke puncak PEAK (−0,5 dBFS): paling keras
# tanpa clipping.
PEAK = 10 ** (-0.5 / 20)


def normalize(samples, peak=PEAK):
    m = max((abs(x) for x in samples), default=0.0)
    if m <= 0:
        return list(samples)
    k = peak / m
    return [x * k for x in samples]


def _env(i, n, attack=0.004, release=0.02):
    t = i / RATE
    a = min(1.0, t / attack) if attack else 1.0
    r = min(1.0, (n - i) / (release * RATE)) if release else 1.0
    return a * r


def _tone(freq, dur, decay=0.0, partials=((1, 1.0),), attack=0.004, release=0.02):
    n = int(RATE * dur)
    out = []
    for i in range(n):
        t = i / RATE
        v = sum(a * math.sin(2 * math.pi * freq * m * t) for m, a in partials)
        e = _env(i, n, attack, release) * (math.exp(-decay * t) if decay else 1.0)
        out.append(e * v)
    return normalize(out, 1.0)


def _silence(dur):
    return [0.0] * int(RATE * dur)


def _mix(*tracks):
    n = max(len(t) for t in tracks)
    out = [0.0] * n
    for tr in tracks:
        for i, v in enumerate(tr):
            out[i] += v
    return normalize(out, 1.0)


# Suara ketukan (setiap detik)
def tick_bip():
    return _tone(880, 0.15, partials=((1, 1.0), (2, 0.30), (3, 0.12)), release=0.03)


def tick_bip_high():
    return _tone(1320, 0.12, partials=((1, 1.0), (2, 0.25)), release=0.03)


def tick_click():
    rnd = random.Random(7)
    n = int(RATE * 0.05)
    raw = [math.exp(-i / (RATE * 0.012)) * (0.25 * rnd.uniform(-1, 1) +
           math.sin(2 * math.pi * 1800 * i / RATE)) for i in range(n)]
    return normalize(raw, 1.0)


def tick_wood():
    return _tone(1050, 0.13, decay=16, partials=((1, 1.0), (2.76, 0.45), (5.4, 0.2)), attack=0.001)


# Suara waktu habis
def end_bell():
    strike = _tone(880, 1.6, decay=1.1, partials=((1, 1.0), (2, 0.55), (3, 0.3), (4.2, 0.2)),
                   attack=0.002, release=0.1)
    return _mix(strike, _silence(0.7) + strike)


def end_alarm():
    out = []
    for k in range(4):
        out += _tone(988 if k % 2 == 0 else 740, 0.22, partials=((1, 1), (3, 0.2)))
        out += _silence(0.06)
    return out * 2


def end_chime():
    notes = [523.25, 659.25, 783.99, 1046.5]
    tracks = []
    for k, f in enumerate(notes):
        tracks.append(_silence(0.22 * k) + _tone(f, 1.4, decay=1.0,
                      partials=((1, 1.0), (2, 0.35), (3, 0.12)), attack=0.003, release=0.1))
    return _mix(*tracks)


def end_gong():
    return _tone(220, 2.4, decay=0.45,
                 partials=((1, 1.0), (1.49, 0.7), (2.0, 0.6), (2.73, 0.5), (3.9, 0.35), (5.1, 0.2)),
                 attack=0.01, release=0.3)


def end_buzzer():
    n = int(RATE * 1.2)
    out = []
    for i in range(n):
        t = i / RATE
        v = math.tanh(2.5 * math.sin(2 * math.pi * 330 * t)) * 0.7 + 0.3 * math.sin(2 * math.pi * 660 * t)
        out.append(v * _env(i, n, 0.01, 0.05))
    return normalize(out, 1.0)


TICK_SOUNDS = {
    "bip": ("Bip", tick_bip),
    "bip_tinggi": ("Bip tinggi", tick_bip_high),
    "klik": ("Klik", tick_click),
    "kayu": ("Ketukan kayu", tick_wood),
}
END_SOUNDS = {
    "bel": ("Bel", end_bell),
    "lonceng": ("Lonceng 4 nada", end_chime),
    "alarm": ("Alarm", end_alarm),
    "gong": ("Gong", end_gong),
    "buzzer": ("Buzzer", end_buzzer),
}


def _write_wav(path: Path, samples) -> None:
    samples = normalize(samples, PEAK)          # tidak pernah melebihi −0,5 dBFS
    frames = b"".join(struct.pack("<h", int(round(s * 32767))) for s in samples)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(RATE)
        w.writeframes(frames)


def sound_cache_dir() -> Path:
    d = Path(tempfile.gettempdir()) / "ERTOTimer_sounds_v3"
    d.mkdir(parents=True, exist_ok=True)
    return d


def builtin_wav(key: str) -> Path | None:
    entry = TICK_SOUNDS.get(key) or END_SOUNDS.get(key)
    if not entry:
        return None
    path = sound_cache_dir() / f"{key}.wav"
    if not path.exists() or path.stat().st_size < 100:
        _write_wav(path, entry[1]())
    return path


# ------------------------------------------------------------------ pemutar
SLOTS = ("tick", "end")
SOURCES = ("none", "builtin", "file")
DEFAULT_BUILTIN = {"tick": "bip", "end": "bel"}
SLOT_LABEL = {"tick": "bunyi tiap detik", "end": "bunyi waktu habis"}


def sanitize_slot_cfg(slot: str, cfg) -> dict:
    """Pastikan konfigurasi satu jenis suara lengkap & aman (mis. dari file impor)."""
    cfg = cfg if isinstance(cfg, dict) else {}
    catalog = TICK_SOUNDS if slot == "tick" else END_SOUNDS
    source = cfg.get("source") if cfg.get("source") in SOURCES else "builtin"
    builtin = cfg.get("builtin") if cfg.get("builtin") in catalog else DEFAULT_BUILTIN[slot]
    try:
        volume = max(0, min(100, int(cfg.get("volume", 80))))
    except (TypeError, ValueError):
        volume = 80
    file = cfg.get("file") if isinstance(cfg.get("file"), str) else ""
    orig = cfg.get("original_name") if isinstance(cfg.get("original_name"), str) else ""
    if source == "file" and not file:
        source = "builtin"
    return {"source": source, "builtin": builtin, "file": file, "original_name": orig[:200], "volume": volume}


def sanitize_sound_cfg(cfg) -> dict:
    cfg = cfg if isinstance(cfg, dict) else {}
    return {slot: sanitize_slot_cfg(slot, cfg.get(slot)) for slot in SLOTS}


MAX_BOOST = 10 ** (30 / 20)     # file yang sangat pelan dinaikkan paling banyak +30 dB


def volume_gain(volume_pct: int) -> float:
    """Kurva volume: 100% = 0 dB, 80% ≈ −2,9 dB, 50% ≈ −9 dB, 0% = senyap."""
    v = max(0, min(100, int(volume_pct))) / 100.0
    return v ** 1.5


def _read_pcm16(path: Path):
    with wave.open(str(path), "rb") as r:
        params = r.getparams()
        frames = r.readframes(r.getnframes())
    if params.sampwidth != 2:
        return params, None
    data = array.array("h")
    data.frombytes(frames)
    if sys.byteorder == "big":
        data.byteswap()
    return params, data


def _scaled_wav(src: Path, volume: float) -> Path:
    """Siapkan salinan WAV pada volume tertentu.

    Gain dihitung relatif terhadap puncak file: pada 100% puncak dibawa tepat ke
    −0,5 dBFS (level maksimum tanpa clipping), apa pun kenyaringan file aslinya.
    Hasil di-cache per (file, volume)."""
    vol_pct = int(round(volume * 100))
    st = src.stat()
    tag = zlib.crc32(f"{src.resolve()}|{st.st_mtime_ns}|{st.st_size}".encode())
    dst = sound_cache_dir() / f"v{vol_pct:03d}_{tag:08x}_{src.stem[:40]}.wav"
    if dst.exists():
        return dst
    try:
        params, data = _read_pcm16(src)
        if data is None or not len(data):
            return src
        peak = max(abs(min(data)), abs(max(data)))
        if peak == 0:
            return src
        target = PEAK * 32767
        g = min(MAX_BOOST, target / peak) * volume_gain(vol_pct)
        if abs(g - 1.0) < 0.005:
            return src
        gi = int(g * 65536)
        data = array.array("h", [max(-32767, min(32767, (x * gi) >> 16)) for x in data])
        if sys.byteorder == "big":
            data.byteswap()
        tmp = dst.with_suffix(".tmp")
        with wave.open(str(tmp), "wb") as w:
            w.setparams(params)
            w.writeframes(data.tobytes())
        os.replace(tmp, dst)
        return dst
    except (wave.Error, EOFError, OSError):
        return src


def output_device_status() -> str:
    """Kosong bila ada perangkat output suara; selain itu pesan untuk pengguna."""
    if sys.platform == "win32":
        try:
            import ctypes
            if ctypes.windll.winmm.waveOutGetNumDevs() == 0:
                return ("Tidak ada perangkat output suara yang aktif (speaker/headset). "
                        "Timer tetap berjalan tanpa bunyi. Periksa pengaturan Sound di Windows.")
        except Exception:
            pass
    return ""


class SoundPlayer:
    """Memutar bunyi tiap detik ("tick") dan bunyi waktu habis ("end").

    * Windows : winsound (bawaan Windows, offline, latensi rendah).
    * Lainnya : paplay/aplay bila ada, atau bunyi sistem (untuk pengembangan).
    Volume diterapkan dengan menskalakan sampel WAV; volume Windows tidak diubah.
    Jika file suara pilihan hilang/rusak, dipakai suara bawaan sebagai cadangan
    dan pesannya tersedia di .problems[slot]. Kegagalan memutar (mis. perangkat
    suara dicabut) dicatat di .last_error dan dilaporkan lewat .on_error, tanpa
    pernah menghentikan timer.
    """

    def __init__(self):
        self._src = {s: None for s in SLOTS}      # file sumber yang dipakai
        self._vol = {s: 0.8 for s in SLOTS}
        self._ready = {s: None for s in SLOTS}    # file siap putar (sudah diskalakan)
        self.problems = {s: "" for s in SLOTS}
        self.device_problem = ""
        self.last_error = ""
        self.on_error = None                      # fungsi(pesan) dari jendela utama
        self.history = []           # dicatat untuk pengujian
        self.errors = []
        self._linux_cmd = None
        self._procs = []
        if sys.platform != "win32":
            import shutil
            for cmd in ("paplay", "aplay"):
                if shutil.which(cmd):
                    self._linux_cmd = cmd
                    break

    def configure(self, sound_cfg: dict) -> None:
        from .sound_library import check_stored
        self.device_problem = output_device_status()
        for slot in SLOTS:
            c = sanitize_slot_cfg(slot, (sound_cfg or {}).get(slot))
            self.problems[slot] = ""
            if c["source"] == "none":
                path = None
            elif c["source"] == "file":
                path, err = check_stored(c["file"], c["original_name"])
                if path is None:
                    fb = DEFAULT_BUILTIN[slot]
                    label = (TICK_SOUNDS if slot == "tick" else END_SOUNDS)[fb][0]
                    self.problems[slot] = f"{err}\nSementara memakai suara bawaan “{label}”."
                    path = builtin_wav(fb)
            else:
                path = builtin_wav(c["builtin"])
            vol = c["volume"] / 100.0
            if path != self._src[slot] or vol != self._vol[slot]:
                self._ready[slot] = None             # disiapkan ulang saat perlu
            self._src[slot], self._vol[slot] = path, vol

    def prepare(self) -> None:
        """Siapkan file berskala volume (dipanggil setelah pengaturan berubah)."""
        for slot in SLOTS:
            try:
                self.ready_path(slot)
            except OSError as e:
                self._report(f"Suara tidak bisa disiapkan: {e}")

    def ready_path(self, slot: str):
        src, vol = self._src.get(slot), self._vol.get(slot, 0)
        if src is None or vol <= 0:
            return None
        if self._ready.get(slot) is None or not Path(self._ready[slot]).exists():
            self._ready[slot] = _scaled_wav(src, vol)
        return self._ready[slot]

    def _report(self, msg: str) -> None:
        self.last_error = msg
        self.errors.append(msg)
        if self.on_error:
            try:
                self.on_error(msg)
            except Exception:
                pass

    def _play_file(self, path: Path) -> None:
        """Putar file secara asinkron (dapat diganti saat pengujian)."""
        if sys.platform == "win32":
            import winsound
            winsound.PlaySound(str(path), winsound.SND_FILENAME | winsound.SND_ASYNC | winsound.SND_NODEFAULT)
        elif self._linux_cmd:
            import subprocess
            self._procs = [p for p in self._procs if p.poll() is None]
            self._procs.append(subprocess.Popen([self._linux_cmd, str(path)],
                                                stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
        else:
            from PySide6.QtWidgets import QApplication
            QApplication.beep()

    def play(self, slot: str) -> None:
        self.history.append(slot)
        try:
            path = self.ready_path(slot)
        except OSError as e:
            self._report(f"Suara tidak bisa disiapkan: {e}. Timer tetap berjalan.")
            return
        if path is None:
            return
        if self.device_problem:
            self._report(self.device_problem)
            return
        try:
            self._play_file(path)
        except Exception as e:      # jangan pernah menghentikan timer karena suara
            self._report(f"Suara gagal diputar ({e}). Timer tetap berjalan. "
                         "Periksa speaker/headset dan pengaturan Sound di Windows.")

    def stop_all(self) -> None:
        self.history.append("stop")
        if sys.platform == "win32":
            try:
                import winsound
                winsound.PlaySound(None, 0)
            except Exception:
                pass
        for p in self._procs:
            if p.poll() is None:
                p.terminate()
        self._procs = []
