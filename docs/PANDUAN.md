# ERTO Timer 1.2 (Windows, offline)

Timer hitung mundur dan stopwatch untuk presentasi dan proyektor, dibuat dengan Python + PySide6.
Semua fitur berjalan tanpa internet.

## Baru di 1.2

- **Tema panel operator:** Terang, Gelap, atau Ikuti Windows (tab *Aplikasi* atau menu *Tampilan*).
  Tema tidak mengubah warna timer di proyektor.
- **Suara lebih keras tanpa distorsi:** volume 100% = level maksimum (−0,5 dBFS) tanpa clipping;
  volume bunyi peringatan dan bunyi waktu habis terpisah; pesan jelas bila perangkat suara tidak ada.
- **Gaya status JEDA / WAKTU HABIS:** Klasik, Banner, atau Teks penuh (tab *Status*), dengan teks
  sendiri (mis. ISTIRAHAT, SESI SELESAI) dan tombol pratinjau Siap/Berjalan/Jeda/Waktu Habis.
- **Mode Stopwatch** dengan Lap (salin & ekspor CSV). Pilih mode di sidebar kiri atau Ctrl+1 / Ctrl+2.
- **Ikon ERTO-Timer-04** untuk jendela, taskbar, dan EXE.
- Font simbol (mis. Segoe MDL2 Assets) tidak lagi ditawarkan untuk angka.

## Menjalankan

- **Dari .exe:** klik dua kali `dist\ERTO Timer.exe`. Tidak perlu instalasi.
  (SmartScreen dapat memperingatkan karena .exe belum ditandatangani → *More info* → *Run anyway*.)
- **Dari kode sumber:** `pip install -r requirements.txt`, lalu `python main.py`.

## Membuat .exe

Klik dua kali **`build_windows.bat`**. Butuh Python 3.11–3.14, dan internet sekali saja untuk
mengunduh PySide6 & PyInstaller. Skrip ini:

1. menyiapkan `.venv` dan memasang paket,
2. menjalankan **semua** uji otomatis (berhenti bila ada yang gagal),
3. membangun `dist\ERTO Timer.exe`,
4. menjalankan **EXE sungguhan** (`--selftest`): Mulai/Jeda/Lanjut/Reset, ketepatan waktu saat
   diminimalkan, suara, tema, ketiga gaya status, stopwatch & lap, layar penuh (dan monitor kedua bila
   terpasang). Jendela ERTO Timer muncul ±15 detik — jangan disentuh.

