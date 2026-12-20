# MMR Review Summary — TA Grader Plan

**Date:** 2026-07-07
**Mode:** goal-first
**Set:** FREE (5 models: openrouter/free ×2, nemotron, deepseek-v4-flash, glm-4.5-flash)
**Result:** 4/5 succeeded (deepseek-v4-flash failed: HTTP 429)
**Report:** `/home/ichabod/Universal_Agent_Vault/reviews/2026-07-07_TA_Grader_Floating_Overlay_goal-first-mmr.md`

---

## Applied (8 items)

| # | Source | Finding | Resolution |
|---|---|---|---|
| 1 | openrouter/free | Doppler CLI is hard dep; missing CLI blocks key fetch | Added env var fallback (`doppler_secret` name as env var) |
| 2 | zai/glm-4.5-flash | 30s timeout too long for grading | Reduced default to 15s (`request_timeout_sec`) |
| 3 | openrouter/free-2 | Overlay fixed-size, no DPI awareness | DPI awareness via `ctypes.windll.shcore`; auto-size to content, max width config |
| 4 | openrouter/free-2 | Tesseract psm hardcoded | Added `tesseract_psm` to config (default 6) |
| 5 | openrouter/nemotron | No validation for empty OCR / empty model response | Both cases surface specific error messages in the overlay |
| 6 | openrouter/nemotron | No retry on transient failures | Added retry with exponential backoff (1s, 2s) for connection errors and 5xx; no retry on 4xx |
| 7 | openrouter/free | 60s hard timeout not configurable | Added `overlay_timeout_sec` to config (default 60) |
| 8 | (general) | UX gap: no feedback during model call | "Thinking…" placeholder overlay while model call is in progress, replaced with answer on response |

## Skipped (10+ items, "easiest" wins)

| # | Source | Finding | Why skipped |
|---|---|---|---|
| 1 | openrouter/free-2 | PyInstaller + system tray to remove Admin need | Out of scope; "easiest" rule. Admin requirement is acceptable friction. |
| 2 | openrouter/free-2 | Win+Shift+Z re-show last dismissed overlay | Adds state, user said stateless. |
| 3 | openrouter/free-2 | Confidence signal (`Conf: high\|med\|low`) in persona | Adds a line per answer, low value vs. clutter. |
| 4 | openrouter/free-2 | Cache last successful answer for error fallback | Adds state. Per "no fallback" choice. |
| 5 | openrouter/free-2 | Version check / auto-update from ichabod | Over-engineering for a single-user tool. |
| 6 | openrouter/free-2 | Win+Shift+B copy letter to clipboard | User didn't ask. Click-portal workflow is the path. |
| 7 | openrouter/nemotron | Allow OCR region adjustment after drag | Adds interaction complexity. |
| 8 | openrouter/nemotron | Debug mode logging | Not needed for v1. |
| 9 | zai/glm-4.5-flash | Numbered/colored overlays | Visual polish, not functional. |
| 10 | zai/glm-4.5-flash | In-app config validation dialog | Out of scope. |
| 11 | zai/glm-4.5-flash | Subject-aware persona | Out of scope per locked decisions. |
| 12 | zai/glm-4.5-flash | Theme/accessibility options | Out of scope. |

## Net effect on the code

Net: +~70 lines of TA_Grader.py (242 → ~310). All changes are in service of robustness (Doppler fallback, validation, retry) and minimal UX improvement (DPI, auto-size, Thinking state). No new dependencies beyond `requests` and `ctypes` (stdlib).
