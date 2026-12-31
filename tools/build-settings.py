#!/usr/bin/env python3
"""Build EOS Settings TUI from this checkout, not from a cached binary."""
from pathlib import Path
import shutil
import subprocess
import tempfile


def build(project, home):
    source = project / "third_party/settings-tui"
    recipe = project / "packaging/settings-tui/PKGBUILD"
    if not source.is_dir() or not recipe.is_file():
        raise RuntimeError("EOS Settings TUI source or PKGBUILD missing.")
    cache = home / ".cache/eos/settings-build"
    cache.mkdir(parents=True, exist_ok=True)
    root = Path(tempfile.mkdtemp(prefix="source-", dir=cache))
    package_dir = root / "packaging/settings-tui"
    package_dir.mkdir(parents=True)
    shutil.copy2(recipe, package_dir / "PKGBUILD")
    shutil.copytree(source, root / "third_party/settings-tui",
                    ignore=shutil.ignore_patterns("target", ".git"))
    try:
        subprocess.run(["makepkg", "--syncdeps", "--cleanbuild"],
                       cwd=package_dir, check=True)
        archives = subprocess.check_output(
            ["makepkg", "--packagelist"], cwd=package_dir, text=True
        ).splitlines()
        packages = [
            candidate for path in archives
            if "-debug-" not in Path(path).name
            for candidate in [(Path(path) if Path(path).is_absolute()
                               else package_dir / path)]
            if candidate.is_file()
        ]
        if len(packages) != 1:
            raise RuntimeError(f"Expected one built EOS package, got {packages}.")
        name = subprocess.check_output(
            ["pacman", "-Qp", "--", str(packages[0])], text=True
        ).split()[0]
        if name != "eos-settings-tui":
            raise RuntimeError(f"Unexpected package name: {name}")
        subprocess.run(["sudo", "pacman", "-U", "--", str(packages[0])],
                       check=True)
    except (RuntimeError, subprocess.CalledProcessError):
        print(f"Build failed; inspect EOS-only files at {root}", flush=True)
        raise
    shutil.rmtree(root)
    print("EOS Settings TUI built from source and installed.")


if __name__ == "__main__":
    try:
        build(Path(__file__).resolve().parent.parent, Path.home())
    except (OSError, RuntimeError, subprocess.CalledProcessError) as error:
        raise SystemExit(f"Settings TUI build failed: {error}. "
                         "Review the build directory, then rerun EOS.") from None
