#!/usr/bin/env python3
"""Configure a CachyOS boot entry without replacing the original Arch kernel."""
import argparse
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import tempfile
import uuid


def output(*command):
    return subprocess.check_output(command, text=True).strip()


def root_file(*command):
    return subprocess.run(["sudo", *command], stdout=subprocess.DEVNULL,
                          stderr=subprocess.DEVNULL).returncode == 0


def boot_plan():
    if root_file("bootctl", "is-installed"):
        esp = Path(output("bootctl", "--print-esp-path"))
        boot = Path(output("bootctl", "--print-boot-path"))
        if not esp.is_mount() or not boot.is_mount():
            raise RuntimeError(f"EFI/boot partition is not mounted: {esp}, {boot}")
        # The existing Arch preset is authoritative for UKI layout and boot style.
        uki = []
        for preset in sorted(Path("/etc/mkinitcpio.d").glob("*.preset"),
                             key=lambda path: (path.name != "linux.preset", path.name)):
            if preset.name == "linux-cachyos.preset":
                continue
            uki += re.findall(r'(?m)^\s*default_uki=["\']?([^"\'\n]+)',
                              preset.read_text())
        if uki:
            if re.search(r"Secure Boot:\s+enabled",
                         output("sudo", "bootctl", "status", "--no-pager"),
                         re.IGNORECASE):
                raise RuntimeError("Secure Boot is enabled. EOS cannot sign a new UKI "
                                   "without your enrolled keys; configure UKI signing "
                                   "before installing CachyOS. Signature checks remain on.")
            original = Path(uki[0].strip())
            if not original.is_relative_to(boot) and not original.is_relative_to(esp):
                raise RuntimeError(f"Original UKI outside mounted boot partition: {original}")
            target = original.parent / "arch-linux-cachyos.efi"
            free = shutil.disk_usage(boot if original.is_relative_to(boot) else esp).free
            if free < 256 * 1024**2:
                raise RuntimeError(
                    f"Only {free // 1024**2} MiB free for UKI on {original.parent}; "
                    "need at least 256 MiB. Free space before installing."
                )
            return "uki", target
        entries_dir = boot / "loader/entries"
        entries = (output("sudo", "find", str(entries_dir), "-maxdepth", "1",
                          "-name", "*.conf", "-print").splitlines()
                   if root_file("test", "-d", str(entries_dir)) else [])
        if entries:
            return "entry", boot / "loader/entries/eos-linux-cachyos.conf"
        raise RuntimeError("systemd-boot detected but no original UKI preset or loader entry. "
                           "Review boot configuration before installing a kernel.")

    grub = Path("/boot/grub/grub.cfg")
    if root_file("test", "-f", str(grub)) and shutil.which("grub-mkconfig"):
        return "grub", grub
    raise RuntimeError(
        "Unsupported bootloader. EOS supports systemd-boot (UKI or loader entry) "
        "and GRUB; no boot files have been changed."
    )


def install_text(destination, text):
    if destination.exists() and destination.read_text() == text:
        return
    with tempfile.NamedTemporaryFile(mode="w", delete=False) as staged:
        staged.write(text)
    try:
        subprocess.run(["sudo", "install", "-Dm644", staged.name, str(destination)],
                       check=True)
    finally:
        os.unlink(staged.name)


