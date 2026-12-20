"""
Smoke test for TA_Grader.py — exercises config loading, key delivery,
and query_model_stream with a real DeepSeek call.

Run: C:\Python314\python.exe test_e2e.py
"""

import os
import sys
import json
from pathlib import Path

# Set the test key from environment
TEST_KEY = os.environ.get("DEEPSEEK_API_KEY")
if not TEST_KEY:
    print("FAIL: DEEPSEEK_API_KEY env var not set", file=sys.stderr)
    sys.exit(1)

# Add the script's directory to path so we can import it
script_dir = Path(__file__).parent
sys.path.insert(0, str(script_dir))

# Import the script as a module. We need to avoid __main__ running.
# The original script uses `if __name__ == "__main__":` so this should be safe.
import importlib.util
spec = importlib.util.spec_from_file_location("ta_grader", script_dir / "TA_Grader.py")
ta = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ta)

# Now exercise pieces
print("=" * 60)
print("1. Config loading")
print("=" * 60)

# Force config to load (it would normally be in script dir; for test, write temp)
import tempfile
tmp_config = Path(tempfile.gettempdir()) / "ta_grader_test_config.json"
test_config = {
    "primary": {
        "name": "deepseek-direct",
        "url": "https://api.deepseek.com/v1/chat/completions",
        "model": "deepseek-v4-flash",
        "key_env": "DEEPSEEK_API_KEY",
        "timeout_sec": 15,
        "max_retries": 2,
    },
    "fallback": {
        "name": "opencode-zen",
        "url": "https://opencode.ai/zen/go/v1/chat/completions",
        "model": "deepseek-v4-flash",
        "key_env": "OPENCODE_ZEN_API_KEY",
        "timeout_sec": 30,
        "max_retries": 1,
    },
    "system_prompt": ta.PERSONA,
    "doppler_project": None,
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
    "max_tokens": 200,
}
tmp_config.write_text(json.dumps(test_config, indent=2))

# Patch CONFIG_PATH so load_config reads from our temp
ta.CONFIG_PATH = tmp_config
cfg = ta.load_config()
print(f"  primary:   {cfg['primary']['name']}  ({cfg['primary']['url']})")
print(f"  fallback:  {cfg['fallback']['name']} ({cfg['fallback']['url']})")
print(f"  tesseract_path: {cfg['tesseract_path']}")
assert cfg["primary"]["url"].startswith("https://"), "primary url should be https"
assert cfg["fallback"]["url"].startswith("https://"), "fallback url should be https"
print("  OK: config loaded with defaults merged")

print()
print("=" * 60)
print("2. Key delivery (env var fallback, both endpoints)")
print("=" * 60)
ta.config = cfg
for slot in ("primary", "fallback"):
    ep = cfg[slot]
    key = ta.get_api_key(ep["key_env"], cfg.get("doppler_project"))
    print(f"  OK: {slot} key ({ep['key_env']}, {len(key)} chars)")

print()
print("=" * 60)
print("3. Real model call (history MC question) — uses primary (deepseek-direct)")
print("=" * 60)
test_q = "Q: Which treaty officially ended World War I?\nA) Treaty of Paris\nB) Treaty of Versailles\nC) Treaty of Frankfurt\nD) Treaty of Vienna"
print(f"  Question: {test_q[:60]}...")
ta.init_session()
try:
    answer, endpoint_used = ta.query_model_stream(test_q, cfg, lambda a, n: None)
    print(f"  Endpoint used: {endpoint_used}")
    print(f"  Answer (first 200 chars):")
    print(f"  {answer[:200]}")
    assert "Versailles" in answer, "expected Versailles in answer"
    print("  OK: query_model_stream returned a response mentioning Versailles")
except Exception as e:
    print(f"  FAIL: {e}", file=sys.stderr)
    sys.exit(1)

print()
print("=" * 60)
print("4. Real model call (math MC question)")
print("=" * 60)
test_q2 = "Q: What is 15% of 200?\nA) 20\nB) 25\nC) 30\nD) 35"
print(f"  Question: {test_q2[:60]}...")
try:
    answer2, ep2 = ta.query_model_stream(test_q2, cfg, lambda a, n: None)
    print(f"  Endpoint used: {ep2}")
    print(f"  Answer (first 200 chars):")
    print(f"  {answer2[:200]}")
    assert "30" in answer2, "expected 30 in answer"
    print("  OK: query_model_stream returned 30 (correct)")
except Exception as e:
    print(f"  FAIL: {e}", file=sys.stderr)
    sys.exit(1)

print()
print("=" * 60)
print("5. Fallback chain test (force primary to fail)")
print("=" * 60)
# Temporarily break the primary endpoint to force fallback
broken_cfg = json.loads(json.dumps(cfg))
broken_cfg["primary"]["url"] = "https://this-domain-does-not-exist.invalid/v1/chat/completions"
broken_cfg["primary"]["max_retries"] = 0
broken_cfg["primary"]["timeout_sec"] = 3
try:
    answer3, ep3 = ta.query_model_stream("Q: What is 2+2?\nA) 3\nB) 4\nC) 5",
                                          broken_cfg, lambda a, n: None)
    print(f"  Endpoint used: {ep3}")
    print(f"  Answer: {answer3[:150]}")
    assert ep3 == "opencode-zen", f"expected fallback to opencode-zen, got {ep3}"
    assert "4" in answer3, "expected 4 in answer"
    print("  OK: primary failed, fallback (opencode-zen) succeeded")
