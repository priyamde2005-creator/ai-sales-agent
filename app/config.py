import os, json
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

def env(name, default=""):
    return os.environ.get(name, default).strip()

def knowledge():
    # Read on every call so product changes apply without a restart.
    return json.loads(Path(env("KB_PATH", str(ROOT / "data" / "knowledge.json"))).read_text())
