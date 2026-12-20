"""
TA Grader — Floating Answer-Key Overlay (Windows)
Hotkeys: win+shift+z (OCR region) / win+shift+c (clipboard) / win+shift+v (clear all) / win+shift+x (re-show last)
→ DeepSeek chat completions → floating Tk overlay at cursor, auto-dismisses on focus-out.
"""

import json
import os
import sys
import subprocess
import threading
import tempfile
import re
import time
import queue
from pathlib import Path

import keyboard
import pytesseract
import requests
from PIL import ImageGrab
import tkinter as tk
from tkinter import messagebox

LOG_PATH = Path(tempfile.gettempdir()) / "ta_grader.log"
_active_overlays = []  # tracked for Win+Shift+V clear-all
config = None
root = None  # set in __main__
_session = None  # persistent requests.Session for HTTP keep-alive (set in __main__)


def log(msg):
    try:
        with open(LOG_PATH, "a") as f:
            f.write(f"{time.strftime('%H:%M:%S')} {msg}\n")
    except Exception:
        pass


def enable_dpi_awareness():
    try:
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)  # per-monitor DPI
    except (AttributeError, OSError):
        pass


def init_session():
    """Create a persistent requests.Session for HTTP keep-alive.
    Reuses TCP+TLS connections across calls — saves ~200ms per call vs fresh requests."""
    global _session
    _session = requests.Session()
    # Default pool handles keep-alive. The Session object lives for the life of the process.


# ---------------------------------------------------------------------------
# Default config
# ---------------------------------------------------------------------------
PERSONA = """You are an answer-key assistant for general-education multiple-choice questions: US/world history, English literature, basic math, general science, introductory social science, and similar survey subjects.

Output ONLY valid JSON in this exact format (nothing else, no prose, no thinking):

{"answer": "<letter>) <answer text>"}

Where <letter> is one of A, B, C, D, E and <answer text> is the complete text of the correct option. The JSON must be the entire response. No preamble, no explanation, no trailing text."""


DEFAULT_CONFIG = {
    "primary": {
        "name": "deepseek-direct",
        "url": "https://api.deepseek.com/v1/chat/completions",
        "model": "deepseek-v4-flash",
        "key_env": "DEEPSEEK_API_KEY",
        "timeout_sec": 10,
        "max_retries": 1,
    },
    "fallback": {
        "name": "opencode-zen",
        "url": "https://opencode.ai/zen/go/v1/chat/completions",
        "model": "deepseek-v4-flash",
        "key_env": "OPENCODE_ZEN_API_KEY",
        "timeout_sec": 15,
        "max_retries": 1,
    },
    "system_prompt": PERSONA,
    "doppler_project": "ta-grader",
    "tesseract_path": r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    "tesseract_psm": 6,
    "hotkey_ocr": "win+shift+z",
    "hotkey_clip": "win+shift+c",
    "hotkey_clear": "win+shift+v",
    "hotkey_reshow": "win+shift+x",
    "overlay_timeout_sec": 60,
    "max_overlay_width_px": 620,
    "max_overlay_height_px": 280,
    "overlay_font_size": 18,
    "overlay_anchor": "top-right",
    "max_tokens": 200
}


def load_config():
    if not CONFIG_PATH.exists():
        with open(CONFIG_PATH, "w") as f:
            json.dump(DEFAULT_CONFIG, f, indent=2)
        messagebox.showinfo(
            "Config Created",
            f"Created {CONFIG_PATH}\n\n"
            "Two endpoints configured:\n"
            "  primary:   direct DeepSeek    (env: DEEPSEEK_API_KEY)\n"
            "  fallback:  opencode-zen /go/  (env: OPENCODE_ZEN_API_KEY)\n\n"
            "Hotkeys: Win+Shift+Z (OCR), +C (clipboard), +V (clear), +X (re-show last).\n\n"
            "Set both env vars, or use Doppler project 'ta-grader' with both\n"
            "secrets, then re-run this script.",
        )
        sys.exit(0)
    with open(CONFIG_PATH) as f:
        cfg = json.load(f)
    merged = {**DEFAULT_CONFIG, **cfg}
    tpath = merged.get("tesseract_path", "")
    if tpath and os.path.exists(tpath):
        pytesseract.pytesseract.tesseract_cmd = tpath
    else:
        log(f"tesseract not found at {tpath!r}; OCR hotkey will fail")
    return merged


