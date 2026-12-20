# AGENTS.md — TA Grader

> Retired duplicate. Canonical source is `Projects/ta-grader-final` and GitHub `wowthisiseasytoremember-stack/ta-grader-final`; the active Desktop shortcut launches `C:\Users\wowth\Desktop\TA-Grader`. Do not implement new TA Grader work in this repository.

Context and conventions for AI coding agents working in this repo.

## Project Overview

**TA Grader** is a Windows desktop utility: a floating answer-key overlay that uses an LLM to
answer general-education multiple-choice questions captured via OCR or clipboard. It runs as a
single Python script with a persistent Tk GUI and background threads for LLM calls.

## Architecture

```
ta_grader.py (single file, ~1020 lines)
│
├── log()                  — timestamped file logger (%TEMP%/ta_grader.log)
├── enable_dpi_awareness() — Windows per-monitor DPI shim
├── load_config()          — reads/creates/migrates config.json; sets up Tesseract
├── doppler_get()          — Doppler secret fetch (optional)
├── get_api_key()          — Doppler → env var key resolution
├── endpoint_api_key()     — tries each key_env entry for one endpoint
├── verify_all_keys()      — fail-fast startup check; caches ep["_verified_key"]
├── extract_answer()       — streaming-safe JSON + regex answer extractor
├── ocr_region()           — Pillow + pytesseract screen capture (thread-safe)
│
├── LLMClient              — requests.Session + streaming OpenAI-compat client
│   ├── stream()           — iterates endpoints; returns (text, endpoint_name)
│   └── _stream_one()      — single endpoint: key rotation, DeepSeek params, SSE parsing
│
├── RegionSelector         — fullscreen Tk drag-select overlay (main thread only)
├── OverlayManager         — floating answer Toplevel panels (main thread API)
│   ├── show()             — create new overlay near anchor point
│   ├── update()           — in-place text update (no destroy/recreate)
│   ├── clear_all()        — dismiss everything
│   ├── record_last()      — thread-safe; stores (answer, x, y, endpoint)
│   └── reshow_last()      — re-display most recent answer
│
├── StatusWindow           — small always-on-top indicator + hotkey reference
│   └── set_dot()          — update connection color dot (main thread)
│
└── App                    — orchestrates startup, hotkeys, event pump, Tk mainloop
    ├── _warn_admin()      — shows warning if not running as Administrator
    ├── _install_hotkeys() — registers global keyboard hooks
    ├── _pump()            — 100 ms Tk.after loop; drains event queue
    ├── _do_ocr()          — handles OCR hotkey (main thread)
    ├── _do_clip()         — handles clipboard hotkey (main thread)
    └── _run_llm()         — shared background-thread LLM worker
```

## Threading Model

- **Main thread (Tk)**: all UI creation, updates, hotkey event dispatch
- **Background threads**: `ocr_region()`, `LLMClient.stream()`, everything in `App._run_llm()`
- Cross-thread communication: `queue.Queue` (hotkeys → pump) and `root.after(0, fn)` (worker → UI)
- Never call Tk methods from a background thread directly

## Config Schema (`config.json`)

```jsonc
{
  "system_prompt": "...",        // LLM persona
  "max_tokens": 300,
  "temperature": 0.2,
  "tesseract_path": "C:\\...",   // path to tesseract.exe
  "tesseract_psm": 6,            // Tesseract page segmentation mode
  "overlay_timeout_sec": 60,
  "overlay_font_size": 18,
  "max_overlay_width_px": 620,
  "max_overlay_height_px": 280,
  "hotkey_ocr": "ctrl+shift+z",
  "hotkey_clip": "win+shift+c",
  "hotkey_clear": "win+shift+v",
  "hotkey_reshow": "win+shift+x",
  "doppler_project": "ichabod",  // empty string disables Doppler
  "endpoints": [
    {
      "name": "gemini-flash-lite",
      "url": "https://...",
      "model": "gemini-2.5-flash-lite",
      "key_env": ["GEMINI_FLASH_KEY_2", "GEMINI_API_KEY"],  // tried in order
      "timeout_sec": 10,
      "max_retries": 1,
      "supports_response_format": true   // set false for endpoints that reject this field
    }
    // ... more endpoints tried in order as fallbacks
  ]
}
```

**Old format (`primary`/`fallback`)**: automatically migrated to `endpoints` list on first run.
**`ep["_verified_key"]`**: runtime-only; cached by `verify_all_keys()` at startup, not in JSON.

## Answer Extraction (`extract_answer`)

Three-tier, streaming-safe:
1. **Complete JSON** — `json.loads()` on the full response, finds `"answer"` key
2. **Streaming partial JSON** — char-by-char scan for `"answer":"...` value content before closing quote
3. **Regex fallback** — finds first `<letter>) <text>` MC pattern

Returns `None` (not `""`) when no answer found yet, so the regex fallback fires correctly on empty partials.

## Key Conventions for Agents

- **Single file**: keep everything in `ta_grader.py`. Do not split into modules without explicit approval.
- **UI thread safety**: any Tk call from a non-main thread must use `root.after(0, fn)`. Never access `tk` widgets directly from `App._run_llm()` or `LLMClient._stream_one()`.
- **Endpoint iteration**: `LLMClient.stream()` iterates `cfg["endpoints"]` in order. Do not add priority/weight logic without discussion.
- **Key resolution order**: Doppler → env var. This is intentional; do not invert.
- **`_verified_key`**: set at startup by `verify_all_keys()`. `_stream_one()` prefers it. Do not clear it at runtime.
- **`extract_answer()`**: must return `None` not `""` for "not found yet" — callers use truthiness check.
- **Config migration**: `load_config()` auto-migrates old `primary`/`fallback` → `endpoints`. Preserve this logic.
- **Logging**: use `log()` for all non-trivial events. Timestamps include date (`%Y-%m-%d %H:%M:%S`).
- **DeepSeek params**: `reasoning_effort` and `chat_template_kwargs` are only added for `api.deepseek.com` endpoints. OpenRouter and Gemini will reject them.

## Environment / Dependencies

```
Python 3.11+
keyboard         # global hotkeys (requires admin on Windows)
requests         # HTTP client
pillow           # screen capture (ImageGrab)
pytesseract      # OCR wrapper
tkinter          # GUI (stdlib)
```

Tesseract binary required for OCR mode. See README for install link.

## Testing

No automated test suite yet. Manual verification steps:
1. `python -c "import ast; ast.parse(open('ta_grader.py').read()); print('OK')"` — syntax check
2. Launch as Administrator on Windows
3. Trigger each hotkey and confirm overlay behavior

## Open Items / Known Limitations

- No automated tests — target: add unit tests for `extract_answer()` and `LLMClient._stream_one()`
- Config is shallow-merged; nested endpoint arrays in user config fully replace the default
- `keyboard` library requires Administrator on Windows for cross-app hotkey capture
- OCR accuracy depends on Tesseract and screen DPI; `tesseract_psm` is configurable
