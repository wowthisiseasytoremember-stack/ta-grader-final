# ARCHITECTURE.md — TA Grader

**Last updated:** 2026-07-07 19:55 UTC
**Source of truth:** `~/Projects/ta-grader/`

## System boundaries

The tool is a **Windows-only thin client** that:

1. Captures a screen region (Tk + global hotkey).
2. OCRs it (Tesseract).
3. Sends the text to a hosted chat-completions API (DeepSeek primary, opencode-zen fallback).
4. Streams the response into a floating Tk Toplevel at the top-right of the dragged box.

The tool does **not**:

- Record grades (the grading portal does).
- Persist question text or answers (everything is ephemeral).
- Run a server (no daemon, no listener, no port).
- Store API keys on disk (Doppler or env var only, in-memory at runtime).

## Invariants

These are non-negotiable. Changing any of these is a major-version event.

### Capture layer

- The capture region MUST be selected by the user, not auto-detected. Auto-OCR of the whole screen is too slow and too error-prone.
- Tesseract MUST be the OCR engine. Switching to a cloud OCR adds latency that defeats the purpose.
- The OCR call MUST run on the main thread. Worker threads don't own Tk widgets.
- Global hotkeys MUST require Administrator on Windows (the `keyboard` library's design).

### Model layer

- The model call MUST include `"response_format": {"type": "json_object"}` in the payload. This is the only reliable way to suppress thinking/preamble — the model is structurally constrained to output valid JSON.
- The model call MUST stream SSE deltas, not wait for the full response. The user sees text within ~500ms.
- The model call MUST go over HTTPS, never plain HTTP. OCR text may include student PII.
- API keys MUST be looked up at call time via `get_api_key(key_env, doppler_project)`, never read from disk in the tool.
- The model call MUST retry on connection errors and 5xx, never on 4xx. 4xx means "your request is wrong" — retrying makes it worse.
- The fallback chain MUST be tried in order. First success wins. Configured as a list in `config.json` (`primary`, `fallback`).
- The connection MUST use a persistent `requests.Session` for HTTP keep-alive. Fresh `requests.post` per call wastes ~200ms on TCP+TLS handshake.
- The model call MUST include `chat_template_kwargs: {enable_thinking: false}` and `reasoning_effort: "low"` as belt-and-suspenders for endpoints that support them. JSON mode is the primary defense; these are latency optimizations.
- The model call MUST allocate `max_tokens: 200` (configurable). With thinking disabled, the model uses ~30 tokens for the answer; 200 is a safe headroom.
- The parser MUST extract the `"answer"` field from the JSON response. A regex parser is a fallback for endpoints that ignore `response_format`. The user NEVER sees the JSON wrapper, thinking trace, or any preamble.

### UI layer

- The floating panel MUST be a `tk.Toplevel` (not `messagebox` — modal popups block the workflow).
- The panel MUST auto-dismiss on `<FocusOut>` so the user can click into the grading portal without first closing the panel.
- The panel MUST be positioned at the **top-right of the dragged box**, not the mouse release point. The user reads the answer, not the cursor.
- The panel MUST use 18pt bold Segoe UI on dark background. Bigger = faster to read.
- The panel MUST update its text **in place** as the JSON `"answer"` value streams in. Destroying and recreating the Toplevel causes a flash that hides the early tokens.
- The panel MUST have a hard timeout (default 60s) as a safety net in case `<FocusOut>` doesn't fire.
- The panel MUST be clamped to screen edges. Off-screen panels are useless.
- The panel MUST be a `tk.Text` widget with a `tk.Scrollbar` so long answers scroll instead of expanding the window. Capped at `max_overlay_height_px` (default 280).

### Region picker (snipping-tool pattern)

- The region picker MUST use uniform 30% alpha (`-alpha 0.3`) so the screen is dimmed everywhere and visible through the dim. Tk's `-transparentcolor` is unreliable on Windows with `overrideredirect` — do not use it.
- The selection rectangle MUST be drawn as a green outline on the dim layer so the user can see what they're selecting.

### UI layer

- The floating panel MUST be a `tk.Toplevel` (not `messagebox` — modal popups block the workflow).
- The panel MUST auto-dismiss on `<FocusOut>` so the user can click into the grading portal without first closing the panel.
- The panel MUST be positioned at the **top-right of the dragged box**, not the mouse release point. The user reads the answer, not the cursor.
- The panel MUST use 18pt bold Segoe UI on dark background. Bigger = faster to read.
- The panel MUST update its text **in place** as the stream arrives. Destroying and recreating the Toplevel causes a flash that hides the early tokens.
- The panel MUST have a hard timeout (default 60s) as a safety net in case `<FocusOut>` doesn't fire.
- The panel MUST be clamped to screen edges. Off-screen panels are useless.

## Lifecycle contracts

- **Startup**: load config → verify all endpoint keys (fail-fast) → create persistent `Session` → register hotkeys → show status window.
- **Hotkey press** (`Win+Shift+X`): select region (main thread) → OCR (main thread, fast) → show "Thinking…" placeholder → spawn worker thread → worker streams model → each chunk updates the placeholder in place.
- **Hotkey press** (`Win+Shift+C`): same as above, but skip region select, use clipboard.
- **Hotkey press** (`Win+Shift+V`): destroy all `_active_overlays`.
- **Failure modes** (see "Failure invariants" below).

## Failure invariants

| What goes wrong | What happens | What must NOT happen |
|---|---|---|
| Tesseract missing at config path | `Win+Shift+X` is disabled; `Win+Shift+C` still works; log entry; status window shows a message | Don't crash; don't keep retrying OCR; don't suggest reinstalling Tesseract in a popup |
| OCR returns empty | Floating panel shows "No text found in region. Try a larger area, or use the clipboard hotkey (Win+Shift+C)." | Don't send empty text to the model; don't block the user with a modal |
| Primary endpoint fails (4xx, 5xx, timeout, connection error) | Try fallback endpoint | Don't retry primary more than `max_retries`; don't show error to user if fallback succeeds |
| All endpoints fail | Floating panel shows "Service unavailable — …" with the actual error | Don't crash; don't show a modal; don't swallow the error silently |
| User clicks outside the panel | Panel auto-dismisses | Don't keep it open; don't require an explicit close |
| User presses `Win+Shift+V` | All panels destroy | Don't leave zombie Toplevels; don't require a per-panel close |
| API key missing at startup | Modal `messagebox.showerror` on first run, then `sys.exit(1)` | Don't silently continue with no key; don't mask the error |
| Global hotkey registration fails (not Admin) | Modal `messagebox.showerror` explaining the Admin requirement, then `sys.exit(1)` | Don't silently leave hotkeys unregistered; don't try to register per-hotkey fallback |
| `requests.Session` not initialized | Streaming raises "init_session() was not called" | Don't fall back to fresh `requests.post`; that defeats keep-alive |
| Config missing or malformed | Auto-create with defaults on first run, then exit; on subsequent runs, fail loud | Don't silently use stale config; don't merge in random fields |

## Key delivery contract

```
1. Doppler CLI: doppler secrets get --plain <KEY_ENV> -p <doppler_project>
2. Env var: os.environ.get(<KEY_ENV>)
```

The first non-empty result wins. The key is held in memory only, never written to disk, never logged. If both fail, the tool fails loud with a specific message about which env var to set.

## Protected owners

- `TA_Grader.py` is the only file that ships to surfacebook. `TA_Grader.original.py` is reference; do not delete.
- `config.json` is user-local, in `.gitignore`, never committed.
- `tests/test_e2e.py` is the only diagnostic the user can re-run. Keep it working.

## Token / action safety

- The `OPENCODE_ZEN_API_KEY` and `DEEPSEEK_API_KEY` env vars are secrets. Never write them to a file that gets committed. Never log them.
- `DOPPLER_TOKEN` is also a secret. Never write it anywhere.
- The model can return arbitrary text. The user reads it; it does not execute. No code execution, no shell injection, no path traversal.

## What "done" looks like

- User opens the grading portal.
- User presses `Win+Shift+X`, drags over a question, sees the answer in a big bold panel at the top-right of the box within ~500ms.
- User clicks into the portal, marks correct/incorrect. Panel disappears on click-away.
- Repeat. Sub-second per question after the first.
- No server, no popup, no context switch, no key on disk, no grade record.
