# ERTO Timer

[English](README.en.md)

Timer hitung mundur dan stopwatch untuk presentasi, rapat, dan lomba. Angka besar tampil di proyektor, sedangkan kendalinya tetap di laptop. Berjalan di Windows tanpa internet dan tanpa akun.

![Panel kendali dengan hitung mundur lima menit](docs/gambar/panel-terang.png)

## Fitur

- **Dua layar.** Pilih proyektor sebagai layar tampilan, lalu kendalikan dari laptop.
- **Peringatan waktu.** Warna berubah menjelang habis, disertai bunyi tiap detik dan bunyi akhir. Bisa memakai file WAV sendiri.
- **Teks status.** Tampilkan teks sendiri saat jeda atau waktu habis, misalnya "ISTIRAHAT" atau "SESI SELESAI".
- **Stopwatch.** Catat lap, lalu salin atau ekspor ke CSV.
- **Preset.** Simpan pengaturan tiap acara dan pindahkan ke komputer lain lewat satu file.
- **Tampilan bebas diatur.** Huruf, ukuran, dan semua warna. Panel kendali punya tema terang dan gelap.

| Waktu habis di proyektor | Stopwatch |
|---|---|
| ![Angka 00:00 dengan pita bertuliskan Sesi Selesai](docs/gambar/waktu-habis.png) | ![Stopwatch dengan daftar lap](docs/gambar/stopwatch.png) |

## Pasang

1. Unduh file ZIP dari halaman [Releases](../../releases/latest), lalu ekstrak.
2. Klik dua kali `ERTO Timer.exe`. Tidak perlu instalasi.

EXE belum ditandatangani secara digital, jadi Windows SmartScreen bisa menampilkan peringatan. Pilih **Info selengkapnya**, lalu **Tetap jalankan**.

## Pintasan

| Tombol | Fungsi |
|---|---|
| Space | Mulai, jeda, lanjut |
| R | Reset |
| + / − | Tambah atau kurangi 1 menit |
| L | Catat lap di stopwatch |
| F11 / Esc | Masuk atau keluar layar penuh |
| Ctrl+1 / Ctrl+2 | Hitung mundur atau stopwatch |

Penjelasan semua fitur ada di [Panduan](docs/PANDUAN.md).

## Menjalankan dari kode

Butuh Windows dan Python 3.11 sampai 3.14.

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

Menjalankan tes:

```
python -m unittest discover -s tests -v
```

Untuk membuat EXE, jalankan `build_windows.bat`. Skrip itu menjalankan semua tes, membangun EXE, lalu menguji EXE tersebut.

## Ikut mengembangkan

Laporan bug dan usulan bisa dikirim lewat [Issues](../../issues). Untuk bug, sertakan versi Windows, jumlah layar, dan langkah untuk mengulanginya. Sebelum mengirim pull request, pastikan semua tes lolos.

## Lisensi

Kode ERTO Timer memakai [lisensi MIT](LICENSE). EXE-nya memuat Qt dan PySide6 yang berlisensi LGPL. Rinciannya ada di [PIHAK-KETIGA.md](PIHAK-KETIGA.md).
