#!/usr/bin/env python3
"""Select a compatible CachyOS repository tier."""
import argparse
import json
from pathlib import Path
import re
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

if amd and tier == "v4":
    # gcc is not part of a minimal Arch installation. Require Zen 4+
    # capabilities on *every* exposed CPU before using znver4 repositories.
    processors = [block for block in cpuinfo.split("\n\n")
                  if re.search(r"(?m)^flags\s*:", block)]
    all_flags = set.intersection(*(
        set(re.search(r"(?m)^flags\s*:\s*(.*)$", block).group(1).split())
        for block in processors
    )) if processors else set()
    families = re.findall(r"(?m)^cpu family\s*:\s*(\d+)$", cpuinfo)
    if (families and len(families) == len(processors)
            and all(int(family) >= 25 for family in families)
            and {"avx512_bf16", "avx512_vbmi2",
                 "avx512_vnni"}.issubset(all_flags)):
        tier = "znver4"

suffix = {"v3": "v3", "v4": "v4", "znver4": "znver4"}
architectures = {
    "arch": ["x86_64"],
    "v3": ["x86_64", "x86_64_v2", "x86_64_v3"],
    "v4": ["x86_64", "x86_64_v2", "x86_64_v3", "x86_64_v4"],
    "znver4": ["x86_64", "x86_64_v2", "x86_64_v3", "x86_64_v4", "znver4"],
}
required = ["cachyos"]
if tier in suffix:
    s = suffix[tier]
    required = [
        f"cachyos-{s}",
        f"cachyos-core-{s}",
        f"cachyos-extra-{s}",
        "cachyos",
    ]

if not args.check_repos:
    print(json.dumps({"tier": tier, "required_repositories": required,
                      "architectures": architectures[tier]}, indent=2))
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
    configured_arch = subprocess.check_output(
        ["pacman-conf", "Architecture"], text=True
    ).split()
    if not set(architectures[tier]).issubset(configured_arch):
        raise SystemExit(
            f"Pacman Architecture {configured_arch} does not accept "
            f"{architectures[tier]}. Re-run hardware/setup-repos.py --apply."
        )
    print(f"Repository tier: {tier}")
