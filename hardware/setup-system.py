#!/usr/bin/env python3
"""Install EOS's original greeter, Plymouth theme and zram configuration."""
import os
from pathlib import Path
import re
import subprocess
import tempfile
import uuid

project = Path(__file__).resolve().parent.parent


def output(*command):
    return subprocess.check_output(command, text=True).strip()


def install(destination, content, mode="644", preserve_personal=False):
    destination = Path(destination)
    with tempfile.NamedTemporaryFile(delete=False) as staged:
        staged.write(content)
    try:
        if destination.exists():
            identical = subprocess.run(
                ["sudo", "cmp", "-s", staged.name, str(destination)]
            ).returncode == 0
            if identical and destination.stat().st_mode & 0o777 == int(mode, 8):
                return
            if preserve_personal:
                print(f"Preserving existing configuration: {destination}")
                return
            backup = destination.with_name(
                destination.name + f".eos-backup-{uuid.uuid4().hex[:8]}"
            )
            subprocess.run(["sudo", "cp", "-a", str(destination), str(backup)],
                           check=True)
            print(f"Backup: {backup}")
        subprocess.run(["sudo", "install", f"-Dm{mode}", staged.name,
                        str(destination)], check=True)
    finally:
        os.unlink(staged.name)


def service_state(action, name):
    return subprocess.run(["systemctl", action, "--quiet", name],
                          stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL).returncode == 0


def configure_services():
    if not (service_state("is-enabled", "NetworkManager.service") or
            service_state("is-active", "NetworkManager.service")):
        alternative = next((
            name for name in ("systemd-networkd.service", "iwd.service",
                              "dhcpcd.service")
            if service_state("is-enabled", name) or service_state("is-active", name)
        ), None)
        if alternative:
            print(f"Existing network service {alternative} preserved; "
                  "Settings TUI's Network section needs NetworkManager.")
        else:
            subprocess.run(["sudo", "systemctl", "enable",
                            "NetworkManager.service"], check=True)
    if any(Path("/sys/class/bluetooth").glob("hci*")):
        subprocess.run(["sudo", "systemctl", "enable", "bluetooth.service"],
                       check=True)
    print("Network and Bluetooth services checked; current connection unchanged.")


def main():
    config = Path("/etc/mkinitcpio.conf")
    text = config.read_text()
    match = re.search(r"(?m)^(HOOKS=\()([^)\n]+)(\))$", text)
    if not match:
        raise RuntimeError("Cannot safely update mkinitcpio HOOKS; no files changed.")
    hooks = match.group(2).split()
    anchor = "kms" if "kms" in hooks else (
        "systemd" if "systemd" in hooks else "udev"
    )
    if anchor not in hooks:
        raise RuntimeError("No safe hook position for Plymouth; no files changed.")
    for name in ("eos.plymouth", "eos.script", "logo.png", *(
        f"spinner-{n}.png" for n in range(12)
    )):
        install(Path("/usr/share/plymouth/themes/eos") / name,
                (project / "system/plymouth" / name).read_bytes())
    theme = output("plymouth-set-default-theme")
    if theme != "eos":
        config = Path("/etc/plymouth/plymouthd.conf")
        if config.exists():
            backup = config.with_name(
                config.name + f".eos-backup-{uuid.uuid4().hex[:8]}"
            )
            subprocess.run(["sudo", "cp", "-a", str(config), str(backup)], check=True)
        subprocess.run(["sudo", "plymouth-set-default-theme", "eos"], check=True)

    config = Path("/etc/mkinitcpio.conf")
    # Arch's Plymouth package supplies one mkinitcpio hook for both initramfs styles.
    plymouth_hook = "plymouth"
    if plymouth_hook not in hooks:
        hooks.insert(hooks.index(anchor) + 1, plymouth_hook)
        updated = text[:match.start()] + "HOOKS=(" + " ".join(hooks) + ")" + text[match.end():]
        install(config, updated.encode())

    install("/etc/systemd/zram-generator.conf",
            (project / "system/power/zram-generator.conf").read_bytes(),
            preserve_personal=True)

    manager = subprocess.run(["systemctl", "show", "-p", "Id", "--value",
                              "display-manager.service"], capture_output=True, text=True)
    if manager.returncode == 0 and manager.stdout.strip() not in (
        "", "display-manager.service", "greetd.service"
    ):
        print("Existing display manager preserved; EOS greeter files not enabled.")
    else:
        for source, target, mode in (
            ("config.toml", "/etc/greetd/config.toml", "644"),
            ("eos-greeter.css", "/etc/greetd/eos-greeter.css", "644"),
            ("eos-greeter.py", "/usr/local/libexec/eos-greeter.py", "755"),
        ):
            install(target, (project / "system/greeter" / source).read_bytes(), mode)
        subprocess.run(["sudo", "systemctl", "enable", "greetd.service"], check=True)
        print("EOS greeter enabled for next boot; no running display manager stopped.")
    configure_services()


if __name__ == "__main__":
    try:
        main()
    except (OSError, subprocess.CalledProcessError, RuntimeError) as error:
        raise SystemExit(f"EOS system configuration failed: {error}. "
                         "Review backups and retry bash install.sh.") from None
