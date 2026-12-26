"""Merge EOS preferences while preserving other local settings."""
import json
from pathlib import Path

def merge_settings(source: Path, target: Path, staged: Path):
    if target.is_symlink():
        raise ValueError(f"Refusing settings symlink: {target}")

    preferences = json.loads(source.read_text())
    existing = json.loads(target.read_text()) if target.exists() else {}

    if not isinstance(preferences, dict) or not isinstance(existing, dict):
        raise ValueError("Settings must be JSON objects.")

    existing.update(preferences)
    staged.write_text(json.dumps(existing, indent=2, ensure_ascii=False) + chr(10))
    staged.chmod(target.stat().st_mode & 0o777 if target.exists() else 0o600)
