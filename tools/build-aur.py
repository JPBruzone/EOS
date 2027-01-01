#!/usr/bin/env python3
import argparse
import hashlib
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


def terminal_safe(text, multiline=True):
    return "".join(character if (multiline and character in "\n\t") or
                   character.isprintable() else
                   f"\\x{ord(character):02x}" for character in text)


def ensure_reviewed_commit(directory, commit):
    if subprocess.check_output(
        ["git", "rev-parse", "HEAD"], cwd=directory, text=True
    ).strip() != commit or subprocess.run(
        ["git", "diff", "--quiet", "HEAD", "--"], cwd=directory
    ).returncode != 0:
        raise SystemExit("Reviewed commit or tracked files changed; package not installed.")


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
    directory = None
    if args.auto:
        for candidate in sorted(root.glob(package + "-*")):
            if (candidate.is_symlink() or not candidate.is_dir()
                    or not (candidate / ".git").is_dir()
                    or (candidate / ".git").is_symlink()):
                continue
            try:
                remote = subprocess.check_output(
                    ["git", "remote", "get-url", "origin"],
                    cwd=candidate, text=True
                ).strip()
                if remote != f"https://aur.archlinux.org/{package}.git":
                    continue
                status = subprocess.check_output(
                    ["git", "status", "--porcelain"],
                    cwd=candidate, text=True
                )
                local = subprocess.check_output(
                    ["git", "rev-parse", "HEAD"],
                    cwd=candidate, text=True, stderr=subprocess.DEVNULL
                ).strip()
                upstream = subprocess.check_output(
                    ["git", "ls-remote", remote, "HEAD"], text=True
                ).split()[0]
            except (OSError, subprocess.CalledProcessError, IndexError):
                continue
            if not status and local == upstream:
                directory = candidate
                print(f"Reutilizando clon AUR verificado: {directory}", flush=True)
                break
    if directory is None:
        directory = Path(tempfile.mkdtemp(prefix=package + "-", dir=root))
        subprocess.run([
            "git", "clone",
            f"https://aur.archlinux.org/{package}.git",
            str(directory)
        ], check=True)
    try:
        commit = subprocess.check_output(
            ["git", "rev-parse", "--verify", "HEAD"],
            cwd=directory, text=True, stderr=subprocess.DEVNULL
        ).strip()
    except subprocess.CalledProcessError:
        raise SystemExit(
            f"El repositorio AUR de {package} no tiene commits; no se puede "
            "revisar ni instalar. Volvé a ejecutar bash install.sh --choose-apps "
            f"sin seleccionar {args.app}."
        ) from None
    print(f"Review directory: {directory}")
    if args.fetch:
        raise SystemExit(0)

if args.auto:
    files = subprocess.check_output(
        ["git", "ls-files", "-z"], cwd=directory
    ).split(b"\0")
    recipe = directory / "PKGBUILD"
    if b"PKGBUILD" not in files or not recipe.is_file() or recipe.is_symlink():
        raise SystemExit(f"PKGBUILD is not a regular tracked file in {directory}.")
    print(f"\nAUR {package} commit {commit}. Review every tracked file:", flush=True)
    for encoded in sorted(filter(None, files), key=lambda name: name != b"PKGBUILD"):
        name = os.fsdecode(encoded)
        path = directory / name
        print(f"\n--- {terminal_safe(name, multiline=False)} ---", flush=True)
        if path.is_symlink():
            print(f"Symlink to {terminal_safe(os.readlink(path), multiline=False)}; "
                  f"inspect in {directory}.")
            continue
        content = path.read_bytes()
        try:
            text = content.decode("utf-8") if b"\0" not in content else None
        except UnicodeDecodeError:
            text = None
        if text is None:
            if name == "PKGBUILD":
                raise SystemExit(f"Cannot review binary PKGBUILD in {directory}.")
            print(f"Binary file ({len(content)} bytes, SHA256 "
                  f"{hashlib.sha256(content).hexdigest()}); inspect in {directory}.")
        else:
            print(terminal_safe(text), flush=True)
    try:
        reviewed = input(
            f"\nRevisá los archivos en {directory}. Escribí SI para autorizar la "
            "descarga, verificación, compilación e instalación del commit "
            f"{commit} (Enter cancela): "
        ).strip().upper()
    except EOFError:
        reviewed = ""
    if reviewed != "SI":
        print(f"Revisión cancelada. Fuentes conservadas en {directory}. "
              "Volvé a ejecutar el instalador para continuar.", flush=True)
        raise SystemExit(3)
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
    ensure_reviewed_commit(directory, args.reviewed_commit)
    subprocess.run(["makepkg", "--syncdeps", "--cleanbuild"],
                   cwd=directory, check=True)
    ensure_reviewed_commit(directory, args.reviewed_commit)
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
