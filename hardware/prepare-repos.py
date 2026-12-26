#!/usr/bin/env python3
import json
import re
import subprocess
import tempfile
from pathlib import Path

detector = Path(__file__).with_name("detect-cpu.py")
data = json.loads(subprocess.check_output(
    ["python3", str(detector)], text=True
))
tier = data["tier"]

if tier not in ("v3", "v4", "znver4", "arch"):
    raise SystemExit("Unsupported CPU tier")

original = Path("/etc/pacman.conf").read_text()

# Separate configuration sections.
parts = re.split(
    r"(?m)^(?=\[[^\]\n]+\]\s*(?:#.*)?$)", original
)

known = re.compile(r"cachyos(?:-(?:(?:core|extra)-)?(?:v3|v4|znver4))?")
kept = []
for part in parts:
    match = re.match(r"\[([^\]]+)\]", part)
    if match and known.fullmatch(match.group(1)):
        continue
    kept.append(part)

blocks = []
if tier != "arch":
    mirror_tier = "v4" if tier == "znver4" else tier
    mirror = f"/etc/pacman.d/cachyos-{mirror_tier}-mirrorlist"
    for repo in data["required_repositories"]:
        include = "/etc/pacman.d/cachyos-mirrorlist" if repo == "cachyos" else mirror
        blocks.append(f"[{repo}]\nInclude = {include}\n\n")

# Insert before the first repository, after [options].
for i, part in enumerate(kept):
    match = re.match(r"\[([^\]]+)\]", part)
    if match and match.group(1) != "options":
        kept.insert(i, "".join(blocks))
        break
else:
    raise SystemExit("No repository section found")

directory = Path.home() / ".local/state/eos/repo-previews"
directory.mkdir(parents=True, exist_ok=True)
with tempfile.NamedTemporaryFile(
    mode="w", prefix="pacman-", suffix=".conf",
    dir=directory, delete=False
) as output:
    output.write("".join(kept))

print(f"CPU tier: {tier}")
print(f"Candidate: {output.name}")
print("System configuration unchanged.")
