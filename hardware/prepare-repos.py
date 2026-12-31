#!/usr/bin/env python3
"""Prepare a validated pacman.conf candidate; never modify the active file."""
import json
import re
import subprocess
import tempfile
from pathlib import Path


def render(original, data):
    tier = data["tier"]
    if tier not in ("v3", "v4", "znver4", "arch"):
        raise ValueError("Unsupported CPU tier")
    selected_arch = list(data["architectures"])
    parts = re.split(r"(?m)^(?=\[[^\]\n]+\]\s*(?:#.*)?$)", original)
    known = re.compile(r"cachyos(?:-(?:(?:core|extra)-)?(?:v3|v4|znver4))?")
    kept = []
    for part in parts:
        match = re.match(r"\[([^\]]+)\]", part)
        if match and known.fullmatch(match.group(1)):
            continue
        kept.append(part)

    for index, part in enumerate(kept):
        if re.match(r"\[options\](?:\s|$)", part):
            existing = re.search(r"(?m)^[ \t]*Architecture[ \t]*=([^\n]*)", part)
            if existing and "x86_64_v2" in existing.group(1).split() and \
                    "x86_64_v2" not in selected_arch and tier != "arch":
                selected_arch.insert(1, "x86_64_v2")
            architectures = " ".join(selected_arch)
            updated = re.sub(
                r"(?m)^[ \t]*Architecture[ \t]*=.*$",
                f"Architecture = {architectures}", part
            )
            if not re.search(r"(?m)^[ \t]*Architecture[ \t]*=", part):
                updated = re.sub(r"^\[options\][^\n]*\n",
                                 lambda match: match.group(0) +
                                 f"Architecture = {architectures}\n",
                                 part, count=1)
            kept[index] = updated
            break
    else:
        raise ValueError("No [options] section in pacman.conf")

    blocks = []
    mirror_tier = "v4" if tier == "znver4" else tier
    mirror = f"/etc/pacman.d/cachyos-{mirror_tier}-mirrorlist"
    for repo in data["required_repositories"]:
        include = "/etc/pacman.d/cachyos-mirrorlist" if repo == "cachyos" else mirror
        blocks.append(f"[{repo}]\nInclude = {include}\n\n")

    for index, part in enumerate(kept):
        match = re.match(r"\[([^\]]+)\]", part)
        if match and match.group(1) != "options":
            kept.insert(index, "".join(blocks))
            return "".join(kept)
    raise ValueError("No repository section found")


def main():
    detector = Path(__file__).with_name("detect-cpu.py")
    data = json.loads(subprocess.check_output(
        ["python3", str(detector)], text=True
    ))
    candidate = render(Path("/etc/pacman.conf").read_text(), data)
    directory = Path.home() / ".local/state/eos/repo-previews"
    directory.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(
        mode="w", prefix="pacman-", suffix=".conf",
        dir=directory, delete=False
    ) as output:
        output.write(candidate)
    print(f"CPU tier: {data['tier']}")
    print(f"Candidate: {output.name}")
    print("System configuration unchanged.")


if __name__ == "__main__":
    try:
        main()
    except (OSError, subprocess.CalledProcessError, ValueError) as error:
        raise SystemExit(f"Cannot prepare pacman.conf: {error}") from None
