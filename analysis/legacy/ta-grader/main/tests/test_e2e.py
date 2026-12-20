r"""
Smoke test for TA_Grader.py (class-based v2 rewrite).

Exercises: config loading (flat endpoints format), key delivery,
extract_answer (JSON + streaming-partial + regex fallback), a real
streaming model call, and the endpoint fallback chain.

Run:  set GEMINI_FLASH_KEY_2=...   (and optionally DEEPSEEK_API_KEY / OPENROUTER_API_KEY)
      python test_e2e.py
"""

import os
import sys
import json
import copy
import tempfile
from pathlib import Path

script_dir = Path(__file__).parent
sys.path.insert(0, str(script_dir.parent))

# Mock Windows/GUI dependencies so the module imports headless
from unittest.mock import MagicMock
mock_tk = MagicMock()
mock_tk.BOTH = "both"
mock_tk.LEFT = "left"
mock_tk.TclError = Exception
sys.modules["tkinter"] = mock_tk
sys.modules["tkinter.messagebox"] = MagicMock()
sys.modules["keyboard"] = MagicMock()
sys.modules["pytesseract"] = MagicMock()
sys.modules["PIL"] = MagicMock()
sys.modules["PIL.ImageGrab"] = MagicMock()

import importlib.util
spec = importlib.util.spec_from_file_location("ta_grader", script_dir.parent / "ta_grader.py")
ta = importlib.util.module_from_spec(spec)
spec.loader.exec_module(ta)

failures = 0

def check(label, got, expected):
    global failures
    if got == expected:
        print(f"  OK: {label:60s} -> {got!r}")
    else:
        failures += 1
        print(f"  FAIL: {label}")
        print(f"    expected: {expected!r}")
        print(f"    got:      {got!r}")

