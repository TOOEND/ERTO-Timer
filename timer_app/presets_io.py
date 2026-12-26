"""Ekspor / impor preset beserta file suaranya (file .ertopreset).

File .ertopreset adalah arsip ZIP berisi:
    manifest.json          daftar preset
    sounds/snd_<hash>.wav  salinan suara yang dipakai preset
Saat diimpor di PC lain, setiap suara diperiksa ulang dan disalin ke folder
data aplikasi PC tersebut, jadi preset langsung berbunyi sama persis.
"""
from __future__ import annotations

import copy
import json
import zipfile
from pathlib import Path

from .config import APP_NAME, APP_VERSION
from .sound_library import (NAME_RE, SoundFileError, check_stored, decode_wav_bytes,
                            store_wav_bytes)
from .sounds import SLOTS, sanitize_sound_cfg
from .storage import sanitize_status_cfg

FORMAT = "erto-timer-presets"
FORMAT_VERSION = 1
MAX_MANIFEST = 2 * 1024 * 1024
MAX_SOUND = 20 * 1024 * 1024
MAX_PRESETS = 500


class PresetFileError(Exception):
    """Kesalahan yang pesannya siap ditampilkan ke pengguna."""


def _sound_files(preset: dict) -> list[tuple[str, str]]:
    out = []
    snd = preset.get("sound") or {}
    for slot in SLOTS:
        c = snd.get(slot) or {}
        if c.get("source") == "file" and c.get("file"):
            out.append((c["file"], c.get("original_name", "")))
    return out


def export_presets(presets: list[dict], dest: str | Path) -> dict:
    """Tulis preset + suaranya ke file. Kembalikan ringkasan {presets, sounds, missing}."""
    dest = Path(dest)
    missing, files = [], {}
    for p in presets:
        for name, orig in _sound_files(p):
            path, err = check_stored(name, orig)
            if path is None:
                missing.append(f"{p['name']}: {orig or name}")
            else:
                files[name] = path
    manifest = {"format": FORMAT, "version": FORMAT_VERSION,
                "app": f"{APP_NAME} {APP_VERSION}", "presets": copy.deepcopy(presets)}
    tmp = dest.with_name(dest.name + ".tmp")
    try:
        with zipfile.ZipFile(tmp, "w", zipfile.ZIP_DEFLATED) as z:
            z.writestr("manifest.json", json.dumps(manifest, ensure_ascii=False, indent=2))
            for name, path in files.items():
                z.write(path, f"sounds/{name}")
        tmp.replace(dest)
    except OSError as e:
        try:
            tmp.unlink()
        except OSError:
            pass
        raise PresetFileError(f"Gagal menyimpan file preset:\n{dest}\n{e.strerror or e}") from None
    return {"presets": len(presets), "sounds": len(files), "missing": missing}


def _clean_preset(p) -> dict | None:
    if not isinstance(p, dict) or not isinstance(p.get("name"), str) or not p["name"].strip():
        return None
    try:
        h, m, s = int(p.get("h", 0)), int(p.get("m", 0)), int(p.get("s", 0))
    except (TypeError, ValueError):
        return None
    out = {"name": p["name"].strip()[:100], "h": max(0, min(23, h)),
           "m": max(0, min(59, m)), "s": max(0, min(59, s))}
    if isinstance(p.get("title"), str):
        out["title"] = p["title"][:200]
    try:
        if "warn" in p:
            out["warn"] = max(1, min(3600, int(p["warn"])))
    except (TypeError, ValueError):
        pass
    if isinstance(p.get("sound"), dict):
        out["sound"] = sanitize_sound_cfg(p["sound"])
    if isinstance(p.get("status"), dict):
        out["status"] = sanitize_status_cfg(p["status"])
    return out


def _unique_name(name: str, taken: set[str]) -> str:
    if name not in taken:
        return name
    i = 1
    while True:
        cand = f"{name} (impor{'' if i == 1 else ' ' + str(i)})"
        if cand not in taken:
            return cand
        i += 1