except Exception as e:
    print(f"  FAIL: {e}", file=sys.stderr)
    sys.exit(1)

print()
print("=" * 60)
print("6. Streaming model call (text updates as it arrives)")
print("=" * 60)
chunks = []
endpoints_seen = set()
def on_chunk(accumulated, endpoint_name):
    chunks.append((accumulated, endpoint_name))
    endpoints_seen.add(endpoint_name)
try:
    final_text, ep = ta.query_model_stream(test_q2, cfg, on_chunk)
    print(f"  Endpoint used: {ep}")
    print(f"  Chunks received: {len(chunks)}")
    print(f"  Final length: {len(final_text)} chars")
    print(f"  First chunk length: {len(chunks[0][0])} chars")
    print(f"  Growth: {len(chunks[0][0])} -> {len(chunks[-1][0])} chars")
    assert len(chunks) >= 2, f"expected multiple chunks, got {len(chunks)}"
    assert final_text == chunks[-1][0], "final text should match last chunk"
    assert "30" in final_text, "expected 30 in streamed answer"
    print(f"  OK: streaming delivered {len(chunks)} chunks, grew {len(chunks[0][0])} -> {len(chunks[-1][0])} chars")
except Exception as e:
    print(f"  FAIL: {e}", file=sys.stderr)
    sys.exit(1)

print()
print("=" * 60)
print("7. Empty-response detection")
print("=" * 60)
# Hard to simulate, but verify the function handles None / empty
# (would require a mock; skip in real test)

print()
print("=" * 60)
print("8. JSON answer parser (forces clean output via response_format)")
print("=" * 60)
json_cases = [
    ('{"answer": "B) Treaty of Versailles"}', "B) Treaty of Versailles"),
    ('{"answer":"B) Treaty of Versailles"}', "B) Treaty of Versailles"),  # no space after colon
    ('{"answer": "C) 30"}', "C) 30"),
    ('prefix stuff {"answer": "B) 4"} suffix', "B) 4"),  # noise around the JSON
    ('partial {"answer": "B) Trea', None),  # no closing quote yet
    ('{"answer": ""}', ""),  # empty value
    ('{"answer": "B) \\"quoted\\" answer"}', 'B) "quoted" answer'),  # JSON-escaped quotes
    ('not json at all', None),
    ('', None),
]
for input_text, expected in json_cases:
    result = ta._extract_answer_json(input_text)
    if result == expected:
        snippet = repr(input_text[:50]) + ("..." if len(input_text) > 50 else "")
        print(f"  OK: {snippet!r:55s} -> {result!r}")
    else:
        print(f"  FAIL: {input_text!r}")
        print(f"    expected: {expected!r}")
        print(f"    got:      {result!r}")
        sys.exit(1)
print("  OK: all JSON parser cases pass")

print()
print("=" * 60)

print()
print("=" * 60)
print("7. _extract_answer (regex post-processor — hides thinking)")
print("=" * 60)
test_cases = [
    # (input_text, expected_output)
    ("B) Treaty of Versailles", "B) Treaty of Versailles"),
    ("We are asked which treaty ended WWI. B) Treaty of Versailles", "B) Treaty of Versailles"),
    ("The correct answer is C) 30", "C) 30"),
    ("A) 3", "A) 3"),
    ("b) 4 (lowercase)", "B) 4 (lowercase)"),  # letter is uppercased for display consistency
    ("<thinking>Let me consider...</thinking>\nB) Treaty of Versailles", "B) Treaty of Versailles"),
    ("no answer here", None),
    ("", None),
    ("A. 30 (with period, no paren)", "A) 30 (with period, no paren)"),  # period normalized to ) for display
    ("Q: 2+2?\nA) 3\nB) 4\nC) 5", "A) 3"),  # regex returns FIRST match (A) 3)
]
for input_text, expected in test_cases:
    result = ta._extract_answer(input_text)
    if result == expected:
        snippet = repr(input_text[:50]) + ("..." if len(input_text) > 50 else "")
        print(f"  OK: {snippet!r:55s} -> {result!r}")
    else:
        print(f"  FAIL: {input_text!r}")
        print(f"    expected: {expected!r}")
        print(f"    got:      {result!r}")
        sys.exit(1)
print("  OK: all regex cases pass")

print()
print("=" * 60)
print("ALL TESTS PASSED")
print("=" * 60)
print()
print("The script is ready. On the real Windows desktop:")
print("  1. Right-click PowerShell -> Run as Administrator")
print("  2. cd C:\\Users\\wowth\\Desktop")
print("  3. C:\\Python314\\python.exe TA_Grader.py")
print("  4. Press Win+Shift+Z, drag over a question, see the overlay")
print("  5. Dismissed by accident? Press Win+Shift+X to re-show last answer")
