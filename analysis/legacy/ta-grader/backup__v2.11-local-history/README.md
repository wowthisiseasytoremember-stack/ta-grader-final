# TA Grader

Floating answer-key overlay for batch-grading multiple-choice student work on Windows.

Drag a box over a question → big bold answer appears as a floating panel at the top-right of the box → click into your grading portal to record correct/incorrect → click away and the panel vanishes. Streaming, JSON-constrained, sub-second response. No context switching, no grade records (those go in the portal), no server to maintain.

---

## How it works

```
Hotkey → region select → Tesseract OCR → HTTPS to DeepSeek (streaming JSON)
       → JSON {"answer": "..."} parsed → big bold answer in a floating Toplevel
       → click away to dismiss
```

- **Hotkeys**: `Win+Shift+Z` (drag region), `Win+Shift+C` (clipboard), `Win+Shift+V` (clear all overlays), `Win+Shift+X` (re-show last answer)
- **Model**: direct DeepSeek (primary) → opencode-zen (fallback). Both run the same `deepseek-v4-flash` model.
- **Output**: the model is constrained to return `{"answer": "<letter>) <answer text>"}` via `response_format: {"type": "json_object"}`. The user sees only the `answer` value — no JSON wrapper, no thinking trace, no preamble.
- **Key delivery**: env vars (Doppler CLI is also tried first as an option). `Run_TA_Grader.bat` sets both keys inline before launching Python because elevated processes don't reliably inherit `HKCU\Environment`.
- **Persona**: configurable system prompt in `config.json`.

Sample outputs: `B) Treaty of Versailles` · `C) 30` · `B) 4`

---

## Install on surfacebook (Windows)

### 1. Python

Windows Python 3.10+ with these packages:

```powershell
pip install keyboard pytesseract pillow requests
```

Tkinter is bundled with the standard Python installer (make sure you tick "tcl/tk and IDLE" in the installer).

### 2. Tesseract OCR

