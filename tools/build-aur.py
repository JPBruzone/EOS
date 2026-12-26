#!/usr/bin/env python3
import argparse
import os
from pathlib import Path
import subprocess
import tempfile

packages = {
    "brave": "brave-origin-bin",
    "spotifast": "spotifast-bin",
    "youtfast": "youtfast",
    "zapfast": "zapfast-bin",
}

parser = argparse.ArgumentParser()
parser.add_argument("app", choices=packages)
parser.add_argument("--fetch", action="store_true")
parser.add_argument("--build", action="store_true")
parser.add_argument("--directory", type=Path)
parser.add_argument("--reviewed-commit")
args = parser.parse_args()

package = packages[args.app]

if os.geteuid() == 0:
    raise SystemExit("Run as your regular user.")

if args.fetch and args.build:
    raise SystemExit("Choose fetch or build.")

if args.fetch:
    root = Path.home() / ".cache/eos/aur"
    root.mkdir(parents=True, exist_ok=True)
    directory = Path(tempfile.mkdtemp(prefix=package + "-", dir=root))
    subprocess.run([
        "git", "clone",
        f"https://aur.archlinux.org/{package}.git",
        str(directory)
    ], check=True)
    print(f"Review directory: {directory}")
    raise SystemExit(0)

if args.build:
    if not args.directory or not args.reviewed_commit:
        raise SystemExit("Provide --directory and --reviewed-commit.")

    directory = args.directory.resolve()

    commit = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=directory, text=True
    ).strip()

    remote = subprocess.check_output(
        ["git", "remote", "get-url", "origin"],
        cwd=directory, text=True
    ).strip()

    if remote != f"https://aur.archlinux.org/{package}.git":
        raise SystemExit("Unexpected repository.")

    if commit != args.reviewed_commit:
        raise SystemExit("Commit does not match reviewed commit.")

    status = subprocess.check_output(
        ["git", "status", "--porcelain"],
        cwd=directory, text=True
    )
    if status:
        raise SystemExit("Repository contains local changes.")

    subprocess.run(["makepkg", "--syncdeps"], cwd=directory, check=True)
    print(f"Build completed: {directory}")
    raise SystemExit(0)

print(f"App: {args.app}")
print(f"AUR package: {package}")
print("Plan only. No downloads or changes.")
