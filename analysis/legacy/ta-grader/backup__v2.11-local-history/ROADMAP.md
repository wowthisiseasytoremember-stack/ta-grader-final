# ROADMAP.md — TA Grader

**Last updated:** 2026-07-07 19:55 UTC
**Status:** v2.3 in production on surfacebook.

## Phases

### Phase 0 — Fenced baseline (DONE — 2026-07-06)

- Original 242-line `TA_Grader.py` on surfacebook Desktop.
- WSL hop → `opencode run` → `messagebox.showinfo` popup.
- Single provider (whatever opencode was configured to use).
- Hardcoded key in `config.json` next to the script.

### Phase 1 — Migrate to floating overlay, direct HTTPS, MMR review (DONE — 2026-07-07)

- Removed WSL hop. Direct HTTPS to DeepSeek chat completions.
- Replaced `messagebox.showinfo` (modal) with non-modal `tk.Toplevel` floating panel.
- Added retry/backoff, empty-OCR detection, empty-response detection, DPI awareness.
- 4/5 MMR models returned content; 8 suggestions applied, 12 deferred.
- End-to-end test passed on surfacebook (Tesseract, OCR, model round-trip).

### Phase 2 — 2-endpoint fallback chain (DONE — 2026-07-07)

- `primary` (direct DeepSeek) + `fallback` (opencode-zen /go/).
- Per-endpoint key delivery (Doppler → env var).
- `verify_all_keys` at startup fails fast.
- `OPENCODE_ZEN_API_KEY` discovered in Doppler and persisted on surfacebook.
- Forced-fail test proves fallback takes over.

### Phase 3 — Speed + UX: streaming, top-right anchor, big text, minimal persona (DONE — 2026-07-07)

- Streaming via SSE. First token in ~500ms, text updates in place.
- Persistent `requests.Session` for HTTP keep-alive.
- Top-right anchor (was: bottom-right / mouse release).
- 18pt bold Segoe UI (was: 10pt regular).
- Persona simplified to one line: `<letter>) <answer text>`.
- `max_tokens: 60` (was 300). Streaming chunks went from 37 → 4.
- Sample outputs: `B) Treaty of Versailles`, `C) 30`, `B) 4`.

### Phase 3b — Polish + thinking-mode fix (DONE — 2026-07-07)

- Removed dead code (`query_model`, `_call_one`, `clean_ansi`, status wrapper). 688 → 645 lines.
- Win+Shift+Z re-show last answer (in-memory buffer, max 5).
- Smarter OCR: psm 6 first, psm 3 fallback if empty.
- Defensive SSE parser: empty choices, missing delta, list index out of range.
- **Critical fix**: `chat_template_kwargs: {enable_thinking: false}` to suppress the model's reasoning trace. Without this, `deepseek-v4-flash` puts the answer in `reasoning_content` and leaves `content` empty.
- `max_tokens: 200` (was 60) — with thinking enabled, the model was running out of budget for the actual answer.

### Phase 3c — Live-iteration fixes (DONE — 2026-07-08)

User took the tool to live grading and reported 3 regressions in succession. All fixed:

- **v2.9: fully-black region picker.** v2.6 used `wm_attributes -transparentcolor white` for the snipping-tool "hole" effect. `transparentcolor` is documented as "may not work correctly with overrideredirect" and on the user's Windows version it silently failed — leaving a fully-opaque black toplevel covering the screen. Fix: revert to simple uniform 30% dim (`-alpha 0.3`). The 4 dim rectangles around the selection are now visual contrast (darker) rather than functional opacity. Works on every Windows version.

- **v2.10: env vars not visible in elevated processes.** `setx` writes to `HKCU\Environment`, but elevated ("Run as Administrator") Python processes don't reliably inherit user-level env vars. First live launch showed "API key not found" even though `reg query` confirmed the value was set. Fix: `Run_TA_Grader.bat` now sets both keys inline before launching Python.

- **v2.11: thinking text still leaking.** The v2.8 regex post-processor wasn't reliable — the model occasionally produced preamble that the regex didn't catch cleanly. Fix: API-level JSON mode (`response_format: {"type": "json_object"}`) structurally constrains the model to output `{"answer": "..."}`. New `_extract_answer_json` parser strips the wrapper. The model CANNOT produce thinking/preamble in the response.

### Phase 4 — Live grading sessions (IN PROGRESS — user-driven)

- User runs `Run_TA_Grader.bat` as Administrator.
- User opens the grading portal and starts batch-grading.
- **Acceptance**: user can grade ~30 questions in a row with no context switching, no failed OCR, no model timeouts. Sub-second per question after the first.

### Phase 5 — Polish based on real usage (FUTURE, only if pain is reported)

- If OCR garbles text on specific question layouts: add per-question PSM overrides or a "redo this question" hotkey.
- If the user wants a copy-to-clipboard hotkey: add `Win+Shift+B` that copies the latest answer letter to the clipboard.
- If the user wants per-subject personas: add a hotkey to swap `system_prompt` mid-session.
- If the user wants per-paper memory: add session continuity (stateful, breaks the current "stateless" invariant).
- If the user wants other model providers: add to the `endpoints` list.

## What was explicitly NOT done (and why)

- **PyInstaller + system-tray packaging**: would remove the Admin requirement, but adds packaging complexity. User accepted the Admin requirement.
- **Pre-warm model connection**: a no-op since the model is server-side; HTTP keep-alive (in Phase 3) is the closest equivalent.
- **Re-show last dismissed overlay**: adds state, user said stateless. Defer until asked.
- **Confidence signal in persona**: adds a line per answer, low value vs. clutter. Defer until asked.
- **Cached last answer for error fallback**: adds state, contradicts the stateless invariant. Defer until asked.
- **Version check / auto-update from ichabod**: over-engineering for a single-user tool. User can `scp` the new file.
- **Debug mode logging**: not needed for v1. Defer until asked.
- **Theme options, accessibility toggles**: out of scope. Defer until asked.

## Risks (still open)

- **`<FocusOut>` reliability on Windows Toplevels**: known pattern, mitigated by `Win+Shift+V` clear-all + 60s hard timeout. No mitigation has been needed in practice yet.
- **Tesseract accuracy on question layouts**: psm 6 is the default and works for the user's GE MC layouts. If a course has unusual layouts (e.g., images, multi-column), may need to tweak.
- **DeepSeek rate limits**: 0/0 on the test run, but at high QPS this could matter. The fallback chain covers it.
- **opencode-zen free tier at `/v1/` returns 401** for this account. Only `/go/` paid tier works. If the user later obtains free-tier credits, the URL can be swapped in `config.json`.

## Handoff template (for future sessions)

```
Session: <date>
Phase: <which one>
What was done: <one-line summary>
What worked: <one-line>
What didn't: <one-line>
Next action: <one-line>
Blocker (if any): <one-line>
```

## Last-reviewed

2026-07-07 19:55 UTC — v2.3 complete. Phase 4 (live grading) is the next action; user-driven, no automated work pending.