# ---------------------------------------------------------------------------
# Key delivery: Doppler first, env var fallback
# ---------------------------------------------------------------------------
def get_api_key(key_env, doppler_project=None):
    """Fetch an API key by env var name. Doppler first, then env var.
    Raises RuntimeError if neither works."""
    if not key_env:
        raise RuntimeError("get_api_key called with empty key_env")
    if doppler_project:
        try:
            r = subprocess.run(
                ["doppler", "secrets", "get", "--plain", key_env, "-p", doppler_project],
                capture_output=True, text=True, timeout=10,
            )
            if r.returncode == 0 and r.stdout.strip():
                log(f"key {key_env} loaded from doppler (project={doppler_project})")
                return r.stdout.strip()
            log(f"doppler non-zero exit for {key_env}: {r.stderr.strip()[:200]}")
        except FileNotFoundError:
            log("doppler CLI not on PATH; falling back to env var")
        except subprocess.TimeoutExpired:
            log(f"doppler call for {key_env} timed out; falling back to env var")
        except Exception as e:
            log(f"doppler error for {key_env}: {e}")
    env_key = os.environ.get(key_env)
    if env_key:
        log(f"key {key_env} loaded from env var")
        return env_key
    project_display = f"'{doppler_project}'" if doppler_project else "(not configured)"
    raise RuntimeError(
        f"API key for env var '{key_env}' not found. Either:\n"
        f"  - Set Doppler project {project_display} with secret '{key_env}', or\n"
        f"  - Set env var {key_env}.\n"
        f"See README.md for details."
    )


def verify_all_keys(cfg):
    """Fail-fast: verify every configured endpoint has a reachable key."""
    for slot in ("primary", "fallback"):
        ep = cfg.get(slot)
        if not ep:
            continue
        key_env = ep.get("key_env")
        if not key_env:
            raise RuntimeError(f"endpoint '{slot}' missing 'key_env'")
        get_api_key(key_env, cfg.get("doppler_project"))


