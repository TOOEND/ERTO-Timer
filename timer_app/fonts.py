"""Pemilihan font angka yang aman.

Font simbol/ikon (mis. Segoe MDL2 Assets, Segoe Fluent Icons, Wingdings) tidak
punya angka biasa sehingga timer akan tampil sebagai kotak/ikon. Font seperti
itu tidak ditawarkan di daftar, dan jika pengaturan/preset lama memakainya,
tampilan otomatis memakai font angka pengganti TANPA mengubah pengaturan.
"""
from __future__ import annotations

from functools import lru_cache

from PySide6.QtGui import QFont, QFontDatabase, QFontMetricsF

SYMBOL_NAME_HINTS = ("mdl2", "fluent icons", "wingdings", "webdings", "marlett", "emoji",
                     "symbol", "dings", "icons", "bookshelf", "ms reference specialty",
                     "mt extra", "holomdl", "segoe boot")
FALLBACKS = ("Segoe UI", "Arial", "Helvetica", "DejaVu Sans", "Liberation Sans", "Noto Sans", "Inter")
REQUIRED = "0123456789:+."


def looks_like_symbol_font(family: str) -> bool:
    low = (family or "").lower()
    if any(h in low for h in SYMBOL_NAME_HINTS):
        return True
    try:
        systems = QFontDatabase.writingSystems(family)
    except Exception:
        return False
    return QFontDatabase.WritingSystem.Symbol in systems and QFontDatabase.WritingSystem.Latin not in systems


def _installed(family: str) -> bool:
    return family in set(QFontDatabase.families())


def has_digits(family: str) -> bool:
    fm = QFontMetricsF(QFont(family))
    return all(fm.inFontUcs4(ord(c)) for c in REQUIRED)


@lru_cache(maxsize=64)
def resolve_digit_family(family: str) -> tuple[str, str]:
    """Kembalikan (font_yang_dipakai, alasan). Alasan kosong bila font asli dipakai."""
    family = family or ""
    if family and _installed(family) and not looks_like_symbol_font(family) and has_digits(family):
        return family, ""
    if not family:
        reason = "Font belum dipilih"
    elif looks_like_symbol_font(family):
        reason = f"“{family}” adalah font simbol/ikon, bukan font angka"
    elif not _installed(family):
        reason = f"Font “{family}” tidak terpasang di komputer ini"
    else:
        reason = f"Font “{family}” tidak memiliki angka lengkap"
    for fb in FALLBACKS:
        if _installed(fb) and has_digits(fb) and not looks_like_symbol_font(fb):
            return fb, reason
    return QFont().defaultFamily(), reason


def digit_font_families() -> list[str]:
    """Daftar font untuk pilihan angka (tanpa font simbol & tanpa font berawalan '@')."""
    out = []
    for fam in QFontDatabase.families(QFontDatabase.WritingSystem.Latin):
        if fam.startswith("@") or looks_like_symbol_font(fam):
            continue
        out.append(fam)
    return sorted(set(out), key=str.lower)
