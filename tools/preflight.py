"""Read-only installation requirements and free-space checks."""
import os
from pathlib import Path
import shutil
import socket

GIB = 1024**3
BUILD_GIB = {"brave": 12, "spotifast": 3, "youtfast": 2, "zapfast": 2}


def existing_parent(path):
    path = Path(path)
    while not path.exists():
        path = path.parent
    return path


def check(selected, home, build_settings=False):
    for command in ("sudo", "pacman", "pacman-conf", "git", "makepkg",
                    "curl", "gpg", "python3"):
        if not shutil.which(command):
            raise RuntimeError(f"Missing {command}. Install it on Arch before running EOS.")
    hosts = ["mirror.cachyos.org"]
    if any(app in BUILD_GIB for app in selected):
        hosts.append("aur.archlinux.org")
    if build_settings:
        hosts.append("index.crates.io")
    for host in hosts:
        try:
            with socket.create_connection((host, 443), timeout=5):
                pass
        except OSError as error:
            raise RuntimeError(f"No access to {host}: {error}") from error

    # Requirements per filesystem: package update, EOS files and AUR build
    # directories may all share the same partition.
    required = {}
    locations = {
        "system /": (Path("/"), 4 * GIB),
        "Settings TUI source build": (home / ".cache/eos/settings-build",
                                      6 * GIB if build_settings else 0),
        "AUR build cache": (home / ".cache/eos/aur",
                            sum(BUILD_GIB.get(app, 0) for app in selected) * GIB),
        "makepkg temporary files": (os.getenv("TMPDIR", "/tmp"), 2 * GIB
                                    if any(app in BUILD_GIB for app in selected) else 0),
    }
    for label, (path, size) in locations.items():
        if not size:
            continue
        parent = existing_parent(path)
        device = parent.stat().st_dev
        previous = required.get(device, (0, [], parent))
        required[device] = (previous[0] + size, previous[1] + [label], parent)
    for size, labels, path in required.values():
        free = shutil.disk_usage(path).free
        if free < size:
            raise RuntimeError(
                f"Insufficient space on {path}: {free // GIB} GiB free, "
                f"at least {size // GIB} GiB estimated for {', '.join(labels)}. "
                "Free space or choose fewer apps, then rerun EOS."
            )
