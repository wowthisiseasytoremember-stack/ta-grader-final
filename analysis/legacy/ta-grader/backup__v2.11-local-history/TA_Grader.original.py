"""
TA Grader OCR Tool — Windows
Hotkeys: win+shift+x (OCR region) / win+shift+c (clipboard) → WSL opencode → answer popup
"""

import json, os, sys, subprocess, threading, tempfile, re, time, queue
from pathlib import Path

import keyboard
import pytesseract
from PIL import ImageGrab
import tkinter as tk
from tkinter import messagebox

LOG_PATH = Path(tempfile.gettempdir()) / "ta_grader.log"

def log(msg):
    try:
        with open(LOG_PATH, "a") as f:
            f.write(f"{time.strftime('%H:%M:%S')} {msg}\n")
    except Exception:
        pass

# ---------------------------------------------------------------------------
# Config
# ---------------------------------------------------------------------------
CONFIG_PATH = Path(__file__).parent / "config.json"
DEFAULT_CONFIG = {
    "wsl_distro": "Ubuntu",
    "project_dir": "~/ta-grader",
    "tesseract_path": r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    "hotkey_ocr": "win+shift+x",
    "hotkey_clip": "win+shift+c",
}

def load_config():
    if not CONFIG_PATH.exists():
        with open(CONFIG_PATH, "w") as f:
            json.dump(DEFAULT_CONFIG, f, indent=2)
        messagebox.showinfo("Config Created", f"Created {CONFIG_PATH}\nEdit and restart.")
        sys.exit(0)
    with open(CONFIG_PATH) as f:
        cfg = json.load(f)
    tpath = cfg.get("tesseract_path", "")
    if os.path.exists(tpath):
        pytesseract.pytesseract.tesseract_cmd = tpath
    else:
        log(f"tesseract not found at {tpath}")
    return cfg

# ---------------------------------------------------------------------------
# WSL opencode runner (thread-safe, no tkinter)
# ---------------------------------------------------------------------------
def query_opencode(text, cfg):
    tag = str(int(time.time() * 1000))
    tmp_win = Path(tempfile.gettempdir()) / f"ocr_q_{tag}.txt"
    tmp_win.write_text(text, encoding="utf-8")

    drive = tmp_win.drive[0].lower()
    rel = str(tmp_win.relative_to(tmp_win.anchor)).replace("\\", "/")
    wsl_path = Path(f"/mnt/{drive}") / rel

    cmd = [
        "wsl", "-d", cfg["wsl_distro"], "bash", "-c",
        f'cd {cfg["project_dir"]} && opencode run "$(cat {wsl_path})"'
    ]
    log(f"running: {' '.join(cmd)}")
    try:
        result = subprocess.run(cmd, capture_output=True, text=True, timeout=300)
        output = result.stdout + result.stderr
    except subprocess.TimeoutExpired:
        output = "[Timed out after 5 minutes]"
    except Exception as e:
        output = f"[Error: {e}]"

    try:
        tmp_win.unlink()
    except OSError:
        pass

    return clean_ansi(output.strip())

def clean_ansi(s):
    s = re.sub(r"\x1B\[[0-9;]*[a-zA-Z]", "", s)
    s = re.sub(r"\x1B\][0-9;]*\x07", "", s)
    s = re.sub(r"\x1B\][0-9;]*\x1B\\", "", s)
    s = re.sub(r"[^\S\n]+", " ", s)
    return s.strip()

# ---------------------------------------------------------------------------
# OCR (thread-safe, no tkinter)
# ---------------------------------------------------------------------------
def ocr_region(x, y, w, h):
    img = ImageGrab.grab(bbox=(x, y, x + w, y + h)).convert("L")
    return pytesseract.image_to_string(img, config="--psm 6").strip()