def configure(kind, target):
    if kind == "uki":
        preset = Path("/etc/mkinitcpio.d/linux-cachyos.preset")
        if not preset.exists():
            raise RuntimeError(f"Kernel installed but preset missing: {preset}")
        text = preset.read_text()
        marker = "\n# EOS UKI configuration\n"
        cmdline = Path("/etc/kernel/eos-cachyos-cmdline")
        original = Path("/etc/kernel/cmdline")
        original_text = (original.read_text() if original.exists()
                         else Path("/proc/cmdline").read_text())
        args = [part for part in shlex.split(original_text)
                if not part.startswith(("BOOT_IMAGE=", "initrd="))]
        if not args:
            raise RuntimeError("Cannot determine original kernel command line.")
        if "splash" not in args:
            args.append("splash")
        desired = " ".join(args) + "\n"
        if cmdline.exists() and cmdline.read_text() != desired:
            backup = cmdline.with_name(cmdline.name +
                                       f".eos-backup-{uuid.uuid4().hex[:8]}")
            subprocess.run(["sudo", "cp", "-a", str(cmdline), str(backup)], check=True)
        install_text(cmdline, desired)
        block = (marker + "unset default_image\n"
                 + f"default_uki={shlex.quote(str(target))}\n"
                 + f'default_options="${{default_options:-}} --cmdline {cmdline}"\n'
                 + "# EOS END\n")
        if marker in text:
            if "# EOS END\n" not in text.split(marker, 1)[1]:
                raise RuntimeError("EOS preset marker is incomplete; inspect the preset "
                                   "before retrying.")
            prefix, rest = text.split(marker, 1)
            suffix = rest.split("# EOS END\n", 1)[1]
            updated = prefix + block + suffix
        else:
            updated = text + block
        if updated != text:
            backup = preset.with_name(preset.name + f".eos-backup-{uuid.uuid4().hex[:8]}")
            subprocess.run(["sudo", "cp", "-a", str(preset), str(backup)], check=True)
            install_text(preset, updated)
        subprocess.run(["sudo", "mkinitcpio", "-p", "linux-cachyos"], check=True)
        if not root_file("test", "-s", str(target)):
            raise RuntimeError(f"UKI was not generated at {target}")
        listing = output("sudo", "bootctl", "list")
        if target.name not in listing:
            raise RuntimeError(f"UKI exists, but bootctl list does not show {target.name}")
    elif kind == "entry":
        if not root_file("test", "-s", str(target.parents[2] / "vmlinuz-linux-cachyos")) \
                or not root_file("test", "-s", str(target.parents[2] /
                                                  "initramfs-linux-cachyos.img")):
            raise RuntimeError("Kernel and initramfs are not on systemd-boot's boot "
                               "partition. Configure a UKI or fix the mount layout.")
        options = Path("/etc/kernel/cmdline")
        if options.is_file():
            parameters = options.read_text().strip()
        else:
            entries = output("sudo", "find", str(target.parent), "-maxdepth", "1",
                             "-name", "*.conf", "-print").splitlines()
            parameters = ""
            for existing in sorted(entries):
                if existing == str(target):
                    continue
                match = re.search(r"(?m)^options\s+(.+)$",
                                  output("sudo", "cat", existing))
                if match:
                    parameters = match.group(1).strip()
                    break
            if not parameters:
                raise RuntimeError("No original kernel options found in systemd-boot "
                                   "entries or /etc/kernel/cmdline; refusing to guess.")
        if "splash" not in parameters.split():
            parameters += " splash"
        entry = (f"title EOS CachyOS (Arch kernel retained)\n"
                 f"linux /vmlinuz-linux-cachyos\n"
                 f"initrd /initramfs-linux-cachyos.img\n"
                 f"options {parameters}\n")
        install_text(target, entry)
        if "EOS CachyOS" not in output("sudo", "bootctl", "list"):
            raise RuntimeError("New systemd-boot entry not shown by bootctl list.")
    else:
        grub_defaults = Path("/etc/default/grub")
        defaults = grub_defaults.read_text()
        setting = re.search(
            r'(?m)^(GRUB_CMDLINE_LINUX_DEFAULT=)(["\'])([^"\']*)\2$', defaults
        )
        if not setting:
            raise RuntimeError("Cannot locate GRUB_CMDLINE_LINUX_DEFAULT; "
                               "preserve the existing GRUB command line manually.")
        changed = "splash" not in setting.group(3).split()
        if changed:
            updated = (defaults[:setting.start(3)] + setting.group(3) + " splash" +
                       defaults[setting.end(3):])
            defaults_backup = grub_defaults.with_name(
                grub_defaults.name + f".eos-backup-{uuid.uuid4().hex[:8]}"
            )
            subprocess.run(["sudo", "cp", "-a", str(grub_defaults),
                            str(defaults_backup)], check=True)
            install_text(grub_defaults, updated)
        if changed or "linux-cachyos" not in output("sudo", "cat", str(target)):
            backup = target.with_name(
                target.name + f".eos-backup-{uuid.uuid4().hex[:8]}"
            )
            subprocess.run(["sudo", "cp", "-a", str(target), str(backup)], check=True)
            subprocess.run(["sudo", "grub-mkconfig", "-o", str(target)], check=True)
        if "linux-cachyos" not in output("sudo", "cat", str(target)):
            raise RuntimeError("GRUB configuration lacks linux-cachyos.")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--apply", action="store_true")
    args = parser.parse_args()
    kind, target = boot_plan()
    print(f"Bootloader: {kind}; CachyOS entry: {target}", flush=True)
    if args.apply:
        configure(kind, target)
        print("CachyOS boot entry verified; original Arch kernel retained.")
    else:
        print("Preview only; no boot files changed.")


if __name__ == "__main__":
    try:
        main()
    except (RuntimeError, subprocess.CalledProcessError, OSError) as error:
        raise SystemExit(f"Boot configuration failed: {error}. "
                         "Review boot partition and retry bash install.sh.") from None
