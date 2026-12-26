"""Penyimpanan pengaturan & preset secara lokal (file JSON).

Lokasi file:
  * Windows : %APPDATA%\\ERTOTimer\\settings.json   (suara sendiri: ...\\ERTOTimer\\sounds\\)
    Pengaturan dari versi lama (%APPDATA%\\PresentationTimer) dipindahkan otomatis.
  * Mode portabel: jika ada file bernama "portable.txt" di samping .exe,
    pengaturan disimpan di folder yang sama dengan .exe.
  * Variabel lingkungan PRESENTATION_TIMER_HOME dapat menimpa lokasi (untuk uji).
"""
from __future__ import annotations

import copy
import json
import os
import sys
from pathlib import Path

from .config import APP_ID, DEFAULT_SETTINGS, LEGACY_APP_IDS


def _app_dir() -> Path:
    if getattr(sys, "frozen", False):
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent


def _user_base() -> Path:
    if sys.platform == "win32":
        return Path(os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming"))
    return Path(os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config"))


def settings_dir() -> Path:
    env = os.environ.get("ERTO_TIMER_HOME") or os.environ.get("PRESENTATION_TIMER_HOME")
    if env:
        return Path(env)
    if (_app_dir() / "portable.txt").exists():
        return _app_dir()
    return _user_base() / APP_ID


def legacy_settings_files() -> list[Path]:
    if os.environ.get("ERTO_TIMER_HOME") or os.environ.get("PRESENTATION_TIMER_HOME") \
            or (_app_dir() / "portable.txt").exists():
        return []
    return [_user_base() / old / "settings.json" for old in LEGACY_APP_IDS]


def sanitize_status_cfg(cfg) -> dict:
    """Gaya & teks status yang disimpan di preset (versi 1.2+)."""
    cfg = cfg if isinstance(cfg, dict) else {}
    style = cfg.get("style") if cfg.get("style") in ("classic", "banner", "full") else "classic"
    out = {"style": style}
    for k in ("paused_text", "finished_text"):
        v = cfg.get(k)
        out[k] = v[:120] if isinstance(v, str) else DEFAULT_SETTINGS["appearance"][k]
    return out


def _deep_merge(base: dict, override: dict) -> dict:
    """Gabungkan nilai tersimpan ke atas nilai bawaan (kunci baru tetap ada)."""
    out = copy.deepcopy(base)
    for k, v in (override or {}).items():
        if k in out and isinstance(out[k], dict) and isinstance(v, dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


class SettingsStore:
    def __init__(self, path: Path | None = None):
        self.path = Path(path) if path else settings_dir() / "settings.json"
        self.data: dict = copy.deepcopy(DEFAULT_SETTINGS)
        self.notices: list[str] = []      # pesan migrasi untuk ditampilkan
        if path is None and not self.path.exists():
            self._copy_legacy()
        self.load()

    def _copy_legacy(self) -> None:
        for old in legacy_settings_files():
            if old.exists():
                try:
                    self.path.parent.mkdir(parents=True, exist_ok=True)
                    import shutil
                    shutil.copy2(old, self.path)
                    self.notices.append(f"Pengaturan & preset dari versi lama dipindahkan dari {old.parent}.")
                except OSError:
                    pass
                return

    def load(self) -> None:
        try:
            with open(self.path, "r", encoding="utf-8") as f:
                saved = json.load(f)
            if isinstance(saved, dict):
                legacy_sound = saved.get("sound") if isinstance(saved.get("sound"), dict) else {}
                self.data = _deep_merge(DEFAULT_SETTINGS, saved)
                self._normalize(legacy_sound)
        except FileNotFoundError:
            pass
        except (OSError, ValueError):
            # File rusak: simpan cadangan, pakai bawaan
            try:
                self.path.replace(self.path.with_suffix(".rusak.json"))
            except OSError:
                pass
            self.data = copy.deepcopy(DEFAULT_SETTINGS)

    def _normalize(self, legacy_sound: dict) -> None:
        """Ubah format suara versi 1.0 (tick_sound/tick_custom/...) ke format baru
        dan rapikan konfigurasi suara di pengaturan & preset."""
        from .sounds import DEFAULT_BUILTIN, END_SOUNDS, TICK_SOUNDS, sanitize_slot_cfg, sanitize_sound_cfg
        snd = self.data.get("sound", {})
        if any(k in legacy_sound for k in ("tick_sound", "end_sound", "tick_volume", "end_volume")):
            new = {}
            for slot, catalog in (("tick", TICK_SOUNDS), ("end", END_SOUNDS)):
                key = legacy_sound.get(f"{slot}_sound", DEFAULT_BUILTIN[slot])
                cfg = {"source": "builtin", "builtin": key if key in catalog else DEFAULT_BUILTIN[slot],
                       "file": "", "original_name": "", "volume": legacy_sound.get(f"{slot}_volume", 80)}
                custom = legacy_sound.get(f"{slot}_custom") or ""
                if key == "custom" and custom:
                    try:
                        from .sound_library import import_sound
                        info = import_sound(custom, slot)
                        cfg.update(source="file", file=info["file"], original_name=info["original_name"])
                    except Exception as e:  # noqa: BLE001 - pesan untuk pengguna
                        self.notices.append(f"Suara lama untuk {slot} tidak bisa dipindahkan: {e}")
                new[slot] = sanitize_slot_cfg(slot, cfg)
            snd = new
        self.data["sound"] = sanitize_sound_cfg(snd)
        app = self.data.setdefault("app", {})
        if app.get("theme") not in ("light", "dark", "system"):
            app["theme"] = "system"
        if app.get("mode") not in ("countdown", "stopwatch"):
            app["mode"] = "countdown"
        ap = self.data["appearance"]
        if ap.get("status_style") not in ("classic", "banner", "full"):
            ap["status_style"] = "classic"
        for k in ("paused_text", "finished_text"):
            if not isinstance(ap.get(k), str):
                ap[k] = DEFAULT_SETTINGS["appearance"][k]
        presets = self.data.get("presets")
        if not isinstance(presets, list):
            presets = []
        clean = []
        for p in presets:
            if isinstance(p, dict) and isinstance(p.get("name"), str) and p["name"].strip():
                if "sound" in p:
                    p["sound"] = sanitize_sound_cfg(p["sound"])
                if "status" in p:
                    p["status"] = sanitize_status_cfg(p["status"])
                clean.append(p)
        self.data["presets"] = clean

    def save(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        tmp = self.path.with_suffix(".tmp")
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump(self.data, f, ensure_ascii=False, indent=2)
        os.replace(tmp, self.path)

    def reset_appearance(self) -> None:
        for key in ("appearance", "warning", "sound"):
            self.data[key] = copy.deepcopy(DEFAULT_SETTINGS[key])

    # Akses singkat
    def __getitem__(self, key):
        return self.data[key]
