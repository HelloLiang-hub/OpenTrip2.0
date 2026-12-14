"""Authenticated encryption for editable credentials; key is a separate mount."""
import json
import os
from pathlib import Path
import tempfile
from cryptography.fernet import Fernet
from .store import DATA

OVERRIDES = DATA / "settings.enc"

def cipher():
    return Fernet(Path(os.environ["OPENTRIP_SETTINGS_KEY_FILE"]).read_bytes().strip())

def load():
    if not OVERRIDES.exists():
        return {}
    return json.loads(cipher().decrypt(OVERRIDES.read_bytes()))

def save(values):
    sealed = cipher().encrypt(json.dumps(values,ensure_ascii=False).encode())
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=DATA,delete=False) as out:
            temp = Path(out.name)
            out.write(sealed)
            out.flush()
            os.fsync(out.fileno())
        temp.replace(OVERRIDES)
    finally:
        if temp:
            temp.unlink(missing_ok=True)