def run_tests():
    global failures
    TEST_KEY = os.environ.get("GEMINI_FLASH_KEY_2")
    if not TEST_KEY:
        print("FAIL: GEMINI_FLASH_KEY_2 env var not set", file=sys.stderr)
        sys.exit(1)

    print("=" * 60)
    print("1. Config loading (flat endpoints format)")
    print("=" * 60)

    test_config = {
        "endpoints": [
            {
                "name": "gemini-flash-lite",
                "url": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
                "model": "gemini-2.5-flash-lite",
                "key_env": ["GEMINI_FLASH_KEY_2", "GEMINI_API_KEY"],
                "timeout_sec": 15,
                "max_retries": 1,
            },
            {
                "name": "gemini-flash",
                "url": "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions",
                "model": "gemini-2.5-flash",
                "key_env": ["GEMINI_FLASH_KEY_2", "GEMINI_API_KEY"],
                "timeout_sec": 30,
                "max_retries": 1,
            },
            {
                "name": "deepseek-direct",
                "url": "https://api.deepseek.com/chat/completions",
                "model": "deepseek-chat",
                "key_env": ["DEEPSEEK_API_KEY"],
                "timeout_sec": 30,
                "max_retries": 1,
            },
            {
                "name": "openrouter-free",
                "url": "https://openrouter.ai/api/v1/chat/completions",
                "model": "openrouter/free",
                "key_env": ["OPENROUTER_API_KEY"],
                "timeout_sec": 30,
                "max_retries": 1,
            },
        ],
        "doppler_project": "",
        "max_tokens": 200,
    }
    tmp_config = Path(tempfile.gettempdir()) / "ta_grader_test_config.json"
    tmp_config.write_text(json.dumps(test_config, indent=2))

    ta.CONFIG_PATH = tmp_config
    cfg = ta.load_config()
    names = [ep["name"] for ep in cfg["endpoints"]]
    print(f"  endpoints: {names}")
    for ep in cfg["endpoints"]:
        assert ep["url"].startswith("https://"), f"{ep['name']} url should be https"
    check("flat endpoints loaded", names, ["gemini-flash-lite", "gemini-flash", "deepseek-direct", "openrouter-free"])

    print()
    print("=" * 60)
    print("2. Config auto-migration (old primary/fallback -> endpoints)")
    print("=" * 60)
    old_config = {
        "primary": {"name": "p1", "url": "https://example.com/v1/chat/completions",
                    "model": "m1", "key_env": "GEMINI_FLASH_KEY_2"},
        "fallback": [{"name": "f1", "url": "https://example.org/v1/chat/completions",
                      "model": "m2", "key_env": "DEEPSEEK_API_KEY"}],
        "doppler_project": "",
    }
    old_path = Path(tempfile.gettempdir()) / "ta_grader_test_old_config.json"
    old_path.write_text(json.dumps(old_config, indent=2))
    ta.CONFIG_PATH = old_path
    migrated = ta.load_config()
    mig_names = [ep["name"] for ep in migrated["endpoints"]]
    check("migration flattens primary+fallback", mig_names, ["p1", "f1"])
    # restore good config
    ta.CONFIG_PATH = tmp_config
    cfg = ta.load_config()

    print()
    print("=" * 60)
    print("3. Key delivery (env var, per-endpoint resolution)")
    print("=" * 60)
    key = ta.endpoint_api_key(cfg, cfg["endpoints"][0])
    print(f"  OK: gemini-flash-lite key resolved ({len(key) if key else 0} chars)")
    assert key, "expected a key for gemini-flash-lite"
    ta.verify_all_keys(cfg)
    working = [ep["name"] for ep in cfg["endpoints"] if ep.get("_verified_key")]
    print(f"  OK: verify_all_keys passed; endpoints with keys: {working}")

    print()
    print("=" * 60)
    print("4. extract_answer — JSON, streaming-partial, regex fallback")
    print("=" * 60)
    cases = [
        ('{"answer": "B) Treaty of Versailles"}', "B) Treaty of Versailles"),
        ('{"answer":"B) Treaty of Versailles"}', "B) Treaty of Versailles"),
        ('{"answer": "C) 30"}', "C) 30"),
        ('prefix stuff {"answer": "B) 4"} suffix', "B) 4"),
        ('partial {"answer": "B) Trea', "B) Trea"),
        ('{"answer": ""}', None),
        ('{"answer": "B) \\"quoted\\" answer"}', 'B) "quoted" answer'),
        ("```json\n{\"answer\": \"D) fenced\"}\n```", "D) fenced"),
        ('not json at all', None),
        ('', None),
        ("B) Treaty of Versailles", "B) Treaty of Versailles"),
        ("The correct answer is C) 30", "C) 30"),
        ("b) 4 (lowercase)", "B) 4 (lowercase)"),
        ("<thinking>Let me consider...</thinking>\nB) Treaty of Versailles", "B) Treaty of Versailles"),
        ("no answer here", None),
        ("A. 30 (with period, no paren)", "A) 30 (with period, no paren)"),
        ("Q: 2+2?\nA) 3\nB) 4\nC) 5", "A) 3"),
    ]
    for input_text, expected in cases:
        snippet = repr(input_text[:50]) + ("..." if len(input_text) > 50 else "")
        check(snippet, ta.extract_answer(input_text), expected)

    print()
    print("=" * 60)
    print("5. Real streaming call (history MC question)")
    print("=" * 60)
    test_q = ("Q: Which treaty officially ended World War I?\n"
              "A) Treaty of Paris\nB) Treaty of Versailles\n"
              "C) Treaty of Frankfurt\nD) Treaty of Vienna")
    chunks = []
    def on_chunk(accumulated, endpoint_name):
        chunks.append(accumulated)
    llm = ta.LLMClient()
    try:
        raw, ep_used = llm.stream(test_q, cfg, on_chunk)
        answer = ta.extract_answer(raw)
        print(f"  Endpoint used: {ep_used}")
        print(f"  Chunks: {len(chunks)}, final: {len(raw)} chars")
        print(f"  Answer: {answer}")
        assert answer and "Versailles" in answer, f"expected Versailles, got {answer!r}"
        assert not chunks or raw == chunks[-1], "final text should match last chunk"
        print("  OK: streaming call returned Versailles")
    except Exception as e:
        failures += 1
        print(f"  FAIL: {e}", file=sys.stderr)

    print()
    print("=" * 60)
    print("6. Fallback chain (primary endpoint broken)")
    print("=" * 60)
    broken = copy.deepcopy(cfg)
    broken["endpoints"][0]["url"] = "https://this-domain-does-not-exist.invalid/v1/chat/completions"
    broken["endpoints"][0]["max_retries"] = 0
    for ep in broken["endpoints"]:
        ep.pop("_verified_key", None)
    try:
        raw3, ep3 = ta.LLMClient().stream("Q: What is 2+2?\nA) 3\nB) 4\nC) 5", broken, lambda a, n: None)
        ans3 = ta.extract_answer(raw3)
        print(f"  Endpoint used: {ep3}")
        print(f"  Answer: {ans3}")
        assert ep3 != "gemini-flash-lite", f"expected fallback, got {ep3}"
        assert ans3 and "4" in ans3, f"expected 4, got {ans3!r}"
        print(f"  OK: primary failed, fallback ({ep3}) succeeded")
    except Exception as e:
        # Acceptable if the only configured fallback keys are missing
        if "no API keys" in str(e) or "working API keys" in str(e):
            print(f"  SKIP: no fallback keys configured ({e})")
        else:
            failures += 1
            print(f"  FAIL: {e}", file=sys.stderr)

    print()
    print("=" * 60)
    if failures:
        print(f"{failures} TEST(S) FAILED")
        sys.exit(1)
    print("ALL TESTS PASSED")
    print("=" * 60)

if __name__ == "__main__":
    run_tests()
