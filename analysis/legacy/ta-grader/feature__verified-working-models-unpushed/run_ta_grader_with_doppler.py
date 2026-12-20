"""Launch TA Grader with its API secret injected from Doppler."""

from __future__ import annotations

import os
import sys
import json
import subprocess
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path


ROOT = Path(__file__).resolve().parent
SECRET_NAME = "OPENCODEGOTAGRADER"
DOPPLER_PROJECT = "[workstation]"
DOPPLER_CONFIG = "dev"
DOPPLER_API = "https://api.doppler.com/v3/configs/config/secret"


def fetch_secret() -> str:
    """Fetch the configured secret from Doppler without writing it to disk."""
    token = os.environ.get("DOPPLER_TOKEN", "").strip()
    if not token:
        raise RuntimeError("DOPPLER_TOKEN is not set in this environment.")

    query = urllib.parse.urlencode({
        "project": DOPPLER_PROJECT,
        "config": DOPPLER_CONFIG,
        "name": SECRET_NAME,
    })
    request = urllib.request.Request(
        f"{DOPPLER_API}?{query}",
        headers={"Authorization": f"Bearer {token}", "Accept": "application/json"},
    )
    try:
        with urllib.request.urlopen(request, timeout=15) as response:
            result = json.load(response)
    except urllib.error.HTTPError as exc:
        raise RuntimeError(f"Doppler rejected the secret lookup (HTTP {exc.code}).") from None
    except (urllib.error.URLError, TimeoutError) as exc:
        raise RuntimeError(f"Could not reach Doppler: {exc.reason if isinstance(exc, urllib.error.URLError) else 'request timed out'}.") from None
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise RuntimeError("Doppler returned an invalid response.") from None

    secret_data = result.get("value")
    secret = secret_data.get("raw") if isinstance(secret_data, dict) else None
    if not result.get("success") or result.get("name") != SECRET_NAME or not isinstance(secret, str) or not secret:
        raise RuntimeError(f"Doppler did not return a value for {SECRET_NAME}.")
    return secret


def main() -> int:
    try:
        secret = fetch_secret()
    except RuntimeError as exc:
        print(str(exc), file=sys.stderr)
        return 1

    env = os.environ.copy()
    env[SECRET_NAME] = secret
    return subprocess.call([sys.executable, str(ROOT / "ta_grader.py")], cwd=ROOT, env=env)


if __name__ == "__main__":
    raise SystemExit(main())
