#!/usr/bin/env python3
"""Close a terminal menu when its compositor moves focus elsewhere."""
import json
import os
from pathlib import Path
import signal
import socket
import subprocess
import sys


def focused_app(tree):
    if tree.get("focused"):
        return tree.get("app_id")
    for child in tree.get("nodes", []) + tree.get("floating_nodes", []):
        app = focused_app(child)
        if app is not None:
            return app
    return None


def active_sway_app():
    try:
        result = subprocess.run(
            ["swaymsg", "-t", "get_tree", "-r"], check=True,
            capture_output=True, text=True, timeout=3,
        )
        return focused_app(json.loads(result.stdout))
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def active_hypr_app():
    try:
        result = subprocess.run(
            ["hyprctl", "-j", "activewindow"], check=True,
            capture_output=True, text=True, timeout=3,
        )
        return json.loads(result.stdout).get("class")
    except (OSError, subprocess.SubprocessError, ValueError):
        return None


def stop_parent(pid):
    # The parent is the menu's Bash process, never the terminal or compositor.
    if os.getppid() == pid:
        os.kill(pid, signal.SIGTERM)


def watch_sway(app_id, pid):
    process = subprocess.Popen(
        ["swaymsg", "-m", "-t", "subscribe", '["window","workspace"]', "-r"],
        stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        text=True,
    )
    try:
        for line in process.stdout:
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if "success" in event or event.get("change") not in ("focus", "empty"):
                continue
            if active_sway_app() != app_id:
                stop_parent(pid)
                return
    finally:
        process.terminate()
        process.wait()


def watch_hypr(app_id, pid):
    runtime = Path(os.environ.get("XDG_RUNTIME_DIR", "/run/user/" + str(os.getuid())))
    signature = os.environ["HYPRLAND_INSTANCE_SIGNATURE"]
    paths = (
        runtime / "hypr" / signature / ".socket2.sock",
        Path("/tmp/hypr") / signature / ".socket2.sock",
    )
    path = next((candidate for candidate in paths if candidate.is_socket()), None)
    if path is None:
        return
    with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as connection:
        connection.connect(str(path))
        pending = b""
        while True:
            data = connection.recv(4096)
            if not data:
                return
            pending += data
            while b"\n" in pending:
                line, pending = pending.split(b"\n", 1)
                if line.startswith((b"activewindow>>", b"activewindowv2>>", b"workspace>>")):
                    if active_hypr_app() != app_id:
                        stop_parent(pid)
                        return


if __name__ == "__main__":
    if len(sys.argv) != 3 or not sys.argv[2].isdigit():
        sys.exit("Uso: close-on-blur.py APP_ID PID")
    signal.signal(signal.SIGTERM, lambda _signum, _frame: sys.exit(0))
    if os.environ.get("SWAYSOCK"):
        watch_sway(sys.argv[1], int(sys.argv[2]))
    elif os.environ.get("HYPRLAND_INSTANCE_SIGNATURE"):
        watch_hypr(sys.argv[1], int(sys.argv[2]))
