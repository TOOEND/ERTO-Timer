# Perangkat lunak pihak ketiga / Third-party software

Kode ERTO Timer berlisensi MIT. File `ERTO Timer.exe` juga memuat komponen berikut, yang tetap memakai lisensinya masing-masing.

ERTO Timer's own code is under the MIT License. `ERTO Timer.exe` also contains the components below, each under its own license.

| Komponen / Component | Versi | Lisensi / License | Sumber / Source |
|---|---|---|---|
| Qt, PySide6 Essentials, Shiboken6 | 6.12.0 | LGPL-3.0 | https://code.qt.io/cgit/pyside/pyside-setup.git, https://code.qt.io/cgit/qt/ |
| Python | 3.13 | PSF License | https://www.python.org/ |
| PyInstaller (bootloader) | 6.22.3 | GPL-2.0-or-later, dengan pengecualian bootloader / with the bootloader exception | https://github.com/pyinstaller/pyinstaller |

Teks lisensi / License texts: [LGPL-3.0](licenses/LGPL-3.0.txt), [GPL-3.0](licenses/GPL-3.0.txt), [PSF License](https://docs.python.org/3/license.html).

## Mengganti Qt atau PySide6 / Replacing Qt or PySide6

Qt dan PySide6 dipakai tanpa perubahan. Anda bebas menggantinya dengan versi lain: ubah versinya di `requirements.txt`, lalu jalankan `build_windows.bat` untuk membuat EXE baru.

Qt and PySide6 are used unmodified. You may replace them with another version: change the version in `requirements.txt`, then run `build_windows.bat` to build a new EXE.
