#!/usr/bin/env python3
"""Close the focused Sway app, including processes it launched."""

import json
import os
from pathlib import Path
import signal
import subprocess
import sys
import time


def nodes(node):
    yield node
    for child in node.get("nodes", []) + node.get("floating_nodes", []):
        yield from nodes(child)


def identity(pid):
    """Use the process start time to avoid signalling a reused PID."""
    try:
        if pid <= 1 or os.stat(f"/proc/{pid}").st_uid != os.getuid():
            return None
        fields = Path(f"/proc/{pid}/stat").read_text().rpartition(") ")[2].split()
        if fields[0] == "Z":
            return None
        return fields[19]
    except (OSError, IndexError):
        return None


def children(pid):
    try:
        return [int(child) for child in Path(f"/proc/{pid}/task/{pid}/children").read_text().split()]
    except OSError:
        return []


def in_group(pid, group):
    try:
        return os.getpgid(pid) == group
    except OSError:
        return False


def snapshot(pid):
    found = {}

    def visit(child):
        if child in found or child == os.getpid():
            return
        start = identity(child)
        if start is None:
            return
        found[child] = start
        for grandchild in children(child):
            visit(grandchild)

    visit(pid)

    # Some apps (such as Brave) also have peers in their own process group.
    try:
        group = os.getpgid(pid)
    except OSError:
        return found
    if group > 1 and group != os.getpgrp():
        members = [
            int(entry.name)
            for entry in Path("/proc").iterdir()
            if entry.name.isdigit()
        ]
        # Never signal Sway or the login session's process group.
        def protected(member):
            if not in_group(member, group) or identity(member) is None:
                return False
            try:
                return Path(f"/proc/{member}/comm").read_text().strip() in {"sway", "systemd"}
            except OSError:
                return False

        if not any(protected(member) for member in members):
            for member in members:
                if in_group(member, group):
                    visit(member)
    return found


def living(processes):
    return [
        pid for pid, start in processes.items()
        if pid != os.getpid() and identity(pid) == start
    ]


def close():
    root = json.loads(subprocess.check_output(["swaymsg", "-t", "get_tree", "-r"]))
    window = next(
        (node for node in nodes(root) if node.get("focused") and (node.get("app_id") or node.get("window"))),
        None,
    )
    if window is None:
        return

    pid = window.get("pid")
    processes = snapshot(pid) if pid and identity(pid) is not None else {}
    if len(sys.argv) > 1 and sys.argv[1] == "--inspect":
        print(f"App PID: {pid}; associated processes: {len(processes)}")
        return

    subprocess.run(
        ["swaymsg", f"[con_id={window['id']}] kill"],
        stdout=subprocess.DEVNULL,
        check=False,
    )
    time.sleep(0.6)
    for sig, pause in ((signal.SIGTERM, 1.2), (signal.SIGKILL, 0)):
        for pid in living(processes):
            try:
                os.kill(pid, sig)
            except ProcessLookupError:
                pass
        if pause:
            time.sleep(pause)


if __name__ == "__main__":
    close()
