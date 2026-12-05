"""Configure the independent reader monitor on this machine. Requires only Python 3."""
import getpass
import hashlib
import os
from pathlib import Path
import sys
import tempfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "backend"))
from app.core.passwords import password_hash


def configure(name, password):
    if not 1 <= len(name) <= 80 or not 10 <= len(password) <= 128:
        raise ValueError("Use a name of 1–80 characters and a password of 10–128 characters.")
    path = ROOT / ".reader-local" / "app.env"
    path.parent.mkdir(exist_ok=True)
    key = "MONITOR_CREDENTIAL="
    lines = path.read_text(encoding="utf-8-sig").splitlines() if path.exists() else []
    lines = [line for line in lines if not line.strip().startswith(key)]
    lines.append(key + hashlib.sha256(name.encode()).hexdigest() + ":" + password_hash(password))
    with tempfile.NamedTemporaryFile(mode="w", dir=path.parent, encoding="utf-8", delete=False) as f:
        f.write("\n".join(lines) + "\n")
    os.replace(f.name, path)


if __name__ == "__main__":
    configure(input("Monitor username: ").strip(), getpass.getpass("Monitor password: "))
    print("Monitor login saved locally. Start or restart the reader to apply.")