# ---------------------------------------------------------------------------
# ---------------------------------------------------------------------------
# Streaming model call — first token in ~500ms, text updates as it arrives
# ---------------------------------------------------------------------------
def _stream_one(text, cfg, endpoint, on_chunk):
    """Stream a single endpoint. Calls on_chunk(accumulated_text, endpoint_name) for each delta.
    Returns the final accumulated text."""
    if _session is None:
        raise RuntimeError("init_session() was not called")
    api_url = endpoint["url"]
    model = endpoint["model"]
    key_env = endpoint.get("key_env")
    timeout = endpoint.get("timeout_sec", 10)
    max_retries = endpoint.get("max_retries", 1)
    if not key_env:
        raise RuntimeError(f"endpoint {endpoint.get('name','?')} missing key_env")
    api_key = get_api_key(key_env, cfg.get("doppler_project"))
    name = endpoint.get("name", api_url)
    payload = {
        "model": model,
        "messages": [
            {"role": "system", "content": cfg["system_prompt"]},
            {"role": "user", "content": text},
        ],
        "stream": True,
        "temperature": 0.2,
        "max_tokens": cfg.get("max_tokens", 200),
        # Force JSON output — the most reliable way to suppress thinking/preamble.
        # The model is told in the persona to output {"answer": "..."} and the
        # endpoint enforces JSON syntax. The `answer` field is the only thing
        # we ever show to the user.
        "response_format": {"type": "json_object"},
        # Disable thinking-mode as a belt-and-suspenders fallback for endpoints
        # that support it. Doesn't matter for the JSON response itself, but
        # reduces latency on the opencode-zen gateway.
        "reasoning_effort": "low",
        "chat_template_kwargs": {"enable_thinking": False},
    }
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {api_key}",
    }
    last_err = "unknown"
    for attempt in range(max_retries + 1):
        accumulated = ""
        try:
            r = _session.post(api_url, json=payload, headers=headers,
                              stream=True, timeout=timeout)
            if r.status_code < 400:
                seen_content = False
                for line in r.iter_lines():
                    if not line:
                        continue
                    line = line.decode("utf-8", errors="replace")
                    if not line.startswith("data: "):
                        continue
                    data = line[6:].strip()
                    if data == "[DONE]":
                        break
                    try:
                        obj = json.loads(data)
                        choices = obj.get("choices") or []
                        if not choices:
                            continue
                        delta = choices[0].get("delta") or {}
                        delta_content = delta.get("content") or ""
                        delta_reasoning = delta.get("reasoning_content") or ""
                        # Only display reasoning if no content has been seen in
                        # this stream. Once content starts, ignore reasoning chunks.
                        # This hides the model's "thinking" trace on mixed-mode
                        # streams (deepseek-v4-flash) and still works on
                        # thinking-only streams (opencode-zen, where content is empty).
                        if delta_content:
                            if not seen_content:
                                # First content chunk — discard any prior
                                # reasoning text so the user sees a clean answer.
                                accumulated = delta_content
                                seen_content = True
                            else:
                                accumulated += delta_content
                            on_chunk(accumulated, name)
                        elif delta_reasoning and not seen_content:
                            # No content seen yet — show reasoning as degraded
                            # fallback (e.g. opencode-zen always emits thinking).
                            accumulated += delta_reasoning
                            on_chunk(accumulated, name)
                    except (json.JSONDecodeError, IndexError, TypeError):
                        pass
                if accumulated:
                    return accumulated
                last_err = "empty response from model"
            elif r.status_code < 500:
                raise RuntimeError(f"API error {r.status_code}: {r.text[:200]}")
            else:
                last_err = f"server error {r.status_code}"
        except requests.exceptions.ConnectionError as e:
            last_err = f"connection error: {str(e)[:120]}"
        except requests.exceptions.Timeout:
            last_err = f"timeout after {timeout}s"
        if attempt < max_retries:
            time.sleep(2 ** attempt)
    raise RuntimeError(f"after {max_retries + 1} attempts: {last_err}")


def query_model_stream(text, cfg, on_chunk):
    """Try primary, then fallback. on_chunk(accumulated, endpoint_name) fires as text arrives.
    Returns (final_text, endpoint_name). Raises only if both fail."""
    endpoints = []
    primary = cfg.get("primary")
    fallback = cfg.get("fallback")
    if primary:
        endpoints.append(primary)
    if fallback:
        endpoints.append(fallback)
    if not endpoints:
        raise RuntimeError("no endpoints configured")
    last_err = None
    for ep in endpoints:
        name = ep.get("name", ep.get("url", "?"))
        try:
            accumulated = _stream_one(text, cfg, ep, on_chunk)
            log(f"endpoint {name} streamed {len(accumulated)} chars")
            return accumulated, name
        except Exception as e:
            log(f"endpoint {name} failed: {e}")
            last_err = e
    raise RuntimeError(f"all endpoints failed: {last_err}")


# ---------------------------------------------------------------------------
# Answer post-processors: extract the answer from the model's full response
# (hides any thinking trace, preamble, or other text the model may produce)
# Two strategies: JSON (primary) and regex (fallback)
# ---------------------------------------------------------------------------
_ANSWER_RE = re.compile(
    r"\b([A-Ea-e])[)\.]\s*([^\n]+?)(?=\n|$|[A-Ea-e][)\.]\s|\Z)",
    re.IGNORECASE,
)

# Matches the value of "answer" in a JSON object. Handles JSON-escaped quotes.
# Requires the closing quote to be present (i.e. the value is complete).
_ANSWER_JSON_RE = re.compile(r'"answer"\s*:\s*"((?:[^"\\]|\\.)*)"', re.DOTALL)