# ---------------------------------------------------------------------------
# Region selection overlay (MUST run on main thread)
# ---------------------------------------------------------------------------
def select_region():
    result = {"box": None}
    root = tk.Tk()
    root.attributes("-fullscreen", True, "-alpha", 0.3, "-topmost", True)
    root.configure(bg="grey")

    canvas = tk.Canvas(root, cursor="cross", highlightthickness=0, bg="grey")
    canvas.pack(fill=tk.BOTH, expand=True)

    start_x = start_y = None
    rect_id = None

    def on_press(e):
        nonlocal start_x, start_y
        start_x, start_y = root.winfo_pointerx(), root.winfo_pointery()
        nonlocal rect_id
        if rect_id:
            canvas.delete(rect_id)
        rect_id = canvas.create_rectangle(start_x, start_y, start_x, start_y,
                                           outline="#00ff00", width=3)

    def on_drag(e):
        if rect_id:
            cx, cy = root.winfo_pointerx(), root.winfo_pointery()
            canvas.coords(rect_id, start_x, start_y, cx, cy)

    def on_release(e):
        ex, ey = root.winfo_pointerx(), root.winfo_pointery()
        x1, x2 = sorted((start_x, ex))
        y1, y2 = sorted((start_y, ey))
        root.destroy()
        result["box"] = (x1, y1, x2 - x1, y2 - y1)

    canvas.bind("<Button-1>", on_press)
    canvas.bind("<B1-Motion>", on_drag)
    canvas.bind("<ButtonRelease-1>", on_release)
    root.bind("<Escape>", lambda e: (root.destroy(), result.update(box=None)))
    root.mainloop()
    return result["box"]

# ---------------------------------------------------------------------------
# Answer popup (MUST run on main thread)
# ---------------------------------------------------------------------------
def show_answer(answer, title="TA Grader"):
    if len(answer) > 5000:
        answer = answer[:5000] + "\n\n...[truncated]"
    messagebox.showinfo(title, answer)

# ---------------------------------------------------------------------------
# Queue-based event system — keyboard hooks push, main thread consumes
# ---------------------------------------------------------------------------
event_queue = queue.Queue()
config = None

def on_ocr_hotkey():
    event_queue.put("ocr")

def on_clip_hotkey():
    event_queue.put("clip")

def process_events():
    try:
        while True:
            event = event_queue.get_nowait()
            if event == "ocr":
                do_ocr()
            elif event == "clip":
                do_clipboard()
    except queue.Empty:
        pass
    root.after(100, process_events)

def do_ocr():
    cfg = config
    box = select_region()
    if not box or box[2] < 10 or box[3] < 10:
        return
    text = ocr_region(*box)
    if not text:
        show_answer("No text found in region", "OCR")
        return
    def work():
        answer = query_opencode(text, cfg)
        root.after(0, show_answer, answer, "TA Grader")
    threading.Thread(target=work, daemon=True).start()

def do_clipboard():
    cfg = config
    try:
        text = root.clipboard_get()
    except tk.TclError:
        show_answer("Clipboard is empty", "TA Grader")
        return
    if not text.strip():
        show_answer("Clipboard is empty", "TA Grader")
        return
    def work():
        answer = query_opencode(text, cfg)
        root.after(0, show_answer, answer, "TA Grader")
    threading.Thread(target=work, daemon=True).start()

# ---------------------------------------------------------------------------
# Main
# ---------------------------------------------------------------------------
if __name__ == "__main__":
    log("=== TA Grader started ===")

    try:
        config = load_config()
    except Exception as e:
        log(f"config error: {e}")
        messagebox.showerror("Error", f"Config error: {e}")
        sys.exit(1)

    root = tk.Tk()
    root.withdraw()

    try:
        keyboard.add_hotkey(config["hotkey_ocr"], on_ocr_hotkey, suppress=True)
        keyboard.add_hotkey(config["hotkey_clip"], on_clip_hotkey, suppress=True)
        log(f"hotkeys registered: {config['hotkey_ocr']}, {config['hotkey_clip']}")
    except Exception as e:
        log(f"hotkey error: {e}")
        messagebox.showerror("Hotkey Error",
            f"Failed to register hotkeys:\n{e}\n\nRun as Administrator.")
        sys.exit(1)

    # Status window — small always-on-top so user knows it's alive
    status = tk.Toplevel(root)
    status.title("TA Grader")
    status.geometry("220x70+100+100")
    status.attributes("-topmost", True)
    status.resizable(False, False)
    tk.Label(status, text="TA Grader running", font=("Segoe UI", 10, "bold")).pack(pady=(8, 0))
    tk.Label(status, text=f"  {config['hotkey_ocr']}  OCR region\n  {config['hotkey_clip']}  Send clipboard",
             font=("Segoe UI", 9), justify=tk.LEFT).pack()
    tk.Label(status, text="(right-click tray icon to exit)", font=("Segoe UI", 7), fg="gray").pack()

    # Close via Escape on status window
    status.bind("<Escape>", lambda e: sys.exit(0))

    process_events()
    root.mainloop()