def import_presets(src: str | Path, existing_names: set[str]) -> dict:
    """Baca file preset. Suara disalin ke data aplikasi.
    Kembalikan {presets: [...], renamed: [(lama, baru)], warnings: [...]}."""
    src = Path(src)
    if not src.exists():
        raise PresetFileError(f"File preset tidak ditemukan:\n{src}")
    if not zipfile.is_zipfile(src):
        raise PresetFileError(f"“{src.name}” bukan file preset {APP_NAME} (.ertopreset) yang valid.")
    warnings, renamed = [], []
    try:
        with zipfile.ZipFile(src) as z:
            try:
                info = z.getinfo("manifest.json")
            except KeyError:
                raise PresetFileError(f"“{src.name}” tidak berisi daftar preset (manifest.json).") from None
            if info.file_size > MAX_MANIFEST:
                raise PresetFileError("Daftar preset di dalam file terlalu besar.")
            try:
                manifest = json.loads(z.read(info).decode("utf-8"))
            except (UnicodeDecodeError, ValueError):
                raise PresetFileError(f"Daftar preset di “{src.name}” rusak.") from None
            if not isinstance(manifest, dict) or manifest.get("format") != FORMAT:
                raise PresetFileError(f"“{src.name}” bukan file preset {APP_NAME}.")
            if int(manifest.get("version", 0)) > FORMAT_VERSION:
                raise PresetFileError("File preset dibuat oleh versi aplikasi yang lebih baru. "
                                      "Perbarui aplikasi untuk mengimpornya.")

            # Salin suara: periksa nama, ukuran, dan isi; nama baru = hash isi.
            name_map = {}
            for zi in z.infolist():
                if not zi.filename.startswith("sounds/") or zi.is_dir():
                    continue
                base = zi.filename[len("sounds/"):]
                if not NAME_RE.match(base):
                    warnings.append(f"Berkas tidak dikenal diabaikan: {zi.filename}")
                    continue
                if zi.file_size > MAX_SOUND:
                    warnings.append(f"Suara {base} terlalu besar dan diabaikan.")
                    continue
                data = z.read(zi)
                try:
                    decode_wav_bytes(data, f"Suara {base}")
                except SoundFileError as e:
                    warnings.append(str(e).split("\n")[0])
                    continue
                name_map[base] = store_wav_bytes(data)
    except zipfile.BadZipFile:
        raise PresetFileError(f"“{src.name}” rusak dan tidak bisa dibuka.") from None
    except OSError as e:
        raise PresetFileError(f"“{src.name}” tidak bisa dibaca: {e.strerror or e}") from None

    raw = manifest.get("presets")
    if not isinstance(raw, list) or not raw:
        raise PresetFileError(f"“{src.name}” tidak berisi preset.")
    taken = set(existing_names)
    result = []
    for p in raw[:MAX_PRESETS]:
        clean = _clean_preset(p)
        if clean is None:
            warnings.append("Satu preset tidak valid dan dilewati.")
            continue
        for slot in SLOTS:
            c = (clean.get("sound") or {}).get(slot)
            if c and c["source"] == "file":
                if c["file"] in name_map:
                    c["file"] = name_map[c["file"]]
                else:
                    warnings.append(f"Preset “{clean['name']}”: suara “{c['original_name'] or c['file']}” "
                                    "tidak ada di file, diganti suara bawaan.")
                    c.update(source="builtin", file="", original_name="")
        new = _unique_name(clean["name"], taken)
        if new != clean["name"]:
            renamed.append((clean["name"], new))
            clean["name"] = new
        taken.add(new)
        result.append(clean)
    if not result:
        raise PresetFileError(f"Tidak ada preset valid di “{src.name}”.")
    return {"presets": result, "renamed": renamed, "warnings": warnings}
