#!/usr/bin/env python3
"""Keep new foot windows tiled and toggle the enlarged floating layout in Sway."""

import json
import subprocess
import sys


TERMINALS = {"foot", "footclient"}


def tree():
    return json.loads(subprocess.check_output(["swaymsg", "-t", "get_tree", "-r"]))


def descendants(node):
    yield node
    for child in node.get("nodes", []) + node.get("floating_nodes", []):
        yield from descendants(child)


def command(window_id, action):
    result = json.loads(
        subprocess.check_output(["swaymsg", f"[con_id={window_id}] {action}"])
    )
    if not all(item.get("success") for item in result):
        print(f"Sway rejected {action}: {result}", file=sys.stderr)


def large_action(workspace):
    rect = workspace["rect"]
    width = round(rect["width"] * 0.95)
    height = round(rect["height"] * 0.85)
    return (
        "fullscreen disable, floating enable, "
        f"resize set width {width} px height {height} px, move position center"
    )


def place_new_terminal(event):
    window = event.get("container", {})
    if event.get("change") != "new" or window.get("app_id") not in TERMINALS:
        return

    window_id = window.get("id")
    for workspace in descendants(tree()):
        if workspace.get("type") != "workspace":
            continue
        windows = [
            item
            for item in descendants(workspace)
            if item.get("app_id") or item.get("window")
        ]
        if not any(item.get("id") == window_id for item in windows):
            continue
        if len(windows) == 2:
            other = next(item for item in windows if item.get("id") != window_id)
            if other.get("floating") in {"user_on", "auto_on"} or other.get("fullscreen_mode"):
                command(other["id"], "fullscreen disable, floating disable")
        return


def watch():
    with subprocess.Popen(
        ["swaymsg", "-m", "-t", "subscribe", '["window"]'],
        stdout=subprocess.PIPE,
        text=True,
    ) as subscription:
        for line in subscription.stdout:
            try:
                place_new_terminal(json.loads(line))
            except (OSError, ValueError, KeyError) as error:
                print(f"Unable to place terminal: {error}", file=sys.stderr)


def toggle():
    root = tree()
    focused = next((node for node in descendants(root) if node.get("focused")), None)
    if focused is None or not (focused.get("app_id") or focused.get("window")):
        return

    if focused.get("floating") in {"user_on", "auto_on"}:
        command(focused["id"], "fullscreen disable, floating disable")
        return

    for workspace in descendants(root):
        if workspace.get("type") == "workspace" and any(
            item.get("id") == focused["id"] for item in descendants(workspace)
        ):
            command(focused["id"], large_action(workspace))
            return


if __name__ == "__main__":
    if len(sys.argv) != 2 or sys.argv[1] not in {"watch", "toggle"}:
        sys.exit("Usage: terminal-layout.py watch|toggle")
    {"watch": watch, "toggle": toggle}[sys.argv[1]]()
