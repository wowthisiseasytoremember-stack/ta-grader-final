# AGENTS.md — TA Grader

**Last updated:** 2026-07-07 19:55 UTC
**Project root:** `~/Projects/ta-grader/`
**Source of truth:** ichabod. Running copy: `C:\Users\wowth\Desktop\TA_Grader.py` on surfacebook.

## Quick Start (Read This First)

| What | Where |
|------|-------|
| **Architecture & invariants** | `ARCHITECTURE.md` |
| **Delivery roadmap (phases)** | `ROADMAP.md` |
| **User-facing install + usage** | `README.md` |
| **E2E diagnostic** | `tests/test_e2e.py` |
| **Plan & design notes** | `PLAN.md` |
| **Multi-model review (MMR) triage** | `MMR_REVIEW.md` |
| **Changelog** | `CHANGELOG.md` |

**Current context:** v2.11 working. JSON-constrained output (`response_format: {"type": "json_object"}`) — model is structurally unable to produce thinking/preamble. New parser (`_extract_answer_json`) strips the JSON wrapper so the user sees only the answer text. Hotkey map: `Win+Shift+Z` (region, primary), `Win+Shift+C` (clipboard), `Win+Shift+V` (clear), `Win+Shift+X` (re-show last). Region picker: uniform 30% dim overlay with green selection outline (no more fully-black-screen bug). `Run_TA_Grader.bat` hardcodes both API keys inline because elevated processes don't inherit `HKCU\Environment`. All 8+ E2E tests pass on surfacebook. Phase 4 (live grading) ongoing.

## What this project is

A Windows-side overlay tool. Press a hotkey, drag a box over a multiple-choice question on screen, see the model-suggested answer appear in a floating panel at the top-right of the box, click into a separate web grading portal to record correct/incorrect. The tool does not store grades; the portal does. No server, no fallback proxy, no project dir on the model side.

## Tech stack

- **Python 3.10+** with `tkinter` (region select + floating panel), `keyboard` (global hotkeys), `pytesseract` (OCR), `PIL.ImageGrab` (screen capture), `requests` (HTTPS + SSE streaming)
- **Tesseract 5.x** at `C:\Program Files\Tesseract-OCR\tesseract.exe` (Windows installer)
- **Model**: OpenAI-compatible chat completions with SSE streaming
- **Key delivery**: Doppler CLI (preferred) → env var fallback
- **Version control**: git, on ichabod. Remote: `git@github.com:wowthisiseasytoremember-stack/ta-grader.git`

## Key paths

| Path | Purpose |
|---|---|
| `TA_Grader.py` | The tool. Source of truth on ichabod, running copy on surfacebook |
| `TA_Grader.original.py` | 242-line original from 2026-07-06, kept for diff |
| `config.example.json` | Reference config (every field documented) |
| `config.json` | User-local, auto-created on first run, in `.gitignore` |
| `tests/test_e2e.py` | Re-runnable diagnostic (copy to surfacebook, run via `run_test.bat`) |
| `PLAN.md` | Architecture, decisions, risks |
| `ARCHITECTURE.md` | System invariants and failure modes |
| `ROADMAP.md` | Phased delivery |

## Commands

| What | How |
|---|---|
| Run on surfacebook | Right-click `Run_TA_Grader.bat` → "Run as Administrator" |
| Run E2E diagnostic | `set DEEPSEEK_API_KEY=... && set OPENCODE_ZEN_API_KEY=... && C:\Python314\python.exe C:\Users\wowth\Desktop\test_e2e.py` |
| Sync to surfacebook | `scp ~/Projects/ta-grader/TA_Grader.py surfacebook:C:/Users/wowth/Desktop/TA_Grader.py` |
| Push to remote | `cd ~/Projects/ta-grader && git push origin main` |
| Run MMR on a new plan | `python3 mmr.py --mode goal-first --artifact-path PLAN.md --artifact-title "..."` (script in `~/Universal_Agent_Vault/scripts/`) |

## North-star docs

- `PLAN.md` — the v2.0 design and the user's "easiest" constraints that drove most decisions
- `MMR_REVIEW.md` — multi-model review triage (8 applied, 12 deferred per "easiest" rule)
- `CHANGELOG.md` — v1.0 → v3.0 history

## Hot reload

To update the running tool, edit `TA_Grader.py` on ichabod, commit, scp to surfacebook. Restart the tool (Esc on the status window). No migration step.

## Why this is simple on purpose

The original design (popup, no streaming, single provider, hardcoded key) was too slow and too brittle for batch grading. v2.x trades a small amount of complexity (streaming, fallback chain) for the user's actual goal: see the answer fast, click into the portal, repeat. Everything else is in service of that loop.
