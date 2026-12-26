#!/usr/bin/env python3
"""Select a compatible CachyOS repository tier."""
import argparse
import json
from pathlib import Path
import re
import shutil
import subprocess

parser = argparse.ArgumentParser()
parser.add_argument("--check-repos", action="store_true")
args = parser.parse_args()

loader = "/lib/ld-linux-x86-64.so.2"
if not Path(loader).exists():
    raise SystemExit("Unsupported architecture.")

help_text = subprocess.check_output([loader, "--help"], text=True)
levels = set(re.findall(r"x86-64-v([234]) \(supported, searched\)", help_text))

cpuinfo = Path("/proc/cpuinfo").read_text()
amd = "AuthenticAMD" in cpuinfo
intel = "GenuineIntel" in cpuinfo
hybrid = (
    Path("/sys/devices/cpu_core").exists()
    and Path("/sys/devices/cpu_atom").exists()
)

tier = "arch"
if "3" in levels:
    tier = "v3"

if "4" in levels and not (intel and hybrid):
    tier = "v4"

if amd and tier == "v4" and shutil.which("gcc"):
    result = subprocess.run(
        ["gcc", "-march=native", "-Q", "--help=target"],
        capture_output=True, text=True
    )
    if re.search(r"-march=\s+znver[45]\b", result.stdout):
        tier = "znver4"

suffix = {"v3": "v3", "v4": "v4", "znver4": "znver4"}
required = []
if tier in suffix:
    s = suffix[tier]
    required = [
        f"cachyos-{s}",
        f"cachyos-core-{s}",
        f"cachyos-extra-{s}",
        "cachyos",
    ]

if not args.check_repos:
    print(json.dumps({"tier": tier, "required_repositories": required}, indent=2))
else:
    configured = set(subprocess.check_output(
        ["pacman-conf", "--repo-list"], text=True
    ).splitlines())
    missing = set(required) - configured
    incompatible = {
        name for name in configured
        if re.fullmatch(r"cachyos-(?:(?:core|extra)-)?(?:v3|v4|znver4)", name)
        and name not in required
    }
    if missing or incompatible:
        raise SystemExit(
            f"Repository configuration needs review. "
            f"Missing: {sorted(missing)}. Incompatible: {sorted(incompatible)}."
        )
    print(f"Repository tier: {tier}")
