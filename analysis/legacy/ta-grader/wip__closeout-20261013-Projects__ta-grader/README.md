# TA Grader

A floating answer-key overlay for Windows that reads questions via OCR or clipboard and returns the correct multiple-choice answer using an LLM — displayed as a small, dismissible overlay near your cursor.

## Features

- **OCR mode** — drag-select any region of your screen to extract the question text
- **Clipboard mode** — send whatever is in your clipboard directly to the model
- **Streaming answers** — answer appears and updates as the model responds (~500 ms TTFT)
- **Multi-endpoint fallback** — Gemini Flash Lite → Gemini Flash → Mistral → Yolo (qwen3.8-27b)
- **Key rotation** — automatically rotates API keys on 429 / auth errors
- **Floating overlay** — dismisses on focus-out or after configurable timeout
- **Re-show** — bring back the last answer if you dismissed it too fast
- **Dark status window** — always-on-top, shows hotkeys + connection status dot

## Requirements

- Windows 10/11
- Python 3.11+
- [Tesseract OCR](https://github.com/UB-Mannheim/tesseract/wiki) (for OCR mode)
- Run as Administrator (required for global hotkeys across all apps)

## Install

```bash
pip install keyboard requests pillow pytesseract
```

## Setup

1. Set at least one API key as an environment variable:
   - `NVIDIA_API_KEY` — [Nvidia NIM](https://build.nvidia.com/)
   - `OPENROUTER_API_KEY` — [OpenRouter](https://openrouter.ai/)
   - `GEMINI_FLASH_KEY_2` or `GEMINI_API_KEY` — [Google AI Studio](https://aistudio.google.com/app/apikey)
   - `OPENCODE_ZEN_API_KEY` — Zen Opencode

   **Recommended on Windows:** put your keys in `keys.cmd` next to `ta_grader.py` (gitignored) and launch via `run_ta_grader.bat`, which `call`s it for you. This keeps secrets out of tracked files and out of the shell history.

2. Optionally configure [Doppler](https://doppler.com/) project `[workstation]` with those secrets for automatic key injection.

3. Run the script (first run creates `config.json`):
   ```bash
   python ta_grader.py
   ```

## Secrets

`keys.cmd` (next to the script, on Windows) holds the API keys used by `run_ta_grader.bat`. It's gitignored. Format:

```cmd
@echo off
set YOLO_AUTO_API_KEY=...
set GEMINI_FLASH_KEY_2=...
set GEMINI_API_KEY=...
set DEEPSEEK_API_KEY=...
set OPENROUTER_API_KEY=...
set MISTRAL_API_KEY=...
set NVIDIA_API_KEY=...
```

Regenerate after rotating any key in Doppler:
```cmd
doppler secrets download --project [workstation] --config prd --no-file --format=env | more +2 > keys.cmd
REM then edit to convert KEY=VALUE lines into `set KEY=VALUE`
```

If `keys.cmd` is missing, `run_ta_grader.bat` prints an error and pauses — the script will not launch.

## Default Hotkeys

| Hotkey | Action |
|--------|--------|
| `Ctrl+Shift+Z` | OCR — drag-select a screen region |
| `Win+Shift+C` | Send clipboard content |
| `Win+Shift+V` | Clear all overlays |
| `Win+Shift+X` | Re-show last answer |
| `Escape` (status window) | Exit |

All hotkeys are configurable in `config.json`.

## Config

`config.json` is created on first run next to the script. Key fields:

```json
{
  "endpoints": [...],         // ordered list of LLM endpoints to try
  "hotkey_ocr": "ctrl+shift+z",
  "overlay_timeout_sec": 60,
  "overlay_font_size": 18,
  "tesseract_path": "C:\\Program Files\\Tesseract-OCR\\tesseract.exe",
  "doppler_project": "[workstation]"
}
```

Endpoints are tried in order; the first one with a working key is used. Add `"supports_response_format": false` for endpoints that reject the OpenAI `response_format` field.

## Architecture

```
App
├── RegionSelector     — fullscreen drag-to-select overlay (main thread)
├── OverlayManager     — floating answer panels (main thread)
├── StatusWindow       — always-on-top status indicator (main thread)
└── LLMClient          — streaming chat completions, key rotation (background threads)
```

All UI runs on the Tk main thread. LLM calls and OCR run on background threads and communicate back via `root.after()`.

## Log

Log file: `%TEMP%\ta_grader.log`

## License

MIT

## Shippability Audit — 2026-08-27

### Verdict: 🟡 Works on Windows, blocked on Linux by `keyboard` and `tkinter`

**Root cause:** `ta_grader.py` imports `keyboard` (Windows global hotkeys) and `tkinter` (GUI overlay). Neither works headlessly on [workstation] Linux server — this is **by design**: it's a Windows desktop app.

**Current state on Windows:** Fully functional as designed (Hotkeys, OCR, LLM answer, floating Tk overlay).

**To make shippable (Windows-first):**
- [x] OCR via pytesseract + PIL
- [x] LLM endpoint-agnostic (OpenAI-compatible, configured via `.env`)
- [x] Config auto-migration for legacy format
- [ ] **Package as single `.exe` with `pyinstaller --onefile ta_grader.py`** — zero Python install for end user
- [ ] Write `config.json.example` with DeepSeek/OpenRouter endpoint defaults
- [ ] Add `run.bat` launcher for non-technical users

**Note:** Keep as Windows-only. Do not port to web/Linux — hotkey hooks require admin on Linux.
