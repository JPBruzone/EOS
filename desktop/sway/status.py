#!/usr/bin/env python3
"""Clock in the center and system indicators on the right of swaybar."""

import datetime as dt
import json
from pathlib import Path
import re
import subprocess
import sys
import threading
import time


WEEKDAYS = ("Lun", "Mar", "Mié", "Jue", "Vie", "Sáb", "Dom")
SECTIONS = {
    "monitor": "Display",
    "volume": "Sound",
    "bluetooth": "Bluetooth",
    "wifi": "Network",
    "battery": "Power",
}
CHAR_WIDTH = 8  # JetBrainsMono Nerd Font 10 at the current bar scale.
BLOCK_GAP = 16
DOUBLE_CLICK_TIME = 0.35
OFF = "#9e9e9e"
ON = "#ffffff"
status_changed = threading.Event()


def run(*argv):
    return subprocess.check_output(
        argv, text=True, stderr=subprocess.DEVNULL, timeout=0.7
    ).strip()


def battery():
    device = Path("/sys/class/power_supply/BAT0")
    try:
        level = int((device / "capacity").read_text().strip())
        charging = (device / "status").read_text().strip() == "Charging"
    except (OSError, ValueError):
        return "󰁹 --%", OFF
    icon = "󰂄" if charging else "󰁹"
    return f"{icon} {level}%", "#ff8888" if level <= 15 and not charging else ON


def wifi():
    try:
        enabled = run("nmcli", "radio", "wifi") == "enabled"
    except (OSError, subprocess.SubprocessError):
        enabled = False
    return ("󰖩", ON) if enabled else ("󰖪", OFF)


def bluetooth():
    try:
        enabled = run(
            "busctl", "--system", "get-property", "org.bluez", "/org/bluez/hci0",
            "org.bluez.Adapter1", "Powered",
        ) == "b true"
    except (OSError, subprocess.SubprocessError):
        enabled = False
    return ("󰂯", ON) if enabled else ("󰂲", OFF)


def volume():
    try:
        result = run("wpctl", "get-volume", "@DEFAULT_AUDIO_SINK@")
        level = round(float(re.search(r"Volume:\s+([\d.]+)", result).group(1)) * 100)
        muted = "MUTED" in result
        return (f"󰝟 {level}%", OFF) if muted else (f"󰕾 {level}%", ON)
    except (OSError, AttributeError, ValueError, subprocess.SubprocessError):
        return "󰕾 --%", OFF


def output_width():
    try:
        outputs = json.loads(run("swaymsg", "-t", "get_outputs", "-r"))
        return next(output["rect"]["width"] for output in outputs if output.get("active"))
    except (OSError, ValueError, KeyError, StopIteration, subprocess.SubprocessError):
        return 1821


def status_block(name, text, color=ON, gap=BLOCK_GAP):
    return {
        "name": name,
        "full_text": text,
        "color": color,
        "separator": False,
        "separator_block_width": gap,
    }


def frame(width, current_battery, current_wifi, current_bluetooth, current_volume):
    now = dt.datetime.now()
    clock = f"{WEEKDAYS[now.weekday()]} {now:%d/%m} │ {now:%H:%M}"
    indicators = [
        status_block("monitor", "󰍹", gap=BLOCK_GAP + 8),
        status_block("volume", *current_volume),
        status_block("bluetooth", *current_bluetooth),
        status_block("wifi", *current_wifi),
        status_block("battery", *current_battery, gap=0),
    ]
    right_width = sum(
        len(block["full_text"]) * CHAR_WIDTH + block["separator_block_width"]
        for block in indicators
    ) + 3  # swaybar's right-edge padding
    clock_width = len(clock) * CHAR_WIDTH
    space = max(8, round(width / 2 - right_width - clock_width / 2))
    clock_block = status_block("clock", clock.replace("│", '<span size="smaller">│</span>'), gap=0)
    clock_block["markup"] = "pango"
    return [
        clock_block,
        {"full_text": " ", "min_width": space, "separator": False, "separator_block_width": 0},
        *indicators,
    ]


def open_section(event):
    if event.get("button") != 1:
        return
    section = SECTIONS.get(event.get("name"))
    if section is None:
        return
    try:
        subprocess.Popen(
            ["foot", "--app-id=terminal-tool", "-e", "/usr/bin/settings-tui", "--section", section],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            start_new_session=True,
        )
    except OSError:
        pass


def toggle(name):
    try:
        if name == "volume":
            command = ["wpctl", "set-mute", "@DEFAULT_AUDIO_SINK@", "toggle"]
        elif name == "wifi":
            state = run("nmcli", "radio", "wifi")
            command = ["nmcli", "radio", "wifi", "off" if state == "enabled" else "on"]
        elif name == "bluetooth":
            state = run(
                "busctl", "--system", "get-property", "org.bluez", "/org/bluez/hci0",
                "org.bluez.Adapter1", "Powered",
            )
            command = ["bluetoothctl", "power", "off" if state == "b true" else "on"]
        else:
            return
        subprocess.run(command, check=True, timeout=10, stdout=subprocess.DEVNULL)
        status_changed.set()
    except (OSError, subprocess.SubprocessError) as error:
        print(f"Unable to toggle {name}: {error}", file=sys.stderr)


def handle_clicks():
    # Swaybar sends an opening bracket, then comma-prefixed JSON click events.
    pending = None
    for line in sys.stdin:
        try:
            event = json.loads(line.strip().lstrip(","))
        except json.JSONDecodeError:
            continue
        if not isinstance(event, dict):
            continue
        name = event.get("name")
        button = event.get("button")
        if name not in ("volume", "wifi", "bluetooth"):
            open_section(event)
            continue
        if pending is not None and time.monotonic() - pending[2] > DOUBLE_CLICK_TIME:
            pending = None
        if button == 3:
            if pending is not None and pending[0] == name:
                pending[1].cancel()
                pending = None
            toggle(name)
        elif button == 1:
            if pending is not None and pending[0] == name:
                pending[1].cancel()
                pending = None
                toggle(name)
            else:
                timer = threading.Timer(
                    DOUBLE_CLICK_TIME, open_section, args=({"button": 1, "name": name},)
                )
                timer.daemon = True
                timer.start()
                pending = (name, timer, time.monotonic())


def main():
    if "--once" in sys.argv:
        print(json.dumps(
            frame(output_width(), battery(), wifi(), bluetooth(), volume()),
            ensure_ascii=False,
        ))
        return

    print('{"version":1,"click_events":true}', flush=True)
    print("[", flush=True)
    threading.Thread(target=handle_clicks, daemon=True).start()
    width, current_battery = output_width(), battery()
    current_wifi, current_bluetooth, current_volume = wifi(), bluetooth(), volume()
    last_slow = last_width = time.monotonic()
    while True:
        now = time.monotonic()
        if now - last_slow >= 5 or status_changed.is_set():
            status_changed.clear()
            current_battery, current_wifi, current_bluetooth = battery(), wifi(), bluetooth()
            last_slow = now
        if now - last_width >= 15:
            width = output_width()
            last_width = now
        current_volume = volume()
        print(json.dumps(
            frame(width, current_battery, current_wifi, current_bluetooth, current_volume),
            ensure_ascii=False, separators=(",", ":"),
        ) + ",", flush=True)
        time.sleep(max(0.05, 1 - time.time() % 1))


if __name__ == "__main__":
    try:
        main()
    except BrokenPipeError:
        pass
