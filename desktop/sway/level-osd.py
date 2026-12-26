#!/usr/bin/env python3
"""Adjust volume, brightness or microphone mute and show a short-lived terminal OSD."""

import fcntl
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time


RUNTIME = Path(os.environ.get("XDG_RUNTIME_DIR", f"/run/user/{os.getuid()}")) / "eos-level-osd"
STATE = RUNTIME / "state.json"
PID = RUNTIME / "foot.pid"
LOCK = RUNTIME / "lock"
LIFETIME = 1.6
SINK = "@DEFAULT_AUDIO_SINK@"
SOURCE = "@DEFAULT_AUDIO_SOURCE@"


def command(*args):
    return subprocess.run(args, check=True, capture_output=True, text=True).stdout


def levels(kind, action):
    if kind == "volume":
        if action == "mute":
            command("wpctl", "set-mute", SINK, "toggle")
        else:
            command("wpctl", "set-volume", "-l", "1.0", SINK, f"5%{'+' if action == 'up' else '-'}")
    elif kind == "microphone":
        command("wpctl", "set-mute", SOURCE, "toggle")
        return {"muted": "MUTED" in command("wpctl", "get-volume", SOURCE)}
    else:
        command("brightnessctl", "-q", "set", f"5%{'+' if action == 'up' else '-'}")

    volume = command("wpctl", "get-volume", SINK)
    match = re.search(r"Volume:\s*([\d.]+)", volume)
    if not match:
        raise ValueError(f"No se pudo leer el volumen: {volume}")
    # brightnessctl reports the actual hardware percentage after rounding.
    brightness = int(command("brightnessctl", "-m", "info").strip().split(",")[3].rstrip("%"))
    return {
        "volume": min(100, round(float(match.group(1)) * 100)),
        "brightness": brightness,
        "muted": "MUTED" in volume,
    }


def read_state():
    try:
        return json.loads(STATE.read_text())
    except (FileNotFoundError, json.JSONDecodeError):
        return None


def show(state):
    if state["kind"] == "microphone":
        icon = "\uf131" if state["muted"] else "\uf130"
        content = f"  {icon}  MICRÓFONO: {'SILENCIADO' if state['muted'] else 'ACTIVO'}  "
    else:
        volume = state["kind"] == "volume"
        value = state["volume"] if volume else state["brightness"]
        icon = "\uf026" if volume and state["muted"] else "\uf028" if volume else "\uf185"
        filled = round(max(0, min(100, value)) * 14 / 100)
        bar = "━" * filled + "─" * (14 - filled)
        content = f"  {icon}  {bar}  {value:3d}%  "
    inner_width = os.get_terminal_size().columns - 2
    sys.stdout.write(
        "\033[?7l\033[2J\033[H"
        f"┌{'─' * inner_width}┐\n"
        f"│{content[:inner_width]:^{inner_width}}│\n"
        f"└{'─' * inner_width}┘"
    )
    sys.stdout.flush()


def display():
    sys.stdout.write("\033[?25l")
    try:
        last_update = None
        while True:
            state = read_state()
            if state is None:
                return
            if state["updated"] != last_update:
                show(state)
                last_update = state["updated"]
            if time.monotonic() - state["updated"] >= LIFETIME:
                with LOCK.open("a") as lock:
                    fcntl.flock(lock, fcntl.LOCK_EX)
                    latest = read_state()
                    if latest and time.monotonic() - latest["updated"] >= LIFETIME:
                        PID.unlink(missing_ok=True)
                        return
            time.sleep(0.07)
    finally:
        sys.stdout.write("\033[?7h\033[?25h")
        sys.stdout.flush()


def adjust(kind, action):
    RUNTIME.mkdir(mode=0o700, parents=True, exist_ok=True)
    with LOCK.open("a") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        state = {**levels(kind, action), "kind": kind, "updated": time.monotonic()}
        temp = RUNTIME / f"state.{os.getpid()}"
        temp.write_text(json.dumps(state))
        temp.replace(STATE)

        try:
            pid = int(PID.read_text())
            os.kill(pid, 0)
        except (FileNotFoundError, ValueError, ProcessLookupError):
            foot = subprocess.Popen(
                [
                    "foot", "--app-id=eos-level-osd", "--title=Nivel",
                    "--font=JetBrainsMono Nerd Font:size=11",
                    "--window-size-chars=33x4",
                    "--override=colors-dark.background=000000",
                    "--override=colors-dark.foreground=ffffff",
                    "--override=colors-dark.alpha=0.0",
                    "-e",
                    sys.executable, str(Path(__file__).resolve()), "display",
                ],
                stdin=subprocess.DEVNULL,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                start_new_session=True,
            )
            PID.write_text(str(foot.pid))


if __name__ == "__main__":
    if sys.argv[1:] == ["display"]:
        display()
    elif len(sys.argv) == 3 and sys.argv[1] in ("volume", "brightness", "microphone") and (
        sys.argv[2] in (
            ("up", "down", "mute") if sys.argv[1] == "volume"
            else ("mute",) if sys.argv[1] == "microphone"
            else ("up", "down")
        )
    ):
        adjust(sys.argv[1], sys.argv[2])
    else:
        sys.exit("Uso: level-osd.py {volume {up|down|mute}|brightness {up|down}|microphone mute}")
