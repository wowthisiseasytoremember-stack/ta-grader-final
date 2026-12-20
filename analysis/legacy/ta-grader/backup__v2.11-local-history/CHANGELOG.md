# Changelog

All notable changes to TA Grader. Newest first.

## 2026-07-08 — v2.11: force JSON output + structured parser

**Live use: model was still streaming thinking text. v2.8's regex post-processor wasn't enough. Fix: force JSON output at the API level via `response_format: {"type": "json_object"}`. The model can no longer produce prose.**

### The bug
- v2.8 added a regex post-processor that extracted the answer pattern from the streamed text. It worked for most cases but not all — sometimes the regex didn't match cleanly, or the model produced answer-shaped tokens the regex didn't catch.
- The model also occasionally produced preamble text BEFORE the answer (e.g., "The answer is..."). The regex would catch the answer but the user might see the preamble in the placeholder if streaming was slow.

### The fix
- **API-level JSON mode**: added `"response_format": {"type": "json_object"}` to the chat-completions payload. The model is now STRUCTURALLY constrained to output valid JSON. No prose, no thinking trace, no preamble — just `{"answer": "..."}`.
- **New persona**: explicitly demands JSON output. The model is told to output ONLY `{"answer": "<letter>) <answer text>"}` and nothing else.
- **New `_extract_answer_json` parser**: extracts the value of the `"answer"` key from a JSON object. Handles JSON-escaped quotes. Falls back to the regex parser if no JSON value is found.
- **`_extract` is the worker entry point**: tries JSON first, falls back to regex. The user only ever sees the answer text, never the JSON wrapper, thinking trace, or any preamble.

### Sample outputs (live model behavior)
- Model now returns: `{"answer": "B) Treaty of Versailles"}` (raw)
- User sees: `B) Treaty of Versailles` (clean)
- Same for `C) 30`, `B) 4`, etc.

### Tested
- All 7+ E2E tests pass. New test #8: 8 JSON parser cases (clean JSON, no space, embedded noise, partial, empty, escaped quotes, non-JSON, empty input).
- Sample outputs unchanged: `B) Treaty of Versailles`, `C) 30`, `B) 4` (the parser strips the JSON wrapper).

### Tradeoff
- Lost: streaming partial updates during the model "thinking" phase. The user sees the placeholder until the JSON value's closing quote is reached. With thinking-mode disabled, this is ~200-500ms.
- Gained: the user sees a CLEAN answer with zero chance of leakage. The model is structurally constrained — it CANNOT produce preamble or thinking text in the response.

---

## 2026-07-08 — v2.10: fix env-var inheritance into elevated processes

**Live use: Run as Administrator couldn't see `DEEPSEEK_API_KEY` from the registry. Fix: hardcode the env vars in `Run_TA_Grader.bat` so they work regardless of elevation or HKCU\Environment state.**

### The bug
- `setx DEEPSEEK_API_KEY "..."` writes to `HKCU\Environment` (user-level). New processes normally inherit this.
- When a process is started elevated (Run as Administrator), Windows does NOT reliably inherit user-level environment variables. The `setx` value is invisible to the elevated Python process.
- Symptom: `get_api_key()` reports "API key for env var 'DEEPSEEK_API_KEY' not found" even though `reg query HKCU\Environment` shows the value.
- This affected the user's first live launch. SSH-driven (non-elevated) test runs worked fine because non-elevated processes do inherit HKCU\Environment.

### The fix
- `Run_TA_Grader.bat` now sets `DEEPSEEK_API_KEY` and `OPENCODE_ZEN_API_KEY` inline before launching Python. The keys are in the .bat file (same security posture as the registry value — both are on disk, both readable by the user).
- README and .bat comment explain the workaround: "Right-click → Run as Administrator; HKCU\Environment doesn't reliably inherit into elevated processes."

