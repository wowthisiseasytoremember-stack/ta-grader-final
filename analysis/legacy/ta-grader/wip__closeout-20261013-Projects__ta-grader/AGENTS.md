# AGENTS.md — TA Grader

## What this is
Floating answer-key overlay for Windows. OCRs screen regions or clipboard text, sends to LLM, displays answer in a floating overlay. Hotkey-driven.

## Hotkeys
- `alt+space` — OCR region (run question)
- `alt+q` — Redefine OCR region (drag-select)
- `alt+c` — Send clipboard
- `alt+v` — Clear overlays
- `alt+x` — Re-show last answer

## Architecture
- `TA_Grader.py` — single-file app (Tk UI + LLM client + OCR)
- `config.json` — endpoints, hotkeys, UI settings
- `Run_TA_Grader.bat` — launcher with API keys (run as Admin)

## Endpoint chain (tried in order)
1. `omniroute-generalist` (`generalist` via `http://192.168.1.200:20128/v1/chat/completions`) — primary
2. `omniroute-auto-best-free` (`auto/best-free` via `http://192.168.1.200:20128/v1/chat/completions`) — rank 2
3. `omniroute-auto` (`auto/fast` via `http://192.168.1.200:20128/v1/chat/completions`) — rank 3
4. `mistral-small` (`mistral-small-latest`) — rank 4
5. `gemini-flash` (`gemini-3.5-flash-lite`) — rank 5
6. `yolo-auto` (`deepseek-flash-v4`) — rank 6 (free capacity)
7. `deepseek-direct` (`deepseek-chat`) — rank 7

## API keys
Stored in `keys.cmd` / `.env` / `Run_TA_Grader.bat` (inline for elevated Admin processes).
Source of truth: Doppler on ichabod (`doppler secrets get <KEY> -p ichabod`).

## Live Status (Audited 2026-09-04 02:24 UTC)
- OmniRoute: Active & Healthy (HTTP 200 via ichabod proxy)
- Mistral: Active (HTTP 200 / rotating backup)
- Gemini: Active & Healthy (HTTP 200)
- DeepSeek: Active & Healthy (HTTP 200)

## Dependencies
```
pip install keyboard requests pillow pytesseract
```
Tesseract OCR must be installed at `C:\Program Files\Tesseract-OCR\tesseract.exe`.
