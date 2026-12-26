"""Pustaka suara pengguna: validasi, konversi, dan penyimpanan salinan lokal.

Saat Anda memilih file suara, file itu TIDAK dipakai langsung dari lokasinya
(mis. folder Downloads). Isinya diperiksa, diubah ke WAV PCM 16-bit mono, lalu
disalin ke  <folder data aplikasi>/sounds/snd_<hash>.wav . Jadi suara tetap
berbunyi walaupun file asal dipindah atau dihapus. Nama salinan berasal dari
hash isinya, sehingga file yang sama tidak tersimpan dua kali dan aman
dipindah antar-PC lewat ekspor preset.

Format yang didukung: WAV (PCM 8/16/24/32-bit atau float 32-bit, mono/stereo).
MP3, M4A, OGG, FLAC, dll. ditolak dengan pesan yang menjelaskan cara mengubahnya.
"""
from __future__ import annotations

import array
import hashlib
import io
import os
import re
import struct
import sys
import wave
from pathlib import Path

from .storage import settings_dir

MAX_FILE_BYTES = 50 * 1024 * 1024
MAX_SECONDS = {"tick": 1.0, "end": 60.0}      # suara lebih panjang dipotong
NAME_RE = re.compile(r"^snd_[0-9a-f]{16}\.wav$")

CONVERT_HINT = ("Gunakan file WAV. Anda dapat mengubah file ke WAV secara offline, "
                "misalnya dengan Audacity: File > Export Audio > WAV.")


class SoundFileError(Exception):
    """Kesalahan yang pesannya siap ditampilkan ke pengguna."""


def sounds_dir() -> Path:
    d = settings_dir() / "sounds"
    d.mkdir(parents=True, exist_ok=True)
    return d


# ------------------------------------------------------------ pembacaan WAV
def _sniff_format(head: bytes) -> str | None:
    if head[:3] == b"ID3" or (len(head) > 1 and head[0] == 0xFF and (head[1] & 0xE0) == 0xE0):
        return "MP3"
    if head[:4] == b"OggS":
        return "OGG"
    if head[:4] == b"fLaC":
        return "FLAC"
    if head[4:8] == b"ftyp":
        return "M4A/MP4"
    if head[:4] == b"FORM":
        return "AIFF"
    if head[:4] == b"0&\xb2u":
        return "WMA"
    return None


