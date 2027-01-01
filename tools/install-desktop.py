#!/usr/bin/env python3
"""Install EOS desktop files with backups."""

import argparse
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

parser = argparse.ArgumentParser()
parser.add_argument("--apply", action="store_true",
                    help="Install files into the current home directory")
parser.add_argument("--preview", action="store_true", help="Show plan without changes")
from eos_profiles import OPTIONAL, checked_packages, read_packages, resolve_profile
selection = parser.add_mutually_exclusive_group()
selection.add_argument("--apps", nargs="+", choices=OPTIONAL)
selection.add_argument("--choose-apps", action="store_true")
parser.add_argument("--aur-package-dir", type=Path,
                    help="Directory with reviewed, locally built AUR packages")
args = parser.parse_args()
if args.preview and args.apply:
    parser.error("--preview and --apply cannot be combined")

stage = "preflight"


def installation_error(error_type, error, traceback):
    if issubclass(error_type, (subprocess.CalledProcessError, OSError)):
        print(f"EOS failed during {stage}: {error}", file=sys.stderr)
        print("Review the installation log and retry bash install.sh --choose-apps. "
              "Completed stages are safe to rerun.", file=sys.stderr)
        return
    sys.__excepthook__(error_type, error, traceback)


sys.excepthook = installation_error

project = Path(__file__).resolve().parent.parent
home = Path.home().resolve()
try:
    selected, profile_packages = resolve_profile(project, args.apps, args.choose_apps)
    profile_targets = checked_packages(profile_packages, "profile")
except ValueError as error:
    raise SystemExit(str(error)) from None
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

if "brave" in selected:
    files.append((
        project / "apps/brave/config/preferences-fragment.json",
        home / ".config/BraveSoftware/Brave-Browser/Default/Preferences"
    ))

aur_names = {
    "brave": "brave-origin-bin",
    "spotifast": "spotifast-bin",
    "youtfast": "youtfast",
    "zapfast": "zapfast-bin",
}

if not args.apply:
    print(f"Optional apps: {', '.join(sorted(selected)) or 'none'}")
    print("Pacman packages (profile):", ", ".join(profile_targets))
    print("AUR packages requiring explicit review:",
          ", ".join(aur_names[app] for app in sorted(selected)
                    if app in aur_names) or "none")
    tier = subprocess.run(
        ["python3", str(project / "hardware/detect-cpu.py")],
        capture_output=True, text=True
    )
    if tier.returncode == 0:
        data = json.loads(tier.stdout)
        print("CachyOS CPU tier:", data["tier"])
        print("Pacman Architecture:", " ".join(data["architectures"]))
    else:
        print("CPU detection unavailable:", tier.stderr.strip())
    print("Would validate network/space, repositories and bootloader; update Pacman; "
          "install CachyOS kernel, greeter, Plymouth and services.")
    for _, target in files:
        print(f"Would install: {target}")
    print(f"\nPreview only. {len(files)} files planned.")
    raise SystemExit(0)

aur_packages = {aur_names[name] for name in selected if name in aur_names}
aur_archives = []
aur_missing = []

for package in sorted(aur_packages):
    installed = subprocess.run(
        ["pacman", "-Q", package],
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    ).returncode == 0

    if installed:
        continue

    if args.aur_package_dir is None:
        aur_missing.append(next(name for name, value in aur_names.items()
                                if value == package))
        continue
    if not args.aur_package_dir.is_dir():
        raise SystemExit(f"AUR package directory not found: {args.aur_package_dir}")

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

recipe = (project / "packaging/settings-tui/PKGBUILD").read_text()
pkgver = re.search(r"(?m)^pkgver=([^\s]+)$", recipe)
pkgrel = re.search(r"(?m)^pkgrel=([^\s]+)$", recipe)
if not pkgver or not pkgrel:
    raise SystemExit("Invalid EOS Settings TUI PKGBUILD version.")
required_version = f"{pkgver.group(1)}-{pkgrel.group(1)}"
installed_version = subprocess.run(
    ["pacman", "-Q", "eos-settings-tui"], capture_output=True, text=True
)
installed = (installed_version.returncode == 0 and
             subprocess.check_output(
                 ["vercmp", installed_version.stdout.split()[-1],
                  required_version], text=True
             ).strip() in ("0", "1"))

from preflight import check
try:
    check(set(aur_missing), home, build_settings=not installed)
except RuntimeError as error:
    raise SystemExit(f"EOS preflight: {error}") from None

packages = set(profile_packages)
for manifest in (
    project / "desktop/sway/packages.txt",
    project / "desktop/foot/packages.txt",
    project / "desktop/fuzzel/packages.txt",
    project / "apps/yazi/packages.txt",
):
    try:
        packages.update(read_packages(manifest))
    except ValueError as error:
        raise SystemExit(str(error)) from None


# Install repository packages and the local EOS package.
packages.add("eos-settings-tui")
official = packages - {"eos-settings-tui"} - aur_packages
official.update({"greetd", "cage", "gtk3", "python-gobject", "plymouth",
                 "zram-generator", "swaylock", "bluez",
                 "pipewire-pulse", "ttf-jetbrains-mono-nerd",
                 "xdg-utils", "polkit-gnome"})
if any(app in selected for app in ("brave", "spotifast", "youtfast", "zapfast")):
    official.add("xorg-xwayland")