def _extract_answer_json(text):
    """Extract the value of the "answer" key from a JSON response.
    Returns the value or None if no complete JSON value is found yet.
    Designed to work on streaming partial output — returns None until the
    closing quote is seen."""
    if not text:
        return None
    m = _ANSWER_JSON_RE.search(text)
    if m:
        # Unescape JSON: \" -> ", \n -> newline, \\ -> \
        return m.group(1).replace("\\\\", "\x00").replace("\\\"", "\"") \
                       .replace("\\n", "\n").replace("\x00", "\\")
    return None


def _extract_answer(text):
    """Find the first <letter>) <answer text> pattern in the model's response.
    Returns the matched string (e.g. 'B) Treaty of Versailles') or None.
    Fallback for non-JSON output (e.g. fallback endpoint that ignores response_format)."""
    if not text:
        return None
    m = _ANSWER_RE.search(text)
    if m:
        return f"{m.group(1).upper()}) {m.group(2).strip()}"
    return None


def _extract(text):
    """Combined extractor: tries JSON first, falls back to regex.
    This is the function the worker uses on every streaming chunk."""
    return _extract_answer_json(text) or _extract_answer(text)


# ---------------------------------------------------------------------------
# OCR (thread-safe, no tkinter)
# ---------------------------------------------------------------------------
def ocr_region(x, y, w, h, psm=6):
    """OCR a screen region. Tries psm 6 (uniform text block) first; falls back to psm 3
    (fully automatic page segmentation) if the result is empty. Catches the common case
    where a question has unusual layout (form fields, multi-column)."""
    img = ImageGrab.grab(bbox=(x, y, x + w, y + h)).convert("L")
    text = pytesseract.image_to_string(img, config=f"--psm {psm}").strip()
    if not text and psm == 6:
        text = pytesseract.image_to_string(img, config="--psm 3").strip()
        if text:
            log(f"OCR psm 6 returned empty; psm 3 fallback got {len(text)} chars")
    return text


# ---------------------------------------------------------------------------
# Region selection overlay (MUST run on main thread)
# Uniform 30% dim overlay — the screen is dimmed everywhere so the user can
# see what they're selecting. The selection rectangle is a green outline drawn
# ON TOP of the dim layer, so it stands out clearly.
# (A "snipping tool" hole-in-the-middle effect is more elegant but Tk's
# -transparentcolor is unreliable across Windows versions; this is simpler
# and works everywhere.)
# ---------------------------------------------------------------------------
def select_region():
    result = {"box": None}
    sel = tk.Toplevel(root)
    sel.attributes("-fullscreen", True, "-alpha", 0.3, "-topmost", True)
    sel.overrideredirect(True)
    sel.configure(bg="grey")
    sel.title("TA Grader — select region")
    canvas = tk.Canvas(sel, cursor="cross", highlightthickness=0, bg="grey")
    canvas.pack(fill=tk.BOTH, expand=True)
    sw = sel.winfo_screenwidth()
    sh = sel.winfo_screenheight()

    # After 30% toplevel alpha, black rectangles appear as 30% black + 70% screen = quite dim.
    # The selection area (no rectangle, just grey canvas) is 30% grey + 70% screen = dim but visible.
    # So the outside is darker than the inside — a "see-through the dim" effect without
    # requiring per-pixel alpha.
    dim_top = dim_bottom = dim_left = dim_right = None
    outline = None
    cur_x1 = cur_y1 = cur_x2 = cur_y2 = 0

    def redraw(x1, y1, x2, y2):
        nonlocal dim_top, dim_bottom, dim_left, dim_right, outline
        for r in (dim_top, dim_bottom, dim_left, dim_right, outline):
            if r is not None:
                canvas.delete(r)
        # Top, bottom, left, right bands around the selection (the "scrim" — darker than the rest)
        dim_top = canvas.create_rectangle(0, 0, sw, y1, fill="black", outline="")
        dim_bottom = canvas.create_rectangle(0, y2, sw, sh, fill="black", outline="")
        dim_left = canvas.create_rectangle(0, y1, x1, y2, fill="black", outline="")
        dim_right = canvas.create_rectangle(x2, y1, sw, y2, fill="black", outline="")
        # Green outline around the selected area
        outline = canvas.create_rectangle(x1, y1, x2, y2, outline="#00ff00", width=3)

    def on_press(e):
        nonlocal cur_x1, cur_y1, cur_x2, cur_y2
        cur_x1 = cur_x2 = sel.winfo_pointerx()
        cur_y1 = cur_y2 = sel.winfo_pointery()
        redraw(cur_x1, cur_y1, cur_x2, cur_y2)
    def on_drag(e):
        nonlocal cur_x2, cur_y2
        cur_x2 = sel.winfo_pointerx()
        cur_y2 = sel.winfo_pointery()
        x1, x2 = sorted((cur_x1, cur_x2))
        y1, y2 = sorted((cur_y1, cur_y2))
        redraw(x1, y1, x2, y2)
    def on_release(e):
        ex, ey = sel.winfo_pointerx(), sel.winfo_pointery()
        x1, x2 = sorted((cur_x1, ex))
        y1, y2 = sorted((cur_y1, ey))
        sel.destroy()
        result["box"] = (x1, y1, x2 - x1, y2 - y1)
    def on_escape(e):
        sel.destroy()
        result["box"] = None

    canvas.bind("<Button-1>", on_press)
    canvas.bind("<B1-Motion>", on_drag)
    canvas.bind("<ButtonRelease-1>", on_release)
    sel.bind("<Escape>", on_escape)
    sel.focus_force()
    sel.wait_window()
    return result["box"]


