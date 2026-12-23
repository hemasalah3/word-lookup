# Word Lookup

![Platform](https://img.shields.io/badge/platform-Windows-0078D6?logo=windows&logoColor=white)
![Python](https://img.shields.io/badge/python-3.10%2B-3776AB?logo=python&logoColor=white)
![PySide6](https://img.shields.io/badge/UI-PySide6%20(Qt)-41CD52?logo=qt&logoColor=white)
![License](https://img.shields.io/badge/license-MIT-yellow.svg)

A lightweight Windows desktop utility that freezes your screen with a global hotkey, detects English words via OCR, and displays an instant **contextual Arabic translation** alongside a matching **English dictionary definition** when you click any word — built to work seamlessly over apps, PDFs, browsers, and games.

---

## Features

- **Instant Screen Freeze Overlay** — Capture the current screen with a single global keyboard or mouse shortcut (`Alt+Q` by default), hover to highlight detected words, and press `Esc` to return focus straight back to your previous window or game.
- **Two-Pass OCR for Dark UIs & Games** — Combines a standard Tesseract OCR pass with a bright-text threshold mask so white subtitles and HUD text over textured scenes are detected accurately.
- **Contextual English → Arabic Translation** — Automatically extracts the surrounding sentence and highlights the exact clicked word inside the Arabic translation, powered by MyMemory with automatic fallback to Google Translate.
- **Smart Dictionary Lookup** — Runs definition and translation requests in parallel, uses a lightweight part-of-speech heuristic based on surrounding context, and queries Wiktionary with fallback to the Free Dictionary API.
- **In-Memory Caching & Keep-Alive Sessions** — Thread-local HTTP sessions and lookup caching make repeated queries near-instant.
- **Customizable Keyboard & Mouse Shortcuts** — Bind capture and close actions to keyboard combos (e.g., `Alt+Q`, `Ctrl+Shift+Space`) or extra mouse buttons (`MiddleClick`, `Mouse4`, `Mouse5`), with modifier combinations supported.
- **Lookup History Manager** — Saves looked-up words to an Excel-compatible UTF-8 (with BOM) `history.csv`, with a built-in dark History viewer and delete controls.
- **System Tray & Start with Windows** — Lives quietly in the tray, prevents duplicate instances via a lock file, and optionally registers an elevated Task Scheduler logon task to launch hidden on startup.

---

## How It Works

1. Press the **capture shortcut** (default: `Alt+Q`) from anywhere on Windows.
2. The screen freezes and two-pass **Tesseract OCR** detects English words and their bounding boxes.
3. Hover over any word to highlight it, then **left-click** to open the floating popup card.
4. Surrounding words are grouped into a context sentence and sent **in parallel** to the translator and dictionary APIs.
5. Results are displayed in a dark RTL-aware popup and automatically appended to `history.csv`.
6. Press the **close shortcut** (default: `Esc`) to dismiss the overlay and restore focus to the active window.

---

## Requirements

- **OS:** Windows 10 or Windows 11
- **Python:** 3.10+ (for running from source)
- **Tesseract OCR** (English language data `eng`):
  - Install with winget:
    ```powershell
    winget install UB-Mannheim.TesseractOCR
    ```
  - Or download the installer from [UB Mannheim Tesseract for Windows](https://github.com/UB-Mannheim/tesseract/wiki).
  - The app automatically checks `PATH` and standard install locations (`Program Files\Tesseract-OCR`, `Program Files (x86)\Tesseract-OCR`, and `%LOCALAPPDATA%\Programs\Tesseract-OCR`).

---

## Getting Started (From Source)

```powershell
# 1. Clone the repository
git clone https://github.com/hemasalah3/word-lookup.git
cd word-lookup

# 2. (Recommended) Create and activate a virtual environment
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# 3. Install dependencies
pip install -r requirements.txt

# 4. Run the app
python main.py
```

Pass `--hidden` to launch directly into the system tray without opening the main window:

```powershell
python main.py --hidden
```

---

## Shortcuts & Usage

| Action | Default | Notes |
| --- | --- | --- |
| Freeze screen & run OCR | `Alt+Q` | Supports keyboard combos or `MiddleClick`, `Mouse4`, `Mouse5` (with optional modifiers) |
| Look up a word | `Left Click` | Click any detected word on the frozen screen |
| Close overlay | `Esc` | Restores focus to the previous window/game |
| Open History / Settings | Tray icon click | Right-click the tray icon for **Open** and **Quit** |

All shortcuts can be changed in the **Settings** tab and saved to `settings.json`.

---

## Building the Standalone Executable

A PyInstaller spec file (`WordLookup.spec`) is included to package the app into a single GUI executable with the icon and elevated manifest enabled (allowing global hotkeys over administrator/fullscreen windows):

```powershell
pip install pyinstaller
pyinstaller --clean --noconfirm WordLookup.spec
```

The built executable will be written to `dist\WordLookup.exe`.

> **Note:** Prebuilt executables are attached to GitHub Releases rather than committed to the repository.

---

## Project Structure

```text
.
├── .github/
│   └── workflows/
│       └── build.yml      # Windows CI build & release automation
├── main.py                # Entry point, single-instance lock, global hotkey listeners
├── gui.py                 # Main window (History & Settings tabs), shortcut editor, tray icon
├── overlay.py             # Borderless screen-freeze overlay & focus restoration
├── popup.py               # Floating dark card for contextual translation & definition
├── ocr.py                 # Two-pass Tesseract OCR & sentence context extraction
├── lookup.py              # Parallel Wiktionary/Dictionary & MyMemory/Google translation client
├── settings.py            # JSON settings persistence, hotkey conversion, Task Scheduler setup
├── storage.py             # Thread-safe Excel-compatible CSV history storage
├── app.ico                # Application icon used in the packaged executable
├── requirements.txt       # Python dependencies
├── WordLookup.spec        # PyInstaller build specification
└── LICENSE                # MIT License
```

---

## Local Data & Privacy

- `settings.json` and `history.csv` are stored locally right next to `main.py` (or `WordLookup.exe`) and are excluded from Git via `.gitignore`.
- No accounts or API keys are required. Only the clicked word and its surrounding sentence are sent to the configured translation and dictionary services.

---

## Tech Stack & Credits

- **[PySide6](https://doc.qt.io/qtforpython-6/)** — Desktop UI, overlay, and system tray
- **[Tesseract OCR](https://github.com/tesseract-ocr/tesseract)** via **[pytesseract](https://github.com/madmaze/pytesseract)** & **[Pillow](https://python-pillow.org/)** — Screen text recognition
- **[pynput](https://github.com/moses-palmer/pynput)** — Global keyboard and mouse button listeners
- **[deep-translator](https://github.com/nidhaloff/deep-translator)** — MyMemory & Google Translate integration
- **[requests](https://requests.readthedocs.io/)** — Wiktionary REST API & [Free Dictionary API](https://dictionaryapi.dev/)
- **[PyInstaller](https://pyinstaller.org/)** — Single-file Windows packaging

---

## Troubleshooting

- **"Tesseract OCR not found"** — Install Tesseract for Windows with the English (`eng`) pack and restart the app.
- **"Could not enable Start with Windows (run as Administrator)"** — Creating an elevated logon task in Windows Task Scheduler requires running the app as Administrator once when toggling the setting.
- **Hotkeys don't fire inside a fullscreen/elevated game** — Use the packaged `WordLookup.exe` (which includes `uac_admin=True`) or run your terminal as Administrator.
- **`history.csv` fails to save** — Close `history.csv` if it is currently open in Excel or another editor that locks the file.

---

## License

This project is licensed under the [MIT License](LICENSE).