if "brave" in selected:
    official.update({"xdg-desktop-portal-wlr", "xdg-desktop-portal-gtk"})

if not installed or aur_missing:
    official.add("base-devel")

try:
    official_targets = checked_packages(official, "official")
    all_targets = checked_packages(packages, "verification")
except ValueError as error:
    raise SystemExit(str(error)) from None

print("Pacman will update the system and install required packages.")
if input("Continue? [y/N] ").strip().lower() != "y":
    raise SystemExit("Installation cancelled.")

stage = "administrator permissions"
subprocess.run(["sudo", "-v"], check=True)
# Configure repositories before the full system update.
stage = "bootloader preflight"
subprocess.run(
    ["python3", str(project / "hardware/setup-boot.py")], check=True
)
stage = "CachyOS repository setup"
subprocess.run(
    ["python3", str(project / "hardware/setup-repos.py"), "--apply"],
    check=True,
)

# Check CPU compatibility before modifying packages.
stage = "CPU and pacman architecture validation"
subprocess.run(
    ["python3", str(project / "hardware/detect-cpu.py"), "--check-repos"],
    check=True,
)

stage = "system update and official packages"
subprocess.run(
    ["sudo", "pacman", "-Syu", "--needed", *official_targets],
    check=True,
)

stage = "user audio services"
subprocess.run(
    ["systemctl", "--user", "enable", "pipewire.socket",
     "pipewire-pulse.socket", "wireplumber.service"], check=True
)
stage = "CachyOS kernel installation"
dkms = any(name.endswith("-dkms") for name in subprocess.check_output(
    ["pacman", "-Qq"], text=True
).splitlines())
kernel = ["linux-cachyos"]
if dkms:
    kernel.append("linux-cachyos-headers")
subprocess.run(
    ["sudo", "pacman", "-S", "--needed",
     *checked_packages(kernel, "kernel")], check=True
)
stage = "greeter, Plymouth and power configuration"
subprocess.run(
    ["python3", str(project / "hardware/setup-system.py")], check=True
)
stage = "bootloader configuration"
subprocess.run(
    ["python3", str(project / "hardware/setup-boot.py"), "--apply"], check=True
)

if not installed:
    stage = "local EOS Settings TUI package"
    subprocess.run(
        ["python3", str(project / "tools/build-settings.py")], check=True
    )

if aur_archives:
    stage = "pre-reviewed AUR package installation"
    subprocess.run(
        ["sudo", "pacman", "-U", *map(str, aur_archives)],
        check=True,
    )

for app in aur_missing:
    stage = f"AUR review and build ({app})"
    review = subprocess.run(
        ["python3", str(project / "tools/build-aur.py"), app, "--auto"],
    )
    if review.returncode == 3:
        raise SystemExit(
            f"Instalación pausada durante la revisión de {app}. "
            "Volvé a ejecutar bash install.sh --choose-apps; los paquetes "
            "ya instalados se omiten y deberás confirmar los pendientes."
        )
    review.check_returncode()

stage = "package verification"
result = subprocess.run(["pacman", "-Q", *all_targets],
                        capture_output=True, text=True)
if result.returncode:
    raise SystemExit(
        "Missing packages. Install dependencies before applying.\n"
        + result.stderr
    )

backup_root = home / ".local/state/eos/backups"
backup = None

stage = "desktop file installation"
if "brave" in selected:
    for process in Path("/proc").iterdir():
        if not process.name.isdigit():
            continue
        try:
            if process.stat().st_uid == os.getuid() and Path(
                os.readlink(process / "exe")
            ).name in ("brave", "brave-origin", "brave-origin-bin", "brave-browser"):
                raise SystemExit("Close Brave Origin before applying its Preferences; "
                                 "rerun EOS to avoid concurrent profile writes.")
        except OSError:
            continue
for source, target in files:
    relative = target.relative_to(home)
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
        elif source.name == "preferences-fragment.json" and "brave" in selected:
            from eos_settings import merge_settings
            merge_settings(source, target, staged, nested=True)
        elif source.is_symlink():
            staged.symlink_to(os.readlink(source))
        elif source.suffix in (".py", ".sh", ".ini", ".toml", ".conf") or \
                source.name in ("config", "keybindings", "vlcrc"):
            text = source.read_text().replace("@EOS_HOME@", str(home))
            staged.write_text(text)
            staged.chmod(source.stat().st_mode & 0o777)
        else:
            shutil.copy2(source, staged)

        if target.is_symlink() and staged.is_symlink() and \
                os.readlink(target) == os.readlink(staged):
            continue
        if target.is_file() and staged.is_file() and not target.is_symlink() and \
                not staged.is_symlink() and target.read_bytes() == staged.read_bytes() \
                and target.stat().st_mode & 0o777 == staged.stat().st_mode & 0o777:
            continue
        if target.exists() or target.is_symlink():
            if backup is None:
                backup_root.mkdir(parents=True, exist_ok=True)
                backup = Path(tempfile.mkdtemp(prefix="desktop-", dir=backup_root))
                print(f"Backup directory: {backup}", flush=True)
            saved = backup / relative
            saved.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(target, saved, follow_symlinks=False)
        os.replace(staged, target)

    print(f"Installed: {target}")

print(f"\nDesktop files installed. Backup: {backup or 'none needed'}")
print("EOS installed. Reboot to select the CachyOS kernel; original Arch kernel remains available.")