# ---------------------------------------------------------------------------
# Floating answer overlay (MUST be created/updated on main thread)
# ---------------------------------------------------------------------------
def _destroy_overlay(overlay):
    try:
        if overlay.winfo_exists():
            overlay.destroy()
    except tk.TclError:
        pass
    if overlay in _active_overlays:
        _active_overlays.remove(overlay)


def _compute_anchor(anchor_x, anchor_y, w, h, cfg):
    """Position the overlay relative to its anchor point, with screen clamping.
    Default: top-right of the dragged box (just outside the top-right corner, to the right)."""
    x = int(anchor_x) + 16
    y = int(anchor_y) - 16 - h  # above the anchor by the overlay height
    # Fallback: if above doesn't fit, place below
    if y < 0:
        y = int(anchor_y) + 16
    sw = root.winfo_screenwidth() if root else 1920
    sh = root.winfo_screenheight() if root else 1080
    if x + w > sw:
        x = max(0, sw - w)
    if y + h > sh:
        y = max(0, sh - h)
    if y < 0:
        y = 0
    return x, y


def show_floating(text, anchor_x, anchor_y, title, cfg, fg="#e0e0e0", bg="#1e1e1e"):
    """Create a floating, scrollable, fixed-max-size panel for the model answer.
    The panel is a tk.Text widget inside a Frame, with a vertical scrollbar that
    only appears when the text overflows. Max width and max height are capped
    by config so the panel never covers the whole screen."""
    overlay = tk.Toplevel(root)
    overlay.overrideredirect(True)
    overlay.attributes("-topmost", True)
    overlay.title(title)
    max_w = cfg.get("max_overlay_width_px", 620)
    max_h = cfg.get("max_overlay_height_px", 200)
    font_size = cfg.get("overlay_font_size", 18)

    # Outer frame gives the panel a visible border
    frame = tk.Frame(overlay, bg=bg, bd=1, relief="solid")
    frame.pack()

    # Inner container holds the text + scrollbar
    inner = tk.Frame(frame, bg=bg)
    inner.pack(fill="both", expand=True, padx=2, pady=2)

    text = tk.Text(
        inner,
        wrap="word",
        bg=bg, fg=fg,
        font=("Segoe UI", font_size, "bold"),
        bd=0, highlightthickness=0,
        padx=10, pady=8,
        cursor="arrow",
        takefocus=0,
        height=3,  # initial visible height in lines; expands up to max_h
        width=30,  # initial visible width in chars
    )
    scroll = tk.Scrollbar(
        inner, orient="vertical", command=text.yview,
        bg=bg, troughcolor=bg, activebackground="#888888",
        width=14, bd=1, relief="ridge",
    )
    text.configure(yscrollcommand=scroll.set)
    text.tag_configure("answer", font=("Segoe UI", font_size, "bold"))
    text.insert("1.0", text, "answer")
    text.configure(state="disabled")  # read-only; updates go through set_floating_text

    text.pack(side="left", fill="both", expand=True)
    scroll.pack(side="right", fill="y")

    overlay.update_idletasks()
    # Size to content but cap to max_w x max_h
    w = min(text.winfo_reqwidth() + 4, max_w)
    h = min(text.winfo_reqheight() + 4, max_h)
    x, y = _compute_anchor(anchor_x, anchor_y, w, h, cfg)
    overlay.geometry(f"{w}x{h}+{x}+{y}")
    overlay.bind("<FocusOut>", lambda e: _destroy_overlay(overlay))
    overlay.after(cfg.get("overlay_timeout_sec", 60) * 1000,
                  lambda: _destroy_overlay(overlay))
    _active_overlays.append(overlay)
    # Expose internals for in-place text updates (streaming)
    overlay.text_widget = text
    overlay.scroll = scroll
    overlay.bg = bg
    overlay.fg = fg
    overlay.font_size = font_size
    overlay.max_w = max_w
    overlay.max_h = max_h
    overlay.anchor_x = anchor_x
    overlay.anchor_y = anchor_y
    return overlay


