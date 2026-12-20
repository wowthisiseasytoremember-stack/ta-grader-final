# CLAUDE.md — ta-grader

**Last Updated:** 2026-08-01 UTC

## What This Is

Windows desktop floating overlay for answering multiple-choice questions via LLM. Drag-select any screen region (OCR) or copy to clipboard → LLM returns the correct answer → small dismissible overlay appears near cursor.

**Windows only. Runs on the SurfaceBook. Cannot run on ichabod or Mac.**

## How It Works

1. Trigger via hotkey
2. OCR mode: drag-select question region on screen
3. Clipboard mode: copy question text, trigger
4. LLM processes question → returns answer letter
5. Floating Tkinter overlay displays answer near cursor

## LLM Fallback Chain

Gemini Flash Lite → Gemini Flash → Mistral → Yolo (qwen3.8-27b)

## Key Files

| File | Purpose |
|---|---|
| `ta_grader.py` | Main script — persistent Tk GUI + background LLM threads |
| `config.example.json` | Config template (copy to `config.json`, add keys) |
| `keys.cmd` | Windows-only API keyfile, called by `run_ta_grader.bat` (UNTRACKED, gitignored) |
| `run_ta_grader.bat` | Self-elevating launcher; sources `keys.cmd` then runs python |
| `test_extract.py` | OCR extraction tests |
| `test_llm.py` | LLM response tests |

## Setup

```
cp config.example.json config.json
# On Windows: also create keys.cmd next to the script with your API keys (see README.md > Secrets)
# Launch: run_ta_grader.bat  (auto-elevates to admin)
python ta_grader.py
```

## Initiative

`school` family under `personal-dev`. Windows/SurfaceBook only.