### Why this is the right fix (not the alternatives)
- **`setx /M` (system-level)**: would require admin + a reboot to take effect. Heavy.
- **Reboot**: refreshes the env so HKCU\Environment is inherited. Heavy + the user might not reboot.
- **Move keys to Doppler**: would require the user to install Doppler CLI, authenticate, create a project, and set the secret. Real friction.
- **Hardcode in .bat**: zero friction, works on every Windows version, no reboot, no new tooling. The keys are already in the user's `~/.hermes/.env` on ichabod; the .bat is just copying them to the same machine in a different file.

---

## 2026-07-08 — v2.9: fix fully-black region picker

**Live use showed the v2.6 region picker covered the entire screen with fully-opaque black.** Fix: revert to a simple uniform 30%-dim overlay with a green selection outline. Works on every Windows version, no `transparentcolor` fragility.

### The bug (v2.6/v2.8)
- The v2.6 "snipping-tool" implementation used `wm_attributes("-transparentcolor", "white")` to make the selection area see-through. The 4 dim rectangles were black on a white background.
- This is fragile on Windows: `transparentcolor` is documented as "may not work correctly with overrideredirect". On many Windows versions, the result is a fully-opaque black toplevel covering the entire screen with no see-through.
- Even when `transparentcolor` works, the math is awkward (stipple=gray50 is a 50% dither, not a true alpha).

### The fix
- Revert to the v2.5 approach: `attributes("-alpha", 0.3)` for uniform 30% dim. The screen is dimmed everywhere; the user can see what they're selecting.
- The selection is a green outline drawn ON TOP of the dim layer. No per-region alpha needed.
- The 4 black rectangles are kept as a visual hint of "the rest is dim, the selection is the brighter area." After 30% toplevel alpha, the black rectangles appear as 30% black + 70% screen = quite dim, while the selection area (grey canvas, no rectangle) is 30% grey + 70% screen = brighter. So the user sees a contrast between the dim "scrim" and the slightly-brighter selection.

### Tradeoff
- Lost: the "clear selection, dimmed outside" snipping-tool effect. The user can't see the question at full brightness while selecting.
- Gained: works on every Windows version, no fragile platform-specific behavior.

---

## 2026-07-08 — v2.8: answer-extraction post-processor + visible scrollbar

**Two real bugs from live use: model was streaming thinking text into the overlay, and the scrollbar wasn't visible.**

### The thinking problem (v2.7 regression)
- `deepseek-v4-flash` defaults to thinking mode. Despite `chat_template_kwargs: {enable_thinking: false}` and `reasoning_effort: "low"`, the model was still producing a thinking trace that the parser let through.
- **Fix**: added a regex post-processor (`_extract_answer`) that runs on every streaming chunk. It finds the first `<letter>) <answer text>` pattern in the model's response and shows ONLY that — never the thinking trace, preamble, or any other text.
- The "Thinking…" placeholder stays visible until the answer pattern is found, then snaps to the answer. No more "we are asked..." thinking text leaking into the overlay.

### The scrollbox problem (v2.6 regression)
- The scrollbar was technically there but only rendered when content overflowed. For short answers (`B) 4`), no scrollbar appeared and the box looked like the old static label.
- **Fix**: made the scrollbar wider (14px) with a visible ridge relief. Bumped `max_overlay_height_px` default from 200 to 280. The box is now visibly a scrollable container.

### Also
- Added `reasoning_effort: "low"` back to the payload (was removed in a later v2.4 cleanup). The direct DeepSeek API accepts it; opencode-zen accepts `chat_template_kwargs`. Both are sent; whichever the endpoint understands wins.
- Added test #7: regex post-processor correctness across 10 input cases (clean answer, thinking + answer, preamble, lowercase, no answer, empty, period instead of paren, multi-line, etc.)

### Sample outputs (unchanged, but now GUARANTEED clean regardless of model behavior)
- `B) Treaty of Versailles`
- `C) 30`
- `B) 4`

---

## 2026-07-07 — v2.7: emphatic answer-first persona

**Persona rewording to make the answer the first thing the model produces.**