def set_floating_text(overlay, new_text):
    """Update overlay text in place (no destroy/recreate). Resizes and re-anchors as needed.
    Re-enables the Text widget, replaces the content, and re-disables it."""
    try:
        if not overlay.winfo_exists():
            return
        tw = overlay.text_widget
        tw.configure(state="normal")
        tw.delete("1.0", "end")
        tw.insert("1.0", new_text, "answer")
        tw.configure(state="disabled")
        # Scroll back to the top so the most relevant text is visible
        tw.yview_moveto(0)
        overlay.update_idletasks()
        w = min(tw.winfo_reqwidth() + 4, overlay.max_w)
        h = min(tw.winfo_reqheight() + 4, overlay.max_h)
        x, y = _compute_anchor(
            overlay.anchor_x, overlay.anchor_y, w, h,
            {"max_overlay_width_px": overlay.max_w, "max_overlay_height_px": overlay.max_h},
        )
        overlay.geometry(f"{w}x{h}+{x}+{y}")
    except tk.TclError:
        pass


def update_floating(old_overlay, new_text, anchor_x, anchor_y, title, cfg, **kwargs):
    _destroy_overlay(old_overlay)
    return show_floating(new_text, anchor_x, anchor_y, title, cfg, **kwargs)


def clear_all_overlays():
    for o in list(_active_overlays):
        _destroy_overlay(o)


# ---------------------------------------------------------------------------
# Queue-based event system — keyboard hooks push, main thread consumes
# ---------------------------------------------------------------------------
event_queue = queue.Queue()

# Last-N completed answers, most-recent first. Used by the re-show hotkey.
# Format: list of (text, anchor_x, anchor_y, endpoint_name)
_last_answers = []
_LAST_ANSWERS_MAX = 5


def _set_status(color):
    """Update the status window dot from any thread (schedules on main thread)."""
    try:
        root.after(0, lambda: root.ta_grader_status_dot.set(color))
    except Exception:
        pass


def _record_answer(answer, anchor_x, anchor_y, endpoint_used):
    """Push a successful answer into the re-show buffer."""
    _last_answers.insert(0, (answer, anchor_x, anchor_y, endpoint_used))
    del _last_answers[_LAST_ANSWERS_MAX:]


def on_ocr_hotkey():
    event_queue.put("ocr")


