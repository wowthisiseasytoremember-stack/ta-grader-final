---
id: PLAN
type: plan
status: active
owner: [workstation]
created: 2026-07-07
last_updated: 2026-07-07
project: ta-grader
supersedes: []
superseded_by: null
next_action: "See plan body"
risk_level: medium
---

# TA Grader — Floating Answer-Key Overlay

**Date:** 2026-07-07
**Status:** Plan locked, MMR reviewed, building

---

## Goal

Windows tool for batch-grading multiple-choice student work. Hotkey → drag a box over a question → floating overlay at the cursor shows the model-generated answer → click into a separate web grading portal to record correct/incorrect (the tool does not record grades itself) → click away and the overlay disappears.

Subjects vary (US/world history, English literature, basic math, general science, intro social science). Stateless per call. No server to maintain.

---

## Architecture (locked)

One Windows Python script. Direct HTTPS call to DeepSeek. Key from Doppler or env var. No server, no fallback chain, no opencode.

```
[laptop] (Windows)                              [workstation] (Tailscale)
┌────────────────────────────┐
│ TA_Grader.py               │
│  • Tesseract OCR (psm 6)   │
│  • tkinter region select   │
│  • keyboard global hotkeys │
│  • floating Toplevel UI    │──── POST https://api.deepseek.com/v1/chat/completions
│  • requests.post(...)      │     (Bearer <key>)
│  • Doppler / env var key   │
└────────────────────────────┘
```

---

## Behavior

**Hotkeys**
- `Win+Shift+X` — drag-select screen region, OCR, send to model, show floating overlay at cursor
- `Win+Shift+C` — use clipboard text as input, same flow
- `Win+Shift+V` — clear all open overlays (safety)

**Floating overlay**
- `tk.Toplevel`, no border, always-on-top, dark theme
- Anchored at cursor position captured at drag-release (so it doesn't jump when the mouse moves to the web portal)
- Shows a "Thinking…" placeholder while the model call is in progress, then replaces with the structured answer
- Auto-dismisses on `<FocusOut>` (click anywhere outside → it disappears)
- Configurable hard timeout (default 60s) as safety net
- Multiple overlays can coexist; each dismisses independently
- DPI-aware (per-monitor DPI awareness on Windows)
- Auto-sized to text content, max 480px wide

**Key delivery**
- Primary: `doppler secrets get --plain <secret> -p <project>` at startup (in-memory only)
- Fallback: env var with the same name (e.g., `DEEPSEEK_API_KEY`)
- If neither: status window shows red dot, overlay says "API key not configured" on first call

**Persona (system prompt)**
"You are an answer-key assistant for general-education multiple-choice questions: US/world history, English literature, basic math, general science, intro social science.

When given a question (text may be noisy OCR — interpret charitably):
1. Identify the subject area.
2. Give the single best answer choice.
3. Justify in 1-2 sentences.
4. If another option is a plausible distractor, name it and explain why it's wrong. Skip if unambiguous.

Output format (strict):
  Subject: <area>
  Best: <letter>) <answer text>
  Why: <1-2 sentences>
  Runner-up: <letter>) <answer text> — <why it's wrong>  [only if close]

Terse — rendered in a small on-screen overlay. No 'I', no hedging, no restating the question."

**Config (config.json, auto-created on first run, then edited by the user)**
```json
{
  "api_url": "https://api.deepseek.com/v1/chat/completions",
  "model": "deepseek-chat",
  "system_prompt": "<the persona above>",
  "doppler_project": "ta-grader",
  "doppler_secret": "DEEPSEEK_API_KEY",
  "tesseract_path": "C:\\Program Files\\Tesseract-OCR\\tesseract.exe",
  "tesseract_psm": 6,
  "hotkey_ocr": "win+shift+x",
  "hotkey_clip": "win+shift+c",
  "hotkey_clear": "win+shift+v",
  "request_timeout_sec": 15,
  "max_retries": 2,
  "overlay_timeout_sec": 60,
  "max_overlay_width_px": 480
}
```

---

## What changes inside TA_Grader.py (vs the 242-line original)

| Section | Before | After |
|---|---|---|
| Imports | `subprocess, keyboard, pytesseract, PIL, tkinter` | Same minus `subprocess`, plus `requests`, `ctypes` |
| `query_opencode` | WSL subprocess, `opencode run`, 5-min timeout | `query_model` — `requests.post` with retry+backoff for connection/5xx; 15s default timeout; 2 retries |
| `show_answer` | `messagebox.showinfo` (modal, blocks) | `show_floating` — Toplevel at cursor, Thinking→Answer state, FocusOut dismiss, configurable timeout, tracked for clear-all |
| Hotkeys | X, C | X, C, V (clear all) |
| Config | wsl_distro, project_dir, tesseract_path, hotkey_* | All new fields above |
| Auth | WSL inherits WSL Ubuntu env | `get_api_key` — Doppler first, env var fallback, in-memory only |
| Status window | Shows hotkey reminder | Same, plus connection dot (green=OK, red=error, gray=idle) |
| DPI | Default | `ctypes.windll.shcore.SetProcessDpiAwareness(1)` |
| OCR psm | Hardcoded 6 | Configurable |
| Error handling | Basic | Empty-OCR detected, empty-response detected, both surface specific error messages |

