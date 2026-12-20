import json
import os
import urllib.request
import urllib.error
from pathlib import Path

# Load .env file manually
env_path = Path(__file__).parent / ".env"
if env_path.exists():
    for line in env_path.read_text(encoding="utf-8").splitlines():
        if "=" in line and not line.strip().startswith("#"):
            k, v = line.strip().split("=", 1)
            os.environ[k.strip()] = v.strip().strip("\"'")

# Load config
config_path = Path(__file__).parent / "config.json"
cfg = json.loads(config_path.read_text(encoding="utf-8"))

def test_endpoint(ep):
    name = ep.get("name")
    url = ep.get("url")
    model = ep.get("model")
    
    # Get key
    key_envs = ep.get("key_env", [])
    if isinstance(key_envs, str):
        key_envs = [key_envs]
    
    key = None
    for k in key_envs:
        if k in os.environ:
            key = os.environ[k]
            break
            
    if not key:
        print(f"❌ {name}: No API key found in env vars {key_envs}")
        return
        
    print(f"Testing {name} (model: {model})...")
    
    payload = {
        "model": model,
        "messages": [{"role": "user", "content": "hello"}],
        "max_tokens": 1
    }
    
    headers = {
        "Content-Type": "application/json",
        "Authorization": f"Bearer {key}"
    }
    
    # Gemini uses x-goog-api-key instead of Bearer usually, but openAI compatibility endpoint uses Bearer.
    # Wait, the config uses url "https://generativelanguage.googleapis.com/v1beta/openai/chat/completions"
    # This OpenAI-compatible endpoint accepts Authorization: Bearer <key>.
    
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers=headers
    )
    
    try:
        with urllib.request.urlopen(req, timeout=10) as response:
            status = response.getcode()
            print(f"✅ {name}: SUCCESS (HTTP {status})")
    except urllib.error.HTTPError as e:
        body = e.read().decode('utf-8')
        print(f"❌ {name}: FAILED (HTTP {e.code}) - {body}")
    except Exception as e:
        print(f"❌ {name}: ERROR - {e}")

print("--- Testing All Endpoints ---")
for ep in cfg.get("endpoints", []):
    test_endpoint(ep)
