"""
Konfigurasi bawaan ERTO Timer.

==> UBAH TAMPILAN BAWAAN DI SINI <==
Nilai di bawah dipakai saat aplikasi pertama kali dijalankan, atau ketika
Anda menekan "Kembalikan ke bawaan". Setelah itu, pengaturan yang Anda ubah
lewat aplikasi disimpan di settings.json (lihat storage.py) dan menimpa nilai
bawaan ini.

Warna ditulis dalam format hex "#RRGGBB".
"""

APP_NAME = "ERTO Timer"
APP_ID = "ERTOTimer"                  # nama folder data aplikasi (%APPDATA%\\ERTOTimer)
LEGACY_APP_IDS = ["PresentationTimer"]  # folder versi lama; pengaturannya dipindahkan otomatis
APP_VERSION = "1.2.0"
APP_COMPANY = "ERTO"
EXE_NAME = "ERTO Timer"               # nama file .exe (tanpa .exe)
PRESET_EXT = ".ertopreset"            # ekstensi file ekspor preset
ICON_FILE = "assets/ERTO-Timer-04.ico"  # ikon jendela, taskbar & EXE (file asli, tidak diubah)

# Langkah tombol tambah/kurang waktu (detik)
STEP_SMALL = 10
STEP_LARGE = 60

# Pilihan cepat "mulai peringatan" (detik terakhir)
WARNING_QUICK_CHOICES = [5, 10, 30, 60]

# Interval pembaruan layar (ms). Waktu tetap dihitung dari jam sistem
# (monotonic), jadi nilai ini hanya memengaruhi kehalusan tampilan.
REFRESH_MS = 40

DEFAULT_SETTINGS = {
    "duration": {"h": 0, "m": 10, "s": 0},

    "appearance": {
        "title": "Presentasi",
        "show_title": True,
        "title_color": "#C9D1D9",
        "title_scale": 9,              # tinggi judul, % dari tinggi layar
        "font_family": "Segoe UI",
        "font_bold": True,
        "digit_color": "#FFFFFF",
        "digit_scale": 90,             # ukuran angka, % dari ruang yang tersedia
        "background_color": "#0D1117",
        "show_progress": True,
        "progress_color": "#2EA043",
        # Saat peringatan (menjelang habis)
        "warning_digit_color": "#FFC107",
        "warning_background_color": "#2B2100",
        # Saat waktu habis
        "finished_digit_color": "#FF453A",
        "finished_background_color": "#3D0A0A",
        "finished_text": "WAKTU HABIS",
        "paused_text": "JEDA",
        # Gaya status JEDA / WAKTU HABIS: "classic" | "banner" | "full"
        "status_style": "classic",
    },

    "warning": {
        "start_seconds": 30,           # mulai peringatan pada N detik terakhir
        "tick_enabled": True,          # bunyi setiap detik
        "color_enabled": True,         # ubah warna angka & latar
        "blink_enabled": False,        # angka berkedip selama peringatan
        "end_sound_enabled": True,     # suara saat waktu habis
        "overtime": True,              # lanjut hitung kelebihan waktu (+00:12)
    },

    # Suara: source = "none" (tanpa suara) | "builtin" (suara bawaan) | "file" (file sendiri).
    # File sendiri disalin ke folder data aplikasi\sounds; "file" berisi nama salinannya.
    "sound": {
        "tick": {"source": "builtin", "builtin": "bip", "file": "", "original_name": "", "volume": 80},
        "end": {"source": "builtin", "builtin": "bel", "file": "", "original_name": "", "volume": 100},
    },

    # Panel operator: tema "light" | "dark" | "system"; mode "countdown" | "stopwatch"
    "app": {"theme": "system", "mode": "countdown"},

    "display": {
        "screen": "",                  # nama layar proyektor terakhir dipilih
        "hide_cursor": True,
    },

    "presets": [
        {"name": "Presentasi 10 menit", "h": 0, "m": 10, "s": 0,
         "title": "Presentasi", "warn": 60},
        {"name": "Sesi Tanya Jawab 5 menit", "h": 0, "m": 5, "s": 0,
         "title": "Sesi Tanya Jawab", "warn": 30},
        {"name": "Sambutan 3 menit", "h": 0, "m": 3, "s": 0,
         "title": "Sambutan", "warn": 10},
    ],
    "last_preset": "",
}


# Warna & gaya jendela kendali (tema Terang/Gelap) ada di timer_app/theme.py.
