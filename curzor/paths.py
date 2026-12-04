"""Where files live, both from source and inside the PyInstaller build."""

from __future__ import annotations

import sys
from pathlib import Path

from curzor.config import default_config_dir

MODEL_FILENAME = "hand_landmarker.task"
MODEL_SHA256 = "fbc2a30080c3c557093b5ddfc334698132eb341044ccee322ccf8bcf3607cde1"
MODEL_SIZE = 7_819_105


def resource_root() -> Path:
    """Folder that contains ``models/``: the PyInstaller bundle dir, or the repo root."""
    bundle = getattr(sys, "_MEIPASS", None)
    if bundle:
        return Path(bundle)
    return Path(__file__).resolve().parents[1]


def model_path() -> Path:
    return resource_root() / "models" / MODEL_FILENAME


def config_dir() -> Path:
    return default_config_dir()


def settings_path() -> Path:
    return config_dir() / "settings.json"


def log_path() -> Path:
    return config_dir() / "curzor.log"


def verify_model(path: Path) -> str | None:
    """Return None if the model file is the pinned one, else a human-readable problem."""
    import hashlib

    if not path.is_file():
        return f"Hand model not found at {path}"
    size = path.stat().st_size
    if size != MODEL_SIZE:
        return f"Hand model has the wrong size ({size} bytes, expected {MODEL_SIZE})"
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    if digest != MODEL_SHA256:
        return f"Hand model checksum mismatch ({digest})"
    return None