def decode_wav_bytes(data: bytes, label: str = "File") -> tuple[int, array.array]:
    """Uraikan WAV -> (sample_rate, array('h') mono). Melempar SoundFileError."""
    if len(data) < 12 or data[:4] != b"RIFF" or data[8:12] != b"WAVE":
        kind = _sniff_format(data[:16])
        if kind:
            raise SoundFileError(f"{label} berformat {kind}, yang belum didukung.\n{CONVERT_HINT}")
        raise SoundFileError(f"{label} bukan file WAV yang valid (isi file tidak dikenali).\n{CONVERT_HINT}")

    fmt = None
    pcm = None
    pos = 12
    while pos + 8 <= len(data):
        cid = data[pos:pos + 4]
        size = struct.unpack_from("<I", data, pos + 4)[0]
        body = data[pos + 8:pos + 8 + size]
        if cid == b"fmt " and len(body) >= 16:
            fmt = struct.unpack_from("<HHIIHH", body, 0)
            if fmt[0] == 0xFFFE and len(body) >= 26:      # WAVE_FORMAT_EXTENSIBLE
                sub = struct.unpack_from("<H", body, 24)[0]
                fmt = (sub,) + fmt[1:]
        elif cid == b"data":
            pcm = body
            break
        pos += 8 + size + (size & 1)

    if fmt is None or pcm is None:
        raise SoundFileError(f"{label} rusak: bagian format atau data suara tidak ditemukan.")
    tag, channels, rate, _byterate, block, bits = fmt
    if tag not in (1, 3):
        raise SoundFileError(f"{label} memakai WAV terkompresi (kode format {tag}), yang belum didukung.\n"
                             "Simpan ulang sebagai WAV PCM 16-bit.")
    if channels < 1 or channels > 8 or not (4000 <= rate <= 384000):
        raise SoundFileError(f"{label} memiliki pengaturan audio yang tidak wajar "
                             f"({channels} kanal, {rate} Hz).")
    width = bits // 8
    if (tag == 1 and width not in (1, 2, 3, 4)) or (tag == 3 and width not in (4, 8)) \
            or block != width * channels:
        raise SoundFileError(f"{label} memakai {bits}-bit yang belum didukung.")
    frames = len(pcm) // block
    if frames == 0:
        raise SoundFileError(f"{label} tidak berisi suara (durasi 0 detik).")
    pcm = pcm[:frames * block]

    # -> nilai float per sampel (-1..1) untuk 8/24/float; 16/32 langsung integer
    n = frames * channels
    if tag == 3:
        vals = struct.unpack(f"<{n}{'f' if width == 4 else 'd'}", pcm)
        ints = [int(max(-1.0, min(1.0, v)) * 32767) for v in vals]
    elif width == 2:
        a = array.array("h")
        a.frombytes(pcm)
        if sys.byteorder == "big":
            a.byteswap()
        ints = a
    elif width == 1:
        ints = [(b - 128) << 8 for b in pcm]
    elif width == 3:
        ints = [int.from_bytes(pcm[i:i + 3], "little", signed=True) >> 8 for i in range(0, len(pcm), 3)]
    else:
        vals = struct.unpack(f"<{n}i", pcm)
        ints = [v >> 16 for v in vals]

    if channels == 1:
        mono = array.array("h", ints)
    else:
        mono = array.array("h", (sum(ints[i:i + channels]) // channels for i in range(0, n, channels)))
    return rate, mono


def read_sound_file(path: str | os.PathLike) -> tuple[int, array.array]:
    p = Path(path)
    name = f"File “{p.name}”"
    if not p.exists():
        raise SoundFileError(f"{name} tidak ditemukan.\nLokasi: {p}\nMungkin sudah dipindah atau dihapus.")
    if p.is_dir():
        raise SoundFileError(f"“{p.name}” adalah folder, bukan file suara.")
    try:
        size = p.stat().st_size
        if size == 0:
            raise SoundFileError(f"{name} kosong (0 byte).")
        if size > MAX_FILE_BYTES:
            raise SoundFileError(f"{name} terlalu besar ({size / 1048576:.0f} MB). "
                                 f"Batas {MAX_FILE_BYTES // 1048576} MB.")
        data = p.read_bytes()
    except PermissionError:
        raise SoundFileError(f"{name} tidak bisa dibaca (akses ditolak). "
                             "Tutup aplikasi lain yang memakai file ini, lalu coba lagi.") from None
    except OSError as e:
        raise SoundFileError(f"{name} tidak bisa dibaca: {e.strerror or e}") from None
    return decode_wav_bytes(data, name)


def encode_wav(rate: int, mono: array.array) -> bytes:
    buf = io.BytesIO()
    data = array.array("h", mono)
    if sys.byteorder == "big":
        data.byteswap()
    with wave.open(buf, "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(data.tobytes())
    return buf.getvalue()


def _trim(rate: int, mono: array.array, seconds: float) -> tuple[array.array, bool]:
    limit = int(rate * seconds)
    if len(mono) <= limit:
        return mono, False
    out = mono[:limit]
    fade = min(len(out), int(rate * 0.03))           # fade-out 30 ms agar tidak "klik"
    for i in range(fade):
        j = limit - fade + i
        out[j] = int(out[j] * (fade - i) / fade)
    return out, True


def store_wav_bytes(wav_bytes: bytes) -> str:
    """Simpan WAV ke folder sounds dengan nama berbasis hash. Kembalikan nama."""
    name = f"snd_{hashlib.sha256(wav_bytes).hexdigest()[:16]}.wav"
    dest = sounds_dir() / name
    if not dest.exists() or dest.stat().st_size != len(wav_bytes):
        tmp = dest.with_suffix(".tmp")
        tmp.write_bytes(wav_bytes)
        os.replace(tmp, dest)
    return name


def import_sound(path: str | os.PathLike, slot: str) -> dict:
    """Periksa, konversi, dan salin file suara ke data aplikasi.

    Kembalikan dict: file (nama salinan), original_name, seconds, trimmed.
    """
    rate, mono = read_sound_file(path)
    mono, trimmed = _trim(rate, mono, MAX_SECONDS.get(slot, 60.0))
    name = store_wav_bytes(encode_wav(rate, mono))
    return {"file": name, "original_name": Path(path).name,
            "seconds": round(len(mono) / rate, 2), "trimmed": trimmed}


def stored_path(name: str) -> Path | None:
    if not name or not NAME_RE.match(name):
        return None
    return sounds_dir() / name


def check_stored(name: str, original_name: str = "") -> tuple[Path | None, str]:
    """Pastikan salinan suara masih ada & valid. Kembalikan (path, pesan_error)."""
    label = f"“{original_name or name}”"
    p = stored_path(name)
    if p is None:
        return None, f"Suara {label} tidak dikenali. Pilih file lagi."
    if not p.exists():
        return None, (f"Salinan suara {label} tidak ditemukan di folder data aplikasi "
                      f"({p.parent}). Pilih file lagi.")
    try:
        decode_wav_bytes(p.read_bytes(), f"Salinan suara {label}")
    except SoundFileError as e:
        return None, f"{e}\nPilih file lagi."
    except OSError as e:
        return None, f"Salinan suara {label} tidak bisa dibaca: {e}"
    return p, ""


def cleanup_unused(referenced: set[str]) -> list[str]:
    """Hapus salinan suara yang tidak dipakai lagi oleh pengaturan/preset mana pun."""
    removed = []
    for f in sounds_dir().glob("snd_*.wav"):
        if f.name not in referenced:
            try:
                f.unlink()
                removed.append(f.name)
            except OSError:
                pass
    return removed


def referenced_files(settings: dict) -> set[str]:
    names = set()
    cfgs = [settings.get("sound", {})] + [p.get("sound", {}) for p in settings.get("presets", [])]
    for cfg in cfgs:
        for slot in ("tick", "end"):
            c = (cfg or {}).get(slot) or {}
            if c.get("source") == "file" and c.get("file"):
                names.add(c["file"])
    return names
