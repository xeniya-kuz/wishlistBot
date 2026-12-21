"""Читает .env (KEY=VALUE) в os.environ — для локального запуска."""
import os
from pathlib import Path


def load_env(path: str | None = None) -> None:
    file = Path(path) if path else Path(__file__).resolve().parent.parent / ".env"
    if not file.exists():
        return
    for line in file.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, _, value = line.partition("=")
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))