def on_clip_hotkey():
    event_queue.put("clip")


def on_clear_hotkey():
    event_queue.put("clear")


def on_reshow_hotkey():
    event_queue.put("reshow")


def process_events():
    try:
        while True:
            event = event_queue.get_nowait()
            if event == "ocr":
                do_ocr()
            elif event == "clip":
                do_clipboard()
            elif event == "clear":
                clear_all_overlays()
            elif event == "reshow":
                do_reshow()
    except queue.Empty:
        pass
    root.after(100, process_events)


def do_ocr():
    cfg = config
    box = select_region()
    if not box or box[2] < 10 or box[3] < 10:
        return
    x, y, w, h = box
    # Anchor at the TOP-RIGHT corner of the box (not the mouse release point)
    anchor_x, anchor_y = x + w, y
    try:
        text = ocr_region(x, y, w, h, psm=cfg.get("tesseract_psm", 6))
    except Exception as e:
        log(f"ocr error: {e}")
        show_floating(f"OCR error: {e}", anchor_x, anchor_y, "OCR error", cfg, fg="#ff8080")
        return
    if not text or not text.strip():
        show_floating(
            "No text found in region.\n\nTry a larger area, or use the clipboard hotkey (Win+Shift+C).",
            anchor_x, anchor_y, "OCR", cfg, fg="#ffd080",
        )
        return
    placeholder = show_floating("Thinking…", anchor_x, anchor_y, "TA Grader", cfg, fg="#a0c0ff")
    def work():
        def on_chunk(accumulated, endpoint_name):
            # Extract just the answer (JSON parser first, regex fallback).
            # Hide any thinking text, JSON wrapper, or preamble.
            answer = _extract(accumulated)
            if answer:
                root.after(0, lambda a=answer: set_floating_text(placeholder, a))
        try:
            final_raw, endpoint_used = query_model_stream(text, cfg, on_chunk)
            # Parse the final raw response to get the clean answer (not the JSON wrapper)
            final_answer = _extract(final_raw) or final_raw
            log(f"streamed answer ({len(final_answer)} chars) from {endpoint_used}")
            _record_answer(final_answer, anchor_x, anchor_y, endpoint_used)
            _set_status("#40c040")
        except Exception as e:
            log(f"model error: {e}")
            _set_status("#c04040")
            root.after(0, lambda: update_floating(
                placeholder, f"Service unavailable — {e}",
                anchor_x, anchor_y, "Error", cfg, fg="#ff8080",
            ))
    threading.Thread(target=work, daemon=True).start()


def do_clipboard():
    cfg = config
    try:
        text = root.clipboard_get()
    except tk.TclError:
        show_floating("Clipboard is empty.", 200, 200, "TA Grader", cfg, fg="#ffd080")
        return
    if not text or not text.strip():
        show_floating("Clipboard is empty.", 200, 200, "TA Grader", cfg, fg="#ffd080")
        return
    anchor_x, anchor_y = root.winfo_pointerx(), root.winfo_pointery()
    placeholder = show_floating("Thinking…", anchor_x, anchor_y, "TA Grader", cfg, fg="#a0c0ff")
    def work():
        def on_chunk(accumulated, endpoint_name):
            # Extract just the answer (JSON parser first, regex fallback).
            # Hide any thinking text, JSON wrapper, or preamble.
            answer = _extract(accumulated)
            if answer:
                root.after(0, lambda a=answer: set_floating_text(placeholder, a))
        try:
            final_raw, endpoint_used = query_model_stream(text, cfg, on_chunk)
            # Parse the final raw response to get the clean answer (not the JSON wrapper)
            final_answer = _extract(final_raw) or final_raw
            log(f"streamed answer ({len(final_answer)} chars) from {endpoint_used}")
            _record_answer(final_answer, anchor_x, anchor_y, endpoint_used)
            _set_status("#40c040")
        except Exception as e:
            log(f"model error: {e}")
            _set_status("#c04040")
            root.after(0, lambda: update_floating(
                placeholder, f"Service unavailable — {e}",
                anchor_x, anchor_y, "Error", cfg, fg="#ff8080",
            ))
    threading.Thread(target=work, daemon=True).start()


