#!/usr/bin/env python3
"""Render desktop configurations for the current user."""
from pathlib import Path
import tempfile

project = Path(__file__).resolve().parent.parent
output = Path(tempfile.mkdtemp(prefix=".eos-preview-", dir=project))
home = str(Path.home())

modules = {
    "desktop/sway": ".config/sway",
    "desktop/scripts": ".local/lib/eos",
    "desktop/foot": ".config/foot",
    "desktop/fuzzel": ".config/fuzzel",
    "apps/yazi": ".config/yazi",
}

for source, destination in modules.items():
    target = output / "home" / destination
    target.mkdir(parents=True, exist_ok=True)
    for path in (project / source).iterdir():
        if not path.is_file() or path.name == "packages.txt":
            continue
        text = path.read_text().replace("@EOS_HOME@", home)
        result = target / path.name
        result.write_text(text)
        result.chmod(path.stat().st_mode & 0o777)

print(f"Desktop preview created at: {output}")

# EOS preview assets
import shutil

preview_home = output / "home"
wallpapers = preview_home / ".local/share/eos/wallpapers"
wallpapers.mkdir(parents=True, exist_ok=True)

shutil.copy2(
    project / "assets/wallpapers/eos_ascii_small.png",
    wallpapers / "eos_ascii_small.png",
)

cursors = preview_home / ".icons"
cursors.mkdir(parents=True, exist_ok=True)
shutil.copytree(
    project / "assets/cursors/EOS-Tiny",
    cursors / "EOS-Tiny",
    symlinks=True,
)

print("Wallpaper and cursor included in preview.")
