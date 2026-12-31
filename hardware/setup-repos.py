#!/usr/bin/env python3
"""Prepare CachyOS repositories on a fresh Arch installation."""
import argparse
import json
from pathlib import Path
import subprocess
import uuid

parser = argparse.ArgumentParser()
parser.add_argument("--apply", action="store_true")
args = parser.parse_args()

hardware = Path(__file__).resolve().parent

def run(*command):
    try:
        subprocess.run(command, check=True)
    except subprocess.CalledProcessError as error:
        raise SystemExit(
            f"Repository setup failed at {' '.join(map(str, command))} "
            f"(exit {error.returncode}). Check the installation log, network, "
            "keyserver and pacman.conf; then rerun bash install.sh."
        ) from None

def output(*command):
    try:
        return subprocess.check_output(command, text=True).strip()
    except subprocess.CalledProcessError as error:
        raise SystemExit(
            f"Repository validation failed at {' '.join(map(str, command))} "
            f"(exit {error.returncode}). Check pacman.conf and rerun."
        ) from None

data = json.loads(output("python3", str(hardware / "detect-cpu.py")))
tier = data["tier"]
repos = output("pacman-conf", "--repo-list").splitlines()
existing = [repo for repo in repos if repo.startswith("cachyos")]

print(f"CPU tier: {tier}")

if existing:
    if set(data["required_repositories"]) != set(existing):
        raise SystemExit(
            f"Existing CachyOS repositories {existing} do not match CPU tier {tier}. "
            "Review /etc/pacman.conf manually before continuing."
        )

if not args.apply:
    print("CachyOS generic repository" if tier == "arch" else
          f"CachyOS optimized repositories ({tier})")
    if not existing:
        print("Would install CachyOS keyring and mirrorlists.")
    print("Would configure:", ", ".join(data["required_repositories"]))
    print("Would set Architecture:", " ".join(data["architectures"]))
    raise SystemExit(0)

if not existing:
    run("bash", str(hardware / "bootstrap-cachyos.sh"), "--apply")

preview = output("python3", str(hardware / "prepare-repos.py"))
candidate_lines = [
    line for line in preview.splitlines() if line.startswith("Candidate: ")
]
if len(candidate_lines) != 1:
    raise SystemExit("Cannot identify candidate configuration.")

candidate = Path(candidate_lines[0].removeprefix("Candidate: "))
candidate_repos = output(
    "pacman-conf", "--config", str(candidate), "--repo-list"
).splitlines()
candidate_arch = output(
    "pacman-conf", "--config", str(candidate), "Architecture"
).split()

if (not set(data["required_repositories"]).issubset(candidate_repos)
        or not set(data["architectures"]).issubset(candidate_arch)):
    raise SystemExit(
        f"Candidate validation failed: repos={candidate_repos}, "
        f"Architecture={candidate_arch}. /etc/pacman.conf unchanged."
    )

if candidate.read_text() != Path("/etc/pacman.conf").read_text():
    backup = f"/etc/pacman.conf.eos-backup-{uuid.uuid4().hex[:12]}"
    run("sudo", "cp", "-a", "/etc/pacman.conf", backup)
    run("sudo", "install", "-m", "644", str(candidate), "/etc/pacman.conf")
    print(f"Configuration backup: {backup}")
else:
    print("Pacman configuration already matches.")

run("python3", str(hardware / "detect-cpu.py"), "--check-repos")
print("Repositories configured. Full system update is required.")