def do_reshow():
    """Re-show the most recent answer. Useful if the user dismissed it accidentally."""
    cfg = config
    if not _last_answers:
        anchor_x, anchor_y = root.winfo_pointerx(), root.winfo_pointery()
        show_floating("(no recent answers)", anchor_x, anchor_y,
                      "TA Grader", cfg, fg="#ffd080")
        return
    answer, anchor_x, anchor_y, endpoint_used = _last_answers[0]
    show_floating(answer, anchor_x, anchor_y, f"re-shown ({endpoint_used})", cfg)
    log(f"re-shown answer ({len(answer)} chars) from {endpoint_used}")


# ---------------------------------------------------------------------------
# Status indicator
# ---------------------------------------------------------------------------
class StatusDot:
    """Small colored dot reflecting the most recent call result."""
    def __init__(self, canvas, x, y, r=5):
        self.canvas = canvas
        self.id = canvas.create_oval(x - r, y - r, x + r, y + r, fill="grey", outline="")
    def set(self, color):
        self.canvas.itemconfig(self.id, fill=color)


# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    enable_dpi_awareness()
    init_session()
    log("=== TA Grader started ===")

    global CONFIG_PATH
    CONFIG_PATH = Path(__file__).parent / "config.json"

    try:
        config = load_config()
    except Exception as e:
        log(f"config error: {e}")
        messagebox.showerror("Error", f"Config error: {e}")
        sys.exit(1)

    try:
        verify_all_keys(config)
    except Exception as e:
        log(f"api key error: {e}")
        messagebox.showerror("API key not found", str(e))
        sys.exit(1)

    root = tk.Tk()
    root.withdraw()

    try:
        keyboard.add_hotkey(config["hotkey_ocr"], on_ocr_hotkey, suppress=True)
        keyboard.add_hotkey(config["hotkey_clip"], on_clip_hotkey, suppress=True)
        keyboard.add_hotkey(config["hotkey_clear"], on_clear_hotkey, suppress=True)
        if config.get("hotkey_reshow"):
            keyboard.add_hotkey(config["hotkey_reshow"], on_reshow_hotkey, suppress=True)
        log(f"hotkeys registered: {config['hotkey_ocr']}, {config['hotkey_clip']}, "
            f"{config['hotkey_clear']}, {config.get('hotkey_reshow', '(none)')}")
    except Exception as e:
        log(f"hotkey error: {e}")
        messagebox.showerror(
            "Hotkey Error",
            f"Failed to register hotkeys:\n{e}\n\nRun as Administrator.",
        )
        sys.exit(1)

    # Status window — small, always-on-top, shows hotkey reminder and connection dot
    status = tk.Toplevel(root)
    status.title("TA Grader")
    status.geometry("270x115+100+100")
    status.attributes("-topmost", True)
    status.resizable(False, False)
    tk.Label(status, text="TA Grader running", font=("Segoe UI", 10, "bold")).pack(pady=(8, 0))
    reshow_line = f"  {config.get('hotkey_reshow','')}  Re-show last\n" if config.get("hotkey_reshow") else ""
    hotkey_text = (
        f"  {config['hotkey_ocr']}  OCR region\n"
        f"  {config['hotkey_clip']}  Send clipboard\n"
        f"  {config['hotkey_clear']}  Clear overlays\n"
        f"{reshow_line}"
    )
    tk.Label(status, text=hotkey_text, font=("Segoe UI", 9), justify=tk.LEFT).pack()
    dot_canvas = tk.Canvas(status, width=20, height=14, highlightthickness=0)
    dot_canvas.pack()
    dot = StatusDot(dot_canvas, 10, 7)
    # Expose the dot to the worker threads so they can update color
    root.ta_grader_status_dot = dot

    status.bind("<Escape>", lambda e: sys.exit(0))
    process_events()
    root.mainloop()
