@echo off
setlocal
title Build ERTO Timer
cd /d "%~dp0"
if not exist "hasil_uji" mkdir "hasil_uji"

echo === 1/5 Memeriksa Python ===
set "PY=python"
where py >nul 2>nul && set "PY=py -3"
%PY% --version
if errorlevel 1 (
  echo.
  echo Python belum terpasang. Pasang Python 3.11-3.14 dari https://www.python.org/downloads/
  echo dan centang "Add python.exe to PATH" saat instalasi, lalu jalankan file ini lagi.
  goto fail
)

echo === 2/5 Menyiapkan lingkungan (.venv) dan paket ===
if not exist ".venv\Scripts\python.exe" %PY% -m venv .venv || goto fail
set "VPY=.venv\Scripts\python.exe"
"%VPY%" -m pip install --upgrade pip >nul
"%VPY%" -m pip install -r requirements.txt || goto fail
"%VPY%" --version > "hasil_uji\lingkungan.txt" 2>&1
"%VPY%" -m pip freeze >> "hasil_uji\lingkungan.txt" 2>&1
ver >> "hasil_uji\lingkungan.txt"

echo === 3/5 Menjalankan semua uji otomatis (hasil: hasil_uji\tes_otomatis.txt) ===
set "QT_QPA_PLATFORM=offscreen"
set "QT_QPA_FONTDIR=%WINDIR%\Fonts"
"%VPY%" -m unittest discover -s tests -v > "hasil_uji\tes_otomatis.txt" 2>&1
set "RC=%errorlevel%"
set "QT_QPA_PLATFORM="
set "QT_QPA_FONTDIR="
powershell -NoProfile -Command "Get-Content 'hasil_uji\tes_otomatis.txt' -Tail 6"
if not "%RC%"=="0" goto fail

echo === 4/5 Membuat .exe dengan PyInstaller (log: hasil_uji\build.txt) ===
"%VPY%" -m PyInstaller --noconfirm --clean ERTOTimer.spec > "hasil_uji\build.txt" 2>&1
if errorlevel 1 (
  powershell -NoProfile -Command "Get-Content 'hasil_uji\build.txt' -Tail 25"
  goto fail
)

echo === 5/5 Uji EXE sungguhan: tombol, suara, tema, status, stopwatch, lap, layar penuh ===
echo     (jendela ERTO Timer akan muncul sekitar 15 detik - jangan disentuh)
set "ERTO_TIMER_HOME=%TEMP%\ERTOTimer_selftest"
if exist "%ERTO_TIMER_HOME%" rmdir /s /q "%ERTO_TIMER_HOME%"
if exist "hasil_uji\exe" rmdir /s /q "hasil_uji\exe"
start "" /wait "dist\ERTO Timer.exe" --selftest --out "%CD%\hasil_uji\exe"
set "RC=%errorlevel%"
type "hasil_uji\exe\laporan.txt"
if not "%RC%"=="0" goto fail

echo.
echo ==========================================================
echo  BERHASIL. File aplikasi:  %CD%\dist\ERTO Timer.exe
echo  Laporan uji dan tangkapan layar: %CD%\hasil_uji
echo ==========================================================
explorer "%CD%\dist"
pause
exit /b 0

:fail
echo.
echo *** BUILD / UJI GAGAL - lihat pesan di atas dan folder hasil_uji. ***
pause
exit /b 1