---

## File layout (post-build)

```
~/Projects/ta-grader/                    ← [workstation], versioned, source of truth
├── TA_Grader.py                          ← modified (~310 lines)
├── TA_Grader.original.py                 ← 242-line original, kept for diff
├── config.example.json
├── README.md
├── CHANGELOG.md
├── PLAN.md                               ← this file
├── MMR_REVIEW.md                         ← review summary
└── .git/                                 ← git init, initial commit
```

The actual running copy on [laptop] lives at `[redacted-windows-path] Source of truth is [workstation]; user copies to [laptop] after each change.

---

## Risks and gotchas

1. **`<FocusOut>` reliability on Windows Toplevels** — known pattern, but Toplevels owned by a withdrawn root sometimes lose focus events. Mitigation: configurable hard timeout + `Win+Shift+V` clear-all.
2. **Tesseract path is Windows-specific** — if Tesseract is missing, `Win+Shift+X` is disabled; `Win+Shift+C` (clipboard path) still works.
3. **Doppler CLI / env var for key** — Doppler first, env var fallback. Token is held in memory only, never on disk.
4. **Cursor position for overlay placement** — captured at drag-release, not current pointer, so the overlay doesn't jump as the user moves to click the web portal.
5. **Multiple overlays in flight** — each is its own Toplevel, dismisses independently on its own focus-out. Win+Shift+V clears all.
6. **DeepSeek rate limits / outages** — no fallback. Overlay shows "Service unavailable — try again" on error. User retries.
7. **Privacy** — OCR'd question text leaves [laptop] and goes to DeepSeek. For MC questions, fine. If grading essays or anything with student PII, would need to swap to a local model.

---

## MMR feedback applied

- ✅ Env var fallback for API key (in addition to Doppler)
- ✅ Reduce default timeout 30s → 15s
- ✅ DPI awareness (`SetProcessDpiAwareness`)
- ✅ Auto-size overlay to text content
- ✅ Configurable Tesseract psm
- ✅ Empty-OCR / empty-response validation with specific errors
- ✅ Retry with exponential backoff (1s, 2s) for connection errors and 5xx
- ✅ Configurable overlay timeout (60s default)
- ✅ "Thinking..." placeholder overlay while model call is in progress

**Skipped (out of scope per "easiest"):** PyInstaller/system-tray packaging, Win+Shift+Z re-show last answer, copy-letter-to-clipboard hotkey, version check, confidence signal in persona, subject-aware formatting, theme options, debug mode, accessibility toggles.

---

## What this plan explicitly does NOT include

- No `opencode serve` on [workstation].
- No project dir on [workstation] beyond `~/Projects/ta-grader/`.
- No grade storage, no submit button, no note field, no radio boxes.
- No session continuity, no memory across calls.
- No API key on disk in the Windows tool config (Doppler or env var only).
- No custom opencode agent config.
- No changes to the existing Hermes config.

---

## Verification (end-to-end, after the user copies to [laptop])

1. Tesseract at `C:\Program Files\Tesseract-OCR\tesseract.exe` on [laptop].
2. Windows Python has `keyboard`, `pytesseract`, `PIL`, `tkinter`, `requests` installed.
3. Doppler CLI installed on [laptop] (or env var set as fallback).
4. `TA_Grader.py` runs as Administrator; status window appears; connection dot turns green after first call.
5. Drag-select a test question from any window. Floating "Thinking…" overlay appears within ~1s, replaced by the answer within ~3s.
6. Click anywhere outside the overlay → it disappears.
7. Press `Win+Shift+X` 3x in a row → 3 overlays stack (or stagger if cursor moves).
8. Press `Win+Shift+V` → all overlays clear.
9. Stop network to test error path → status window turns red; next call shows "Service unavailable" overlay.

---

## Decisions already made (not open for re-litigation)

- Single provider (DeepSeek) — user picked Option A.
- No fallback — user picked Option A.
- Doppler for key delivery with env-var fallback — user picked "Doppler CLI on [workstation]."
- Stateless per call — confirmed.
- Floating overlay with FocusOut dismiss + timeout — matches user's "click away to clear."
- Subjects: general education (history, lit, math, etc.) — confirmed.
- Output format: structured 4-line persona — derived from "best answer with secondary options if close."
