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
    subprocess.run(command, check=True)

def output(*command):
    return subprocess.check_output(command, text=True).strip()

data = json.loads(output("python3", str(hardware / "detect-cpu.py")))
tier = data["tier"]
repos = output("pacman-conf", "--repo-list").splitlines()
existing = [repo for repo in repos if repo.startswith("cachyos")]

print(f"CPU tier: {tier}")

if existing:
    run("python3", str(hardware / "detect-cpu.py"), "--check-repos")
    print("Existing repositories preserved.")
    raise SystemExit(0)

if tier == "arch":
    print("Using standard Arch repositories.")
    raise SystemExit(0)

if not args.apply:
    print("Fresh Arch installation detected.")
    print("Would install CachyOS keyring and mirrorlists.")
    print("Would configure:", ", ".join(data["required_repositories"]))
    raise SystemExit(0)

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

if not set(data["required_repositories"]).issubset(candidate_repos):
    raise SystemExit("Candidate validation failed.")

backup = f"/etc/pacman.conf.eos-backup-{uuid.uuid4().hex[:12]}"
run("sudo", "cp", "-a", "/etc/pacman.conf", backup)
run("sudo", "install", "-m", "644", str(candidate), "/etc/pacman.conf")

print(f"Configuration backup: {backup}")
print("Repositories configured. Full system update is required.")
