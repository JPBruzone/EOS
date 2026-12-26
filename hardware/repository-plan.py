"""Print the selected CachyOS repository configuration."""
import json
from pathlib import Path
import subprocess
import sys

detector = Path(__file__).with_name("detect-cpu.py")
plan = json.loads(subprocess.check_output(
    [sys.executable, str(detector)], text=True
))

tier = plan["tier"]
print(f"# Selected tier: {tier}")

for repo in plan["required_repositories"]:
    if repo == "cachyos":
        mirror = "cachyos-mirrorlist"
    elif tier == "v3":
        mirror = "cachyos-v3-mirrorlist"
    else:
        mirror = "cachyos-v4-mirrorlist"

    print(f"\n[{repo}]")
    print(f"Include = /etc/pacman.d/{mirror}")
