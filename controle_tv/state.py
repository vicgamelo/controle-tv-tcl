"""Estado persistido em JSON (pareamento, apps conhecidos, última TV usada)."""
import json
import os
import threading
from pathlib import Path


def state_dir():
    return Path(os.environ.get("CONTROLE_TV_HOME") or Path.home() / ".controle-tv")


class State:
    def __init__(self, path):
        self.path = Path(path)
        self.lock = threading.Lock()
        try:
            self.data = json.loads(self.path.read_text())
        except (OSError, ValueError):
            self.data = {}

    def get(self, key, default=None):
        return self.data.get(key, default)

    def set(self, key, value):
        with self.lock:
            if self.data.get(key) == value:
                return
            self.data[key] = value
            self.path.parent.mkdir(parents=True, exist_ok=True)
            tmp = self.path.with_suffix(".tmp")
            tmp.write_text(json.dumps(self.data, ensure_ascii=False, indent=2))
            tmp.replace(self.path)