Semua hasil tersimpan di folder **`hasil_uji\`**: `tes_otomatis.txt`, `build.txt`, `lingkungan.txt`,
dan `exe\laporan.txt` beserta tangkapan layar. Hasil akhir harus **BERHASIL** dan `HASIL: LULUS`.

## Kendali

| Tombol / pintasan | Fungsi |
|---|---|
| **Mulai** / Space | Mulai hitung mundur (hanya saat timer diam & durasi > 0) |
| **Jeda** ↔ **Lanjut** / Space | Jeda saat berjalan, Lanjut saat dijeda |
| **Reset** / R | Kembali ke durasi awal, menghentikan bunyi yang masih berjalan |
| F11 / Esc | Layar penuh / keluar |
| + / − | Tambah / kurangi 1 menit (tombol ±10 detik juga tersedia) |

Status tombol selalu mengikuti keadaan timer:

| Keadaan | Mulai | Jeda/Lanjut | Reset |
|---|---|---|---|
| Diam | aktif | Jeda (nonaktif) | nonaktif |
| Berjalan (termasuk hitung kelebihan waktu) | nonaktif | **Jeda** | aktif |
| Dijeda | nonaktif | **Lanjut** (hijau) | aktif |
| Habis tanpa hitung kelebihan waktu | nonaktif | Jeda (nonaktif) | aktif |

Dua layar: pilih proyektor di *Layar tampilan* → **Layar Penuh**; kendali tetap di laptop.
Satu layar: F11, lalu kendalikan dengan Space, R, +/−, dan Esc.

## Stopwatch

Klik **Stopwatch** di sidebar kiri (atau Ctrl+2). Mulai dari 00:00 dan menghitung naik.
Tombol: **Mulai**, **Jeda/Lanjut**, **Lap** (atau tombol L), **Reset**. Daftar lap (terbaru di atas)
bisa **Disalin** (tempel ke Excel/Word) atau **Diekspor ke CSV**. Proyektor hanya menampilkan angka
besar (menit:detik dengan persepuluh detik kecil). Jika hitung mundur/stopwatch sedang dipakai,
mengganti mode akan meminta konfirmasi lalu mereset mode sebelumnya.

## Gaya status (tab Status)

| Gaya | Tampilan saat JEDA / WAKTU HABIS |
|---|---|
| Klasik | angka besar, teks status kecil di bawah (seperti versi sebelumnya) |
| Banner | angka tetap terbaca, teks status besar dalam pita |
| Teks penuh | teks status menjadi fokus, sisa waktu lebih kecil di bawahnya |

Teks status bisa diganti (kosong = teks bawaan). Teks panjang otomatis dikecilkan dan boleh dua baris,
tidak pernah terpotong. Tombol **Pratinjau** (Siap, Berjalan, Jeda, Waktu Habis) di atas pratinjau
hanya menyimulasikan tampilan; timer dan proyektor tidak berubah. Gaya dan teks ikut tersimpan di
preset; preset lama tanpa data ini dimuat dengan gaya **Klasik**.

## Tema (tab Aplikasi)

Terang, Gelap, atau Ikuti Windows (ikut berubah saat tema Windows diganti). Berlaku untuk sidebar,
tab, input, tombol, menu, dialog, dan daftar lap. Warna & nuansa tema: `timer_app/theme.py`
(`LIGHT`, `DARK`). Dialog berkas memakai dialog Qt agar ikut tema.

## Suara

Tab **Suara** punya dua bagian terpisah: **Bunyi peringatan tiap detik** dan **Bunyi saat waktu habis**.
Masing-masing bisa diatur sendiri:

- **Sumber:** *Tanpa suara*, salah satu suara bawaan, atau *File sendiri*.
- **📂 Pilih File…:** pilih file **WAV** dari komputer (mis. dari Downloads).
- **▶ Dengarkan / ■ Hentikan:** mencoba atau menghentikan suara.
- **Volume:** 0–100%, terpisah untuk masing-masing bunyi. 100% = level maksimum yang tersedia di
  aplikasi (puncak −0,5 dBFS, tanpa clipping), berlaku juga untuk file sendiri yang aslinya pelan.
  Kurva: 80% ≈ −3 dB, 50% ≈ −9 dB. Volume Windows tidak pernah diubah oleh aplikasi.

File yang dipilih **disalin** ke folder data aplikasi (`...\ERTOTimer\sounds\`), setelah diperiksa
dan diubah ke WAV 16-bit mono. Jadi suara tetap berbunyi walau file asal dipindah atau dihapus.
Bunyi tiap detik maksimal 1 detik dan bunyi waktu habis maksimal 60 detik; yang lebih panjang dipotong.

Format yang diterima: WAV PCM 8/16/24/32-bit atau float 32-bit, mono/stereo. File yang tidak bisa
dipakai (MP3/M4A/OGG/FLAC, WAV terkompresi, file kosong/rusak, file tidak ditemukan, akses ditolak)
ditolak dengan pesan yang menjelaskan sebabnya. Ubah MP3 ke WAV secara offline, misalnya dengan
Audacity (*File > Export Audio > WAV*).

Jika salinan suara kemudian hilang atau rusak, tab berubah menjadi **Suara ⚠**, muncul pesan merah,
dan aplikasi memakai suara bawaan sebagai cadangan agar presentasi tidak senyap. Bila tidak ada
perangkat output suara atau suara gagal diputar, pesan tampil di tab Suara dan bilah status —
timer tetap berjalan.

## Preset

Preset menyimpan durasi, judul, detik mulai peringatan, **dan pilihan suara (termasuk file sendiri)**.

- **Simpan baru… / Perbarui / Hapus / Muat:** seperti biasa.
- **Ekspor semua…:** menyimpan semua preset beserta file suaranya ke satu file `.ertopreset`.
- **Impor…:** di PC lain, pilih file `.ertopreset`. Suara disalin ke data aplikasi PC tersebut.
  Nama yang sudah ada diganti otomatis (mis. “Presentasi 10 menit (impor)”).
  File yang rusak atau bukan preset ditolak dengan pesan yang jelas.

Preset lama (dari versi 1.0) tidak punya data suara. Saat dimuat, suara yang sedang dipakai tidak diubah.

## Lokasi data

`%APPDATA%\ERTOTimer\settings.json` dan `%APPDATA%\ERTOTimer\sounds\`.
Pengaturan dari versi lama (`%APPDATA%\PresentationTimer`) dipindahkan otomatis saat pertama dijalankan.
**Mode portabel:** taruh file kosong `portable.txt` di samping `ERTO Timer.exe`; data disimpan di folder itu.

## Mengubah tampilan

- Lewat aplikasi, tab **Tampilan**: judul, huruf, ukuran, semua warna, bilah progres.
  Daftar huruf hanya berisi font yang punya angka biasa. Jika pengaturan/preset lama memakai font
  simbol (mis. Segoe MDL2 Assets), pengaturan tidak diubah tetapi angka memakai font pengganti dan
  muncul catatan di tab Tampilan.
- Nilai bawaan: `timer_app/config.py` → `DEFAULT_SETTINGS`.
- Gaya jendela kendali (warna tombol, sudut, huruf): `timer_app/config.py` → `CONTROL_QSS`.
- Tata letak angka di proyektor: `timer_app/display.py` → `TimerDisplay.paintEvent`.
- Nama aplikasi, versi, nama .exe: `timer_app/config.py` (`APP_NAME`, `APP_VERSION`, `EXE_NAME`),
  `ERTOTimer.spec` (`name=`), dan `version_info.txt` (metadata file .exe).
- Ikon: `assets/ERTO-Timer-04.ico` (file asli, tidak diubah; salinan cadangan
  `assets/ERTO-Timer-04.original.ico`). Usulan versi kecil yang disederhanakan ada di
  `assets/usulan/` dan **tidak dipakai** kecuali Anda menggantinya sendiri.

## Mengubah suara bawaan

Di `timer_app/sounds.py`, buat fungsi yang menghasilkan sampel lalu daftarkan di `TICK_SOUNDS` /
`END_SOUNDS`. Batas durasi file sendiri: `MAX_SECONDS` di `timer_app/sound_library.py`.

## Struktur kode

```
main.py                    titik masuk (+ --selftest)
timer_app/config.py        nama, versi, nilai bawaan, gaya      <- paling sering diubah
timer_app/engine.py        mesin hitung mundur berbasis jam nyata (tidak diubah sejak 1.0)
timer_app/stopwatch.py     stopwatch & lap berbasis jam nyata
timer_app/theme.py         tema panel operator (Terang/Gelap/Ikuti Windows)
timer_app/fonts.py         penyaringan font simbol & font pengganti
timer_app/selftest.py      uji otomatis untuk EXE jadi (--selftest)
timer_app/display.py       angka besar & jendela proyektor
timer_app/control.py       jendela kendali, tombol, tab, preset
timer_app/sounds.py        suara bawaan & pemutar (winsound)
timer_app/sound_library.py validasi, konversi, & salinan file suara
timer_app/presets_io.py    ekspor/impor .ertopreset
timer_app/storage.py       settings.json + migrasi versi lama
tests/test_app.py          uji inti (timer, pintasan, tampilan)
tests/test_features.py     uji fitur 1.1 (tombol, suara, preset, migrasi, merek)
tests/test_v12.py          uji fitur 1.2 (tema, suara, status, stopwatch, mode, font, ikon, 2 monitor)
tests/multiscreen_check.py skenario dua monitor virtual (dipanggil test_v12)
assets/                    ikon aplikasi
ERTOTimer.spec             konfigurasi PyInstaller
version_info.txt           metadata .exe
build_windows.bat          build + uji sekali klik
```