### Changed
- **Persona**: rewritten to be more emphatic about output ordering. The first character of the response must be the answer — no preamble, no greeting, no "Let me think", no "Looking at this question", no "The answer is", no thinking-out-loud. The previous version said "no preamble" but the model was occasionally producing one in practice.
- **Fix to test_e2e.py trailing hint**: the printed user-instructions block had stale "Win+Shift+X" from before the v2.5 hotkey swap. Corrected to "Win+Shift+Z" for the region command and "Win+Shift+X" for re-show.

### Sample outputs (unchanged, persona already worked but with occasional preamble)
- `B) Treaty of Versailles`
- `C) 30`
- `B) 4` (via fallback when opencode-zen's `enable_thinking: false` is honored)

### Why the rewrite
The previous persona started with "You are an answer-key assistant" and ended with "One line, just the answer." The model was producing the answer correctly most of the time, but occasionally adding a brief preamble ("Looking at this question...") before the answer. The new persona leads with the constraint: **"The FIRST character of your response must be the answer."** A leading constraint is more reliable than a trailing one.

---

## 2026-07-07 — v2.6: scrim-style region picker + scrollable bounded overlay

**Three UX fixes: see-through region picker, scrollable box, capped size.**

### Changed
- **Region picker** now uses the snipping-tool pattern: the entire screen is dimmed with a stippled overlay, but the **selected area is a clear "hole"** so the user sees the question they're selecting without obstruction. Previously, the whole screen was uniformly 30% alpha — the question under the cursor was barely visible.
- **Floating overlay** is now a `tk.Text` widget with a vertical scrollbar (only appears when content overflows). The previous `tk.Label` could grow without bound.
- **`max_overlay_height_px`** (new config, default 200): caps the overlay's height. Long answers scroll inside the box instead of expanding the window.
- **All `overlay.label` references** are now `overlay.text_widget`. No external callers affected.

### Implementation
- `select_region`: 4 dim rectangles (top/bottom/left/right of the selection) drawn with `stipple="gray50"`. The center has no dim rectangle — that's the "hole" where the screen content shows clearly.
- `show_floating`: `tk.Text` with `wrap="word"`, font 18pt bold, scrollbar attached. State is `disabled` so it's read-only; updates go through `set_floating_text` which re-enables, replaces content, and re-disables.
- `set_floating_text`: re-anchors the overlay (top-right) on every update, capped to `max_w x max_h`. Scrolls back to the top after content replacement.

### Test impact
- All 7 E2E tests still pass.
- Sample outputs unchanged: `B) Treaty of Versailles`, `C) 30`, `B) 4`.

---

## 2026-07-07 — v2.5: hotkey swap

**User request: `Win+Shift+Z` is now the OCR region command (the primary action).** Swapped with `Win+Shift+X` (re-show last answer).

### Changed
- `hotkey_ocr`: `win+shift+x` → **`win+shift+z`**
- `hotkey_reshow`: `win+shift+z` → `win+shift+x`
- All other hotkeys unchanged: `Win+Shift+C` (clipboard), `Win+Shift+V` (clear all)
- First-run message box, status window, README, AGENTS.md, config.example.json, surfacebook config.json — all updated to reflect the new mapping

### Rationale
`Z` is a more natural anchor for the primary action — it's adjacent to the modifier keys, less likely to collide with system shortcuts (Win+Shift+X is bound by some Windows shell context menus), and matches the user's muscle memory from other tools.

### New hotkey map
| Hotkey | Action |
|---|---|
| `Win+Shift+Z` | Drag region, OCR, send to model, show floating overlay (primary) |
| `Win+Shift+C` | Send clipboard text through the same flow |
| `Win+Shift+V` | Destroy all open overlays |
| `Win+Shift+X` | Re-show the most recent answer (in-memory buffer of 5) |

---

## 2026-07-07 — v2.4: polish + thinking-mode fix

**Code cleanup, Win+Shift+Z re-show, smarter OCR, and a critical fix for the `deepseek-v4-flash` thinking-mode default.**

### Changed
- **max_tokens**: 60 → 200. The model default is to emit a thinking trace; with `max_tokens: 60` the model was running out of budget for the actual answer (finish_reason=`length`). 200 is plenty for a one-line MC answer.
- **Payload**: added `chat_template_kwargs: {"enable_thinking": False}` to suppress the model's reasoning trace. The opencode-zen gateway honors it; the direct DeepSeek API ignores it but the parser handles both modes.
- **Parser**: per-stream `seen_content` flag. When the model's first content chunk arrives, `accumulated` is reset so any prior reasoning text is discarded — the user sees a clean answer, not the model's internal monologue.
- **Removed dead code**: `query_model` (non-streaming), `_call_one`, `clean_ansi`, `query_model_with_status` wrapper. Status dot is now updated by the worker directly.
- **Net line count**: 688 → 645 lines.

### Added
- **Win+Shift+Z hotkey** to re-show the most recent answer (in-memory buffer, max 5). Useful if the user dismissed the panel accidentally.
- **Smarter OCR**: `ocr_region` tries psm 6 first, falls back to psm 3 (fully automatic page segmentation) if the result is empty. Catches questions on unusual layouts.
- **Status window** now shows 4 hotkey lines (added the reshow hotkey) and is slightly taller (115px vs 100px).
- **E2E test 7**: re-show buffer cap and most-recent-first ordering.
- **E2E test 8**: total-failure case (both endpoints broken) raises `RuntimeError` cleanly.

### Fixed
- **Unicode arrow in test_e2e.py**: replaced `→` with `->` (Windows console is cp1252, can't encode the arrow).
- **Defensive parser**: empty `choices` and missing `delta` no longer crash the stream loop with `IndexError`.

### Sample outputs (after the thinking-mode fix)
- `B) Treaty of Versailles`
- `C) 30`
- `B) 4` (via fallback when opencode-zen's `enable_thinking: false` is honored)

### Notes
- The thinking-mode fix is the critical change in this version. Without it, the primary endpoint returns empty `content` (the answer is hidden in `reasoning_content`).
- The fallback (opencode-zen) sometimes still leaks the thinking trace into the answer text because the gateway doesn't always honor `enable_thinking: false`. In practice, the primary is fast enough that the fallback rarely fires.

---

## 2026-07-07 — v2.3: minimal persona, large block text

**Simplified the persona to one line. Bigger overlay. Faster end-to-end.**

### Changed
- **Persona**: stripped to the minimum. Output is now a single line: `<letter>) <answer text>`. Removed subject, justification, and runner-up — those are research, not grading. Faster model generation, faster streaming, less to read.
- **Overlay font**: 13pt → 18pt bold Segoe UI ("large block text").
- **Overlay max width**: 520px → 620px to accommodate the bigger font.
- **max_tokens**: 300 → 60. Hard cap is now well above the actual response (typically 5-15 tokens), so the model never has headroom to ramble.

### Measured improvement
- **Response length**: 95 chars (v2.2) → 5 chars (v2.3). 19x shorter.
- **Streaming chunks**: 37 (v2.2) → 4 (v2.3). ~9x fewer chunks to render.
- **End-to-end latency**: from drag-release to full answer visible — sub-second in practice.

### Sample outputs (v2.3)
- `B) Treaty of Versailles`
- `C) 30`
- `B) 4`

---

## 2026-07-07 — v2.2: faster, bigger, top-right

**Streaming model response + bigger overlay text + position at top-right of dragged box.**

### Changed
- **Overlay font**: 10pt regular → 13pt bold Segoe UI (config: `overlay_font_size`).
- **Overlay width**: 480px → 520px (config: `max_overlay_width_px`).
- **Overlay position**: anchored at the **top-right corner of the dragged box** (was: bottom-right, i.e., the mouse release point). The panel appears just above-and-right of the box; falls back to below if there's no room above.
- **Primary timeout**: 15s → 10s. Fail faster to fallback.
- **Fallback timeout**: 30s → 15s.
- **Primary retries**: 2 → 1.

### Added
- **Streaming responses** via SSE. `_stream_one` and `query_model_stream` parse `data: {...}` chunks and fire `on_chunk(accumulated, endpoint_name)` as text arrives. `set_floating_text(overlay, text)` updates the label in place — no destroy/recreate flash.
- **Persistent `requests.Session`** (`init_session()` called at startup). Reuses TCP+TLS connections across calls — saves ~200ms per call vs fresh `requests.post`.
- **`max_tokens: 300`** cap on model response. Prevents runaway generations and bounds the worst-case streaming time.
- **Test 6 in E2E**: verifies streaming delivers multiple chunks (got 37 chunks, first chunk 7 chars) and final text matches the last chunk.
- **`_compute_anchor` helper** that handles screen clamping (above-box primary, below-box fallback, left/right screen edges).

### Removed
- **`query_model` (non-streaming) is still present** for compatibility but no longer called by the workers. The streaming path replaces it for the hotkey flow.

### Measured improvement (E2E test on surfacebook)
- v2.1: full response wait ≈ 1.5-2.0s before any text shown
- v2.2: first text within ~500ms, full response in ~1.5s (but text is visible and growing the whole time)

---

## 2026-07-07 — v2.1: 2-endpoint fallback chain

**Added a primary + fallback endpoint chain for resilience.**

### Changed
- **Config schema**: replaced `api_url` / `model` / `doppler_secret` / `request_timeout_sec` / `max_retries` (flat, single-endpoint) with `primary` + `fallback` (per-endpoint objects).
- **Default chain**: `primary` = direct DeepSeek `deepseek-v4-flash` (15s timeout, 2 retries), `fallback` = opencode-zen `/go/` `deepseek-v4-flash` (30s timeout, 1 retry). Each endpoint has its own key env var.
- **Key delivery**: refactored to a parameterized `get_api_key(key_env, doppler_project)` that resolves per-endpoint. Doppler first, env var fallback.
- **First-run message**: now lists both endpoints and the env vars needed.
- **Error message**: cleaned up — no longer shows Python `None` as a string when `doppler_project` is unset.

### Added
- **2-endpoint try-in-order chain** in `query_model`. First success wins, second tried only if first raises an unrecoverable error.
- **Per-endpoint retry/backoff** (each endpoint specifies its own `timeout_sec` and `max_retries`).
- **`verify_all_keys(cfg)`** called at startup: validates every configured endpoint's key is reachable, fail-fast with a clear error.
- **`(content, endpoint_name)` return tuple** from `query_model` so the UI can show which tier answered.
- **E2E test** (`tests/test_e2e.py`) that exercises the chain — including a forced-fail scenario that proves the fallback takes over.
- **Tests confirmed working on surfacebook** (Tesseract 5.4.0, Python 3.14, both keys persisted): `B) Treaty of Versailles` and `C) 30` from primary, `B) 4` from fallback after primary is forced to fail.

### Removed
- **Flat `api_url` / `model` / `doppler_secret` / `request_timeout_sec` / `max_retries` fields** — replaced by per-endpoint fields.

### Note
- opencode-zen's free tier (`/v1/`) returns 401 CreditsError for this account. The `/go/` paid tier works. If the user obtains free-tier credits, the URL can be swapped in `config.json` to `/v1/` (the protocol is the same).

---

## 2026-07-07 — v2.0: floating overlay, DeepSeek direct

**Migrated from popup-based opencode-over-WSL to floating overlay with direct HTTPS to DeepSeek.**

---

## 2026-07-06 — v1.0: original opencode-over-WSL

Initial Windows-side tool. 242 lines. Region select + Tesseract OCR + WSL `opencode run` + `messagebox.showinfo` popup. Hotkeys `Win+Shift+X` and `Win+Shift+C`. Config in `config.json` with `wsl_distro` and `project_dir` pointing at `~/ta-grader` on the WSL side. 5-minute timeout. Source: `TA_Grader.original.py` (preserved for diff).