Download and install from [UB Mannheim's build](https://github.com/UB-Mannheim/tesseract/wiki). Default path is `C:\Program Files\Tesseract-OCR\tesseract.exe` (already in `config.json`).

### 3. API keys

Two API keys are needed — one per endpoint. **The `Run_TA_Grader.bat` launcher already has them set inline**, so you don't need to configure anything for the live build.

If you want to set them yourself (Doppler or env var), see "Key delivery" in the architecture section.
```

**Env var route** (simpler, less centralized):

```powershell
[System.Environment]::SetEnvironmentVariable("DEEPSEEK_API_KEY", "sk-...", "User")
[System.Environment]::SetEnvironmentVariable("OPENCODE_ZEN_API_KEY", "sk-...", "User")
```

The tool tries Doppler first (per-endpoint), then falls back to the matching env var.

### 4. Copy the script

Copy `TA_Grader.py` to `C:\Users\wowth\Desktop\TA_Grader.py` (where the original lived). The tool auto-creates `config.json` next to itself on first run with the defaults from `config.example.json`.

### 5. Run

```powershell
# Right-click PowerShell → "Run as Administrator"
python C:\Users\wowth\Desktop\TA_Grader.py
```

Administrator is required for the `keyboard` library to register global hotkeys.

---

## Usage

1. Status window appears in the corner showing hotkey reminders and a connection dot (grey=idle, green=last call OK, red=last call failed).
2. Open your grading web portal. Make sure student answers are visible.
3. Press `Win+Shift+Z`. Drag a box over a question. A small dark panel appears at the cursor with "Thinking…", then the model's answer.
4. Read the answer. Click into the portal. Mark correct/incorrect. **The panel disappears the moment you click outside it.**
5. Next question. Repeat.

If you misclick or want to dismiss a panel without using the mouse, press `Win+Shift+V` to clear all open panels.
If you accidentally dismissed a panel and need it back, press `Win+Shift+X` to re-show the most recent answer.

---

## Configuration

All config is in `config.json` (auto-created next to the script on first run). See `config.example.json` in this repo for every field with comments.

**Two endpoints, tried in order. First success wins.**

| Slot | Provider | Model | URL | Key env var |
|---|---|---|---|---|
| `primary` | direct DeepSeek | `deepseek-v4-flash` | `https://api.deepseek.com/v1/chat/completions` | `DEEPSEEK_API_KEY` |
| `fallback` | opencode-zen `/go/` | `deepseek-v4-flash` | `https://opencode.ai/zen/go/v1/chat/completions` | `OPENCODE_ZEN_API_KEY` |

Each endpoint retries on connection errors and 5xx (not 4xx). If `primary` fails, `fallback` is tried. To disable the fallback, set its value to `null`.

Each endpoint's API key is looked up by name:
1. **Doppler** — `doppler secrets get --plain <KEY_ENV> -p <doppler_project>` (project name configurable)
2. **Env var fallback** — read the env var named in `key_env`

The key is held in memory only, never written to disk.

| Key | Default | What it does |
|---|---|---|
| `primary.*` | see above | Primary endpoint: URL, model, key env var, timeout, retries |
| `fallback.*` | see above | Fallback endpoint: same shape. Set to `null` to disable. |
| `system_prompt` | the GE MC persona | Override for course-specific grading |
| `doppler_project` | `ta-grader` | Doppler project to read the keys from |
| `tesseract_path` | `C:\Program Files\Tesseract-OCR\tesseract.exe` | Tesseract binary location |
| `tesseract_psm` | `6` | Tesseract page segmentation mode (6 = uniform block) |
| `hotkey_ocr` | `win+shift+z` | Global hotkey for region select |
| `hotkey_clip` | `win+shift+c` | Global hotkey for clipboard |
| `hotkey_clear` | `win+shift+v` | Global hotkey to clear all overlays |
| `hotkey_reshow` | `win+shift+x` | Global hotkey to re-show the most recent answer |
| `overlay_timeout_sec` | `60` | Hard timeout for the floating panel (safety net) |
| `max_overlay_width_px` | `620` | Max width of the floating panel (scrollable horizontally if needed) |
| `max_overlay_height_px` | `200` | Max height of the floating panel (scrollable vertically if needed) |
| `overlay_font_size` | `18` | Font size (Segoe UI bold) |
| `overlay_anchor` | `top-right` | Where to anchor the panel relative to the dragged box |
| `max_tokens` | `200` | Hard cap on model response length (faster, prevents runaway) |

---

## Troubleshooting

**Hotkeys don't register.** Run PowerShell as Administrator. The `keyboard` library needs elevated privileges for global hooks on Windows.

**Tesseract not found.** Check the path in `config.json`. Reinstall Tesseract if needed.

**Floating panel never appears.** Check the status window dot color. Red = API call failed; check `DEEPSEEK_API_KEY` and your internet connection. Grey = idle (the call hasn't started yet).

**Floating panel appears but never gets an answer.** Network issue or DeepSeek is down. The panel will show "Service unavailable — …" after the timeout.

**Panel doesn't dismiss on click-away.** Press `Win+Shift+V` to clear it manually. Each panel also has a hard timeout (`overlay_timeout_sec`).

**OCR returns garbage.** Try a larger region. Set `tesseract_psm` to `3` (fully automatic) or `4` (single column) in `config.json` if your question layouts vary.

**Log file.** `%TEMP%\ta_grader.log` on Windows. Add `-vv` to the env or check here for errors.

---

## Architecture (for the curious)

This is a thin client. All the work is in three layers:

1. **Capture (Windows, in this script)**: Tesseract OCR + Tk region select + global hotkeys. ~30 years of stable library patterns.
2. **Model (hosted, primary + fallback)**: streaming HTTPS POST to direct DeepSeek (primary) or opencode-zen (fallback). Persistent `requests.Session` for HTTP keep-alive. SSE streaming — first token in ~500ms, text appears as the model generates it.
3. **UI (Tk Toplevel)**: floating panel anchored at the **top-right of the dragged box**, auto-dismisses on `<FocusOut>`, hard timeout as backup. 13pt bold Segoe UI text on dark background. In-place text updates as the streamed model response arrives — no destroy/recreate, no flash.

No server to run, no API key on disk, no grade records, no project dir on the model side. The script is the whole product.

---

## Source of truth

`TA_Grader.py` lives in this repo (`~/Projects/ta-grader/`) on ichabod. The actual running copy is on surfacebook. To update:

1. Edit `TA_Grader.py` here.
2. Commit.
3. Copy to `C:\Users\wowth\Desktop\TA_Grader.py` on surfacebook (scp, or just paste).

---

## License

Internal tool. No license declared.
