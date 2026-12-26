#!/usr/bin/env python3
"""Install EOS desktop files with backups."""

import argparse
import os
from pathlib import Path
import shutil
import subprocess
import tempfile

parser = argparse.ArgumentParser()
parser.add_argument("--apply", action="store_true",
                    help="Install files into the current home directory")
from eos_profiles import OPTIONAL, resolve_profile
selection = parser.add_mutually_exclusive_group()
selection.add_argument("--apps", nargs="+", choices=OPTIONAL)
selection.add_argument("--choose-apps", action="store_true")
parser.add_argument("--aur-package-dir", type=Path,
                    help="Directory with reviewed, locally built AUR packages")
args = parser.parse_args()

project = Path(__file__).resolve().parent.parent
home = Path.home().resolve()
selected, profile_packages = resolve_profile(project, args.apps, args.choose_apps)
print("Optional apps:", ", ".join(sorted(selected)) or "none")

modules = {
    "desktop/sway": ".config/sway",
    "desktop/scripts": ".local/lib/eos",
    "desktop/foot": ".config/foot",
    "desktop/fuzzel": ".config/fuzzel",
    "apps/yazi": ".config/yazi",
    "apps/btop/config": ".config/btop",
    "apps/vlc/config": ".config/vlc",
    "assets/wallpapers": ".local/share/eos/wallpapers",
    "assets/cursors": ".icons",
}

# Optional app configurations
for app in ("spotifast", "youtfast", "zapfast"):
    if app in selected:
        modules[f"apps/{app}/config"] = f".config/{app}"

# Neovim configuration
if "neovim" in selected:
    modules["apps/neovim/config"] = ".config/nvim"

files = []
for source, destination in modules.items():
    directory = project / source
    if not directory.is_dir():
        raise SystemExit(f"Missing module: {source}")

    for path in directory.rglob("*"):
        if (path.name in ("packages.txt", "review-keys.txt")
                or ".bak-" in path.name):
            continue
        if path.is_file() or path.is_symlink():
            target = home / destination / path.relative_to(directory)
            if not target.parent.resolve().is_relative_to(home):
                raise SystemExit(f"Unsafe destination: {target}")
            if target.is_dir() and not target.is_symlink():
                raise SystemExit(f"Directory conflict: {target}")
            files.append((path, target))

if not args.apply:
    for _, target in files:
        print(f"Would install: {target}")
    print(f"\nPreview only. {len(files)} files planned.")
    raise SystemExit(0)

aur_names = {
    "brave": "brave-origin-bin",
    "spotifast": "spotifast-bin",
    "youtfast": "youtfast",
    "zapfast": "zapfast-bin",
}

aur_packages = {aur_names[name] for name in selected if name in aur_names}
aur_archives = []

for package in sorted(aur_packages):
    installed = subprocess.run(
        ["pacman", "-Q", package],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    ).returncode == 0

    if installed:
        continue

    if args.aur_package_dir is None or not args.aur_package_dir.is_dir():
        raise SystemExit(f"Missing {package}. Provide --aur-package-dir.")

    matches = []
    for archive in args.aur_package_dir.glob("*.pkg.tar.*"):
        if archive.name.endswith(".sig"):
            continue
        result = subprocess.run(
            ["pacman", "-Qpq", str(archive)],
            capture_output=True, text=True,
        )
        if result.returncode == 0 and result.stdout.strip() == package:
            matches.append(archive.resolve())

    if len(matches) != 1:
        raise SystemExit(f"Expected one package for {package}, found {len(matches)}.")

    aur_archives.append(matches[0])

if os.geteuid() == 0:
    raise SystemExit("Run as your regular user.")

packages = set(profile_packages)
for manifest in (
    project / "desktop/sway/packages.txt",
    project / "desktop/foot/packages.txt",
    project / "desktop/fuzzel/packages.txt",
    project / "apps/yazi/packages.txt",
):
    packages.update(manifest.read_text().splitlines())


# Install repository packages and the local EOS package.
packages.add("eos-settings-tui")
official = packages - {"eos-settings-tui"} - aur_packages

installed = subprocess.run(
    ["pacman", "-Q", "eos-settings-tui"],
    stdout=subprocess.DEVNULL,
    stderr=subprocess.DEVNULL,
).returncode == 0

if not installed:
    official.add("base-devel")

print("Pacman will update the system and install required packages.")
if input("Continue? [y/N] ").strip().lower() != "y":
    raise SystemExit("Installation cancelled.")

# Configure repositories before the full system update.
subprocess.run(
    ["python3", str(project / "hardware/setup-repos.py"), "--apply"],
    check=True,
)

# Check CPU compatibility before modifying packages.
subprocess.run(
    ["python3", str(project / "hardware/detect-cpu.py"), "--check-repos"],
    check=True,
)

subprocess.run(
    ["sudo", "pacman", "-Syu", "--needed", *sorted(official)],
    check=True,
)

if not installed:
    package_dir = project / "packaging/settings-tui"
    listing = subprocess.check_output(
        ["makepkg", "--packagelist"], cwd=package_dir, text=True
    )
    candidates = [
        Path(line) for line in listing.splitlines()
        if Path(line).name.startswith("eos-settings-tui-")
        and "-debug-" not in Path(line).name
    ]
    if len(candidates) != 1:
        raise SystemExit("Cannot identify the EOS package.")

    package = candidates[0]
    if not package.is_absolute():
        package = package_dir / package

    if not package.is_file():
        subprocess.run(
            ["makepkg", "--syncdeps"], cwd=package_dir, check=True
        )

    subprocess.run(["sudo", "pacman", "-U", str(package)], check=True)

if aur_archives:
    subprocess.run(
        ["sudo", "pacman", "-U", *map(str, aur_archives)],
        check=True,
    )

result = subprocess.run(["pacman", "-Q", *sorted(packages)],
                        capture_output=True, text=True)
if result.returncode:
    raise SystemExit(
        "Missing packages. Install dependencies before applying.\n"
        + result.stderr
    )

backup_root = home / ".local/state/eos/backups"
backup_root.mkdir(parents=True, exist_ok=True)
backup = Path(tempfile.mkdtemp(prefix="desktop-", dir=backup_root))
print(f"Backup directory: {backup}", flush=True)

for source, target in files:
    relative = target.relative_to(home)

    if target.exists() or target.is_symlink():
        saved = backup / relative
        saved.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(target, saved, follow_symlinks=False)

    target.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory(dir=target.parent) as temporary:
        staged = Path(temporary) / target.name
        if (
            source.name == "settings.json"
            and source.parent.parent.name in ("spotifast", "youtfast", "zapfast")
            and not source.is_symlink()
        ):
            from eos_settings import merge_settings
            merge_settings(source, target, staged)
        elif source.is_symlink():
            staged.symlink_to(os.readlink(source))
        elif source.suffix in (".py", ".sh", ".ini", ".toml", ".conf") or \
                source.name in ("config", "keybindings", "vlcrc"):
            text = source.read_text().replace("@EOS_HOME@", str(home))
            staged.write_text(text)
            staged.chmod(source.stat().st_mode & 0o777)
        else:
            shutil.copy2(source, staged)

        os.replace(staged, target)

    print(f"Installed: {target}")

print(f"\nDesktop files installed. Backup: {backup}")
