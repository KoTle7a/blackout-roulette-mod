"""Shared configuration for the desktop launcher and the command-line worker."""

import json
import os
import sys
import tempfile
from pathlib import Path

FROZEN = bool(getattr(sys, "frozen", False))
ROOT_DIR = Path(sys.executable).parent if FROZEN else Path(__file__).resolve().parents[1]
DATA_DIR = Path(getattr(sys, "_MEIPASS", ROOT_DIR))
TEMPLATE = DATA_DIR / "config.example.json"


def _merge(defaults: dict, values: dict) -> dict:
    if not isinstance(values, dict):
        raise ValueError("Expected a JSON object in config.json")
    for key, value in values.items():
        if isinstance(defaults.get(key), dict):
            _merge(defaults[key], value)
        else:
            defaults[key] = value
    return defaults


def read_config(path: Path) -> dict:
    """Keep unknown options and 'auto' paths when updating an older config."""
    defaults = json.loads(TEMPLATE.read_text(encoding="utf-8"))
    if path.is_file():
        version = defaults["version"]
        _merge(defaults, json.loads(path.read_text(encoding="utf-8-sig")))
        defaults["version"] = version
    return defaults


def write_config(path: Path, cfg: dict) -> None:
    text = json.dumps(cfg, indent=2, ensure_ascii=False) + "\n"
    stream = tempfile.NamedTemporaryFile(
        dir=path.parent, prefix=".config-", mode="w", encoding="utf-8", delete=False
    )
    temp = Path(stream.name)
    try:
        with stream:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        temp.replace(path)
    finally:
        temp.unlink(missing_ok=True)
