# ERTO Timer

[Bahasa Indonesia](README.md)

A countdown timer and stopwatch for talks, meetings, and contests. Large digits go on the projector while the controls stay on your laptop. Runs on Windows with no internet connection and no account.

The app's interface is currently in Indonesian only.

![Control panel showing a five-minute countdown](docs/gambar/panel-terang.png)

## Features

- **Two screens.** Pick the projector as the display and control it from the laptop.
- **Time warnings.** Colours change near the end, with a tick every second and an end sound. You can use your own WAV files.
- **Status text.** Show your own text when paused or when time is up.
- **Stopwatch.** Record laps, then copy them or export to CSV.
- **Presets.** Save settings per event and move them to another computer in a single file.
- **Adjustable display.** Font, sizes, and every colour. The control panel has light and dark themes.

| Time is up, on the projector | Stopwatch |
|---|---|
| ![00:00 with a banner reading Sesi Selesai, session over](docs/gambar/waktu-habis.png) | ![Stopwatch with a list of laps](docs/gambar/stopwatch.png) |

## Install

1. Download the ZIP from [Releases](../../releases/latest) and extract it.
2. Double-click `ERTO Timer.exe`. There is nothing to install.

The EXE is not code-signed, so Windows SmartScreen may show a warning. Choose **More info**, then **Run anyway**.

## Shortcuts

| Key | Action |
|---|---|
| Space | Start, pause, resume |
| R | Reset |
| + / − | Add or remove 1 minute |
| L | Record a lap in stopwatch mode |
| F11 / Esc | Enter or leave full screen |
| Ctrl+1 / Ctrl+2 | Countdown or stopwatch |

The [full guide](docs/PANDUAN.md) is in Indonesian.

## Run from source

Requires Windows and Python 3.11 to 3.14.

```
python -m venv .venv
.venv\Scripts\activate
pip install -r requirements.txt
python main.py
```

Run the tests:

```
python -m unittest discover -s tests -v
```

To build the EXE, run `build_windows.bat`. It runs all tests, builds the EXE, and then tests that EXE.

## Contributing

Report bugs and suggest features in [Issues](../../issues). For bugs, include your Windows version, the number of screens, and the steps to reproduce. Please make sure all tests pass before opening a pull request.

## License

ERTO Timer's own code is under the [MIT License](LICENSE). The EXE includes Qt and PySide6, which are licensed under the LGPL. See [PIHAK-KETIGA.md](PIHAK-KETIGA.md) for details.
