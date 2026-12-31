#!/usr/bin/env python3
import argparse
import os
from pathlib import Path
import shutil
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
parser.add_argument("--auto", action="store_true",
                    help="Fetch, review, verify, build and install interactively")
parser.add_argument("--directory", type=Path)
parser.add_argument("--reviewed-commit")
args = parser.parse_args()

package = packages[args.app]

if os.geteuid() == 0:
    raise SystemExit("Run as your regular user.")

if sum((args.fetch, args.build, args.auto)) > 1:
    raise SystemExit("Choose fetch, build or auto.")

if args.fetch or args.auto:
    root = Path.home() / ".cache/eos/aur"
    root.mkdir(parents=True, exist_ok=True)
    directory = Path(tempfile.mkdtemp(prefix=package + "-", dir=root))
    subprocess.run([
        "git", "clone",
        f"https://aur.archlinux.org/{package}.git",
        str(directory)
    ], check=True)
    print(f"Review directory: {directory}")
    if args.fetch:
        raise SystemExit(0)

if args.auto:
    commit = subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=directory, text=True
    ).strip()
    files = subprocess.check_output(
        ["git", "ls-files", "-z"], cwd=directory
    ).split(b"\0")
    print(f"\nAUR {package} commit {commit}. Review every tracked file:", flush=True)
    for encoded in filter(None, files):
        name = os.fsdecode(encoded)
        path = directory / name
        print(f"\n--- {name} ---", flush=True)
        if path.is_symlink():
            print(f"Symlink to {os.readlink(path)}; inspect in {directory}.")
            continue
        content = path.read_bytes()
        if b"\0" in content:
            print(f"Binary file ({len(content)} bytes); inspect in {directory}.")
        else:
            print(content.decode("utf-8", errors="replace"), flush=True)
    reviewed = input(
        f"Inspect {directory} and type the entire reviewed commit to authorize "
        "source download, build and installation (Enter cancels): "
    ).strip()
    if reviewed != commit:
        raise SystemExit(f"Review not confirmed. Sources kept at {directory}.")
    args.directory = directory
    args.reviewed_commit = commit
    args.build = True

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

    subprocess.run(["makepkg", "--verifysource"], cwd=directory, check=True)
    subprocess.run(["makepkg", "--syncdeps", "--cleanbuild"],
                   cwd=directory, check=True)
    if args.auto:
        artifacts = subprocess.check_output(
            ["makepkg", "--packagelist"], cwd=directory, text=True
        ).splitlines()
        built = [
            candidate for path in artifacts
            if "-debug-" not in Path(path).name
            for candidate in [(Path(path) if Path(path).is_absolute()
                               else directory / path)]
            if candidate.is_file()
        ]
        names = [subprocess.check_output(
            ["pacman", "-Qp", "--", str(path)], text=True
        ).split()[0] for path in built]
        if names != [package]:
            raise SystemExit(
                f"Unexpected built packages {names}, expected {package}. "
                f"Inspect {directory} before installing."
            )
        subprocess.run(["sudo", "pacman", "-U", "--", *map(str, built)], check=True)
        shutil.rmtree(directory)  # Only the fresh EOS clone created in this run.
        print(f"Installed reviewed AUR package: {package}")
    else:
        print(f"Build completed: {directory}")
    raise SystemExit(0)

print(f"App: {args.app}")
print(f"AUR package: {package}")
print("Plan only. No downloads or changes.")
