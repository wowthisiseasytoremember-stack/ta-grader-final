import sys
from unittest.mock import MagicMock

if __name__ == '__main__':
    sys.modules['keyboard'] = MagicMock()
    sys.modules['pytesseract'] = MagicMock()
    sys.modules['PIL'] = MagicMock()
    sys.modules['PIL.ImageGrab'] = MagicMock()
    sys.modules['tkinter'] = MagicMock()
    sys.modules['tkinter.messagebox'] = MagicMock()

    import ta_grader
    import queue

    cfg = ta_grader.load_config()
    client = ta_grader.LLMClient()

    def on_chunk(acc, ep):
        pass # print(f"[{ep}] chunk: {len(acc)}")

    try:
        ta_grader.verify_all_keys(cfg)
        res, ep = client.stream("What is 2+2? A) 3 B) 4 C) 5 D) 6", cfg, on_chunk)
        print(f"SUCCESS with {ep}:", repr(res))
    except Exception as e:
        print("ERROR:", e)

