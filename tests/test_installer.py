"""Isolated tests: no pacman, sudo, boot files or installation are changed."""
import configparser
import importlib.util
import contextlib
import io
import json
from pathlib import Path
import runpy
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


repo = load("prepare_repos", "hardware/prepare-repos.py")
profiles = load("profiles", "tools/eos_profiles.py")
boot = load("setup_boot", "hardware/setup-boot.py")
preflight = load("preflight", "tools/preflight.py")
settings = load("settings", "tools/eos_settings.py")
settings_build = load("settings_build", "tools/build-settings.py")
system_setup = load("system_setup", "hardware/setup-system.py")


class FuzzelTests(unittest.TestCase):
    def test_single_match_waits_for_explicit_confirmation(self):
        config = configparser.ConfigParser()
        config.read(ROOT / "desktop/fuzzel/fuzzel.ini")
        self.assertFalse(config.getboolean("main", "auto-select", fallback=False))


class RepositoryTests(unittest.TestCase):
    def test_architectures_repositories_and_idempotency(self):
        original = ("[options]\nArchitecture = auto\nSigLevel = Required DatabaseOptional\n\n"
                    "[core]\nInclude = /etc/pacman.d/mirrorlist\n")
        for tier, arch in (
            ("v3", ["x86_64", "x86_64_v2", "x86_64_v3"]),
            ("v4", ["x86_64", "x86_64_v2", "x86_64_v3", "x86_64_v4"]),
            ("znver4", ["x86_64", "x86_64_v2", "x86_64_v3", "x86_64_v4", "znver4"]),
        ):
            with self.subTest(tier=tier):
                names = [f"cachyos-{tier}", f"cachyos-core-{tier}",
                         f"cachyos-extra-{tier}", "cachyos"]
                data = {"tier": tier, "architectures": arch,
                        "required_repositories": names}
                result = repo.render(original, data)
                self.assertIn(f"Architecture = {' '.join(arch)}", result)
                self.assertIn("SigLevel = Required DatabaseOptional", result)
                self.assertLess(result.index("[cachyos]"), result.index("[core]"))
                self.assertEqual(result, repo.render(result, data))
                for name in names:
                    self.assertEqual(result.count(f"[{name}]"), 1)

    def test_preserves_compatible_v2_and_other_sections(self):
        original = ("[options]\nArchitecture = x86_64 x86_64_v2\n\n"
                    "[custom]\nServer = file:///own/repo\n")
        data = {"tier": "v3", "architectures": ["x86_64", "x86_64_v2", "x86_64_v3"],
                "required_repositories": ["cachyos-v3", "cachyos"]}
        result = repo.render(original, data)
        self.assertIn("Architecture = x86_64 x86_64_v2 x86_64_v3", result)
        self.assertIn("[custom]\nServer = file:///own/repo", result)

    def test_generic_cpu_still_receives_generic_cachyos_repository(self):
        data = {"tier": "arch", "architectures": ["x86_64"],
                "required_repositories": ["cachyos"]}
        result = repo.render("[options]\nArchitecture = auto\n[core]\nServer = test\n",
                             data)
        self.assertIn("Architecture = x86_64\n", result)
        self.assertIn("[cachyos]\nInclude = /etc/pacman.d/cachyos-mirrorlist",
                      result)
        self.assertEqual(result, repo.render(result, data))


class PackageManifestTests(unittest.TestCase):
    def test_all_selected_apps_and_real_manifests_have_no_blank_pacman_targets(self):
        selected, defaults = profiles.resolve_profile(
            ROOT, list(profiles.OPTIONAL), False
        )
        self.assertEqual(selected, set(profiles.OPTIONAL))
        packages = set(defaults)
        for name in ("sway", "foot", "fuzzel"):
            packages.update(profiles.read_packages(
                ROOT / f"desktop/{name}/packages.txt"
            ))
        packages.update(profiles.read_packages(ROOT / "apps/yazi/packages.txt"))
        packages.add("eos-settings-tui")
        aur = {"brave-origin-bin", "spotifast-bin", "youtfast", "zapfast-bin"}
        official = packages - {"eos-settings-tui"} - aur
        official.update({"base-devel", "linux-cachyos"})
        self.assertEqual(profiles.checked_packages(official, "official"),
                         sorted(official))
        self.assertEqual(profiles.checked_packages(packages, "verification"),
                         sorted(packages))
        self.assertNotIn("", official)
        self.assertNotIn("", packages)
        self.assertNotIn("", profiles.read_packages(
            ROOT / "desktop/sway/packages.txt"
        ))

    def test_blank_lines_and_comments_skip_but_malformed_names_fail(self):
        with tempfile.TemporaryDirectory() as root:
            manifest = Path(root) / "packages.txt"
            manifest.write_text("  base  \n\n  \t  \n# comment\n  sway\n")
            self.assertEqual(profiles.read_packages(manifest), {"base", "sway"})
            manifest.write_text("base\nbad package\n")
            with self.assertRaisesRegex(ValueError, "packages.txt:2"):
                profiles.read_packages(manifest)
            for value in ("", "  ", "base devel", " base"):
                with self.subTest(value=value), self.assertRaises(ValueError):
                    profiles.checked_packages({value}, "official")


class CpuTests(unittest.TestCase):
    def test_znver4_requires_flags_on_all_exposed_cpus_without_gcc(self):
        path = ROOT / "hardware/detect-cpu.py"
        native = Path.read_text
        cpu = ("vendor_id : AuthenticAMD\ncpu family : 25\n"
               "flags : avx512_bf16 avx512_vbmi2 avx512_vnni\n")
        def read_text(self, *args, **kwargs):
            return (cpu + "\n" + cpu) if str(self) == "/proc/cpuinfo" else native(
                self, *args, **kwargs
            )
        def loader(*args, **kwargs):
            return ("x86-64-v3 (supported, searched)\n"
                    "x86-64-v4 (supported, searched)\n")
        with mock.patch.object(Path, "read_text", read_text), \
             mock.patch("subprocess.check_output", side_effect=loader), \
             mock.patch.object(sys, "argv", ["detect-cpu.py"]):
            with contextlib.redirect_stdout(io.StringIO()) as capture:
                runpy.run_path(str(path), run_name="__main__")
            self.assertEqual(json.loads(capture.getvalue())["tier"], "znver4")
            cpu = cpu + "\n" + cpu.replace("avx512_vnni", "")
            with contextlib.redirect_stdout(io.StringIO()) as capture:
                runpy.run_path(str(path), run_name="__main__")
            self.assertEqual(json.loads(capture.getvalue())["tier"], "v4")


class PreflightTests(unittest.TestCase):
    def test_shared_filesystem_aggregates_build_and_system_space(self):
        with tempfile.TemporaryDirectory() as home:
            with mock.patch.object(preflight.shutil, "which", return_value="/bin/true"), \
                 mock.patch.object(preflight.socket, "create_connection") as network, \
                 mock.patch.object(preflight.shutil, "disk_usage") as usage, \
                 mock.patch.object(preflight, "existing_parent", return_value=Path(home)):
                network.return_value.__enter__.return_value = None
                usage.return_value.free = 8 * preflight.GIB
                with self.assertRaisesRegex(RuntimeError, "Insufficient space"):
                    preflight.check({"brave"}, Path(home))
                with self.assertRaisesRegex(RuntimeError, "Settings TUI"):
                    preflight.check(set(), Path(home), build_settings=True)
                usage.return_value.free = 20 * preflight.GIB
                preflight.check(set(), Path(home), build_settings=True)


class SettingsTests(unittest.TestCase):
    def test_brave_fragment_preserves_unrelated_personal_settings(self):
        with tempfile.TemporaryDirectory() as root:
            source, target, staged = (Path(root) / name for name in
                                      ("fragment.json", "Preferences", "staged"))
            source.write_text('{"brave": {"tabs": {"tree_tabs_enabled": true}}}')
            target.write_text('{"brave": {"tabs": {"other": 5}}, "personal": 1}')
            settings.merge_settings(source, target, staged, nested=True)
            self.assertEqual(json.loads(staged.read_text()), {
                "brave": {"tabs": {"other": 5, "tree_tabs_enabled": True}},
                "personal": 1
            })
            self.assertEqual(json.loads(target.read_text())["personal"], 1)


class BootTests(unittest.TestCase):
    def test_original_uki_location_is_reused_without_writes(self):
        with tempfile.TemporaryDirectory() as root:
            mount = Path(root)
            preset_dir = mount / "presets"
            preset_dir.mkdir()
            (preset_dir / "linux.preset").write_text(
                f'default_uki="{mount}/EFI/Linux/arch-linux.efi"\n'
            )
            real_path = Path

            def mapped(value):
                if value == "/etc/mkinitcpio.d":
                    return preset_dir
                return real_path(value)

            with mock.patch.object(boot, "Path", side_effect=mapped), \
                 mock.patch.object(boot, "root_file", return_value=True), \
                 mock.patch.object(boot, "output", side_effect=[
                     str(mount), str(mount), "Secure Boot: disabled"
                 ]), mock.patch.object(real_path, "is_mount", return_value=True), \
                 mock.patch.object(boot.shutil, "disk_usage") as usage:
                usage.return_value.free = 512 * 1024**2
                self.assertEqual(
                    boot.boot_plan(),
                    ("uki", mount / "EFI/Linux/arch-linux-cachyos.efi")
                )

    def test_secure_boot_blocks_unsigned_uki(self):
        with tempfile.TemporaryDirectory() as root:
            preset = Path(root) / "linux.preset"
            preset.write_text(f'default_uki="{root}/EFI/Linux/arch-linux.efi"\n')
            real_path = Path
            with mock.patch.object(boot, "Path", side_effect=lambda p:
                                   Path(root) if p == "/etc/mkinitcpio.d" else real_path(p)), \
                 mock.patch.object(boot, "root_file", return_value=True), \
                 mock.patch.object(boot, "output", side_effect=[
                     root, root, "Secure Boot: enabled"
                 ]), mock.patch.object(real_path, "is_mount", return_value=True):
                with self.assertRaisesRegex(RuntimeError, "Secure Boot"):
                    boot.boot_plan()


class AurTests(unittest.TestCase):
    def test_empty_aur_repository_stops_before_review_or_build(self):
        calls = []
        with tempfile.TemporaryDirectory() as root:
            def run(command, **kwargs):
                calls.append(command)
                return subprocess.CompletedProcess(command, 0)

            def check_output(command, **kwargs):
                if command[:2] == ["git", "rev-parse"]:
                    raise subprocess.CalledProcessError(128, command)
                raise AssertionError(command)

            with mock.patch.object(sys, "argv", ["build-aur.py", "youtfast", "--auto"]), \
                 mock.patch.object(Path, "home", return_value=Path(root)), \
                 mock.patch("os.geteuid", return_value=1000), \
                 mock.patch("subprocess.run", side_effect=run), \
                 mock.patch("subprocess.check_output", side_effect=check_output):
                with self.assertRaisesRegex(SystemExit, "youtfast.*no tiene commits"):
                    runpy.run_path(str(ROOT / "tools/build-aur.py"),
                                   run_name="__main__")
            self.assertFalse(any(command[0] in ("makepkg", "sudo")
                                 for command in calls))

    def test_reviewed_commit_builds_as_user_and_installs_verified_package(self):
        commit = "a" * 40
        calls = []
        with tempfile.TemporaryDirectory() as root:
            package = "brave-origin-bin"
            archive = Path(root) / f"{package}-1-1-x86_64.pkg.tar.zst"

            def run(command, **kwargs):
                calls.append(command)
                if command[:2] == ["git", "clone"]:
                    (Path(command[-1]) / ".git").mkdir()
                    (Path(command[-1]) / "PKGBUILD").write_text("pkgname=brave-origin-bin\n")
                    (Path(command[-1]) / "fix.patch").write_text("change\x1b[31m\n")
                    (Path(command[-1]) / "binary.dat").write_bytes(b"\0data")
                if command[:2] == ["makepkg", "--syncdeps"]:
                    archive.touch()
                return subprocess.CompletedProcess(command, 0)

            def check_output(command, **kwargs):
                if command[:2] == ["git", "rev-parse"]:
                    return commit
                if command[:2] == ["git", "ls-files"]:
                    return b"PKGBUILD\0fix.patch\0binary.dat\0"
                if command[:2] == ["git", "remote"]:
                    return f"https://aur.archlinux.org/{package}.git"
                if command[:2] == ["git", "ls-remote"]:
                    return f"{commit}\tHEAD\n"
                if command[:2] == ["git", "status"]:
                    return ""
                if command[:2] == ["makepkg", "--packagelist"]:
                    return str(archive)
                if command[:2] == ["pacman", "-Qp"]:
                    return f"{package} 1-1"
                raise AssertionError(command)

            with mock.patch.object(sys, "argv", ["build-aur.py", "brave", "--auto"]), \
                 mock.patch.object(Path, "home", return_value=Path(root)), \
                 mock.patch("os.geteuid", return_value=1000), \
                 mock.patch("builtins.input", return_value="SI"), \
                 mock.patch("subprocess.run", side_effect=run), \
                 mock.patch("subprocess.check_output", side_effect=check_output):
                with contextlib.redirect_stdout(io.StringIO()) as review:
                    with self.assertRaises(SystemExit) as exit_status:
                        runpy.run_path(str(ROOT / "tools/build-aur.py"),
                                       run_name="__main__")
                self.assertEqual(exit_status.exception.code, 0)
            self.assertIn(f"commit {commit}", review.getvalue())
            self.assertIn("pkgname=brave-origin-bin", review.getvalue())
            self.assertIn("--- fix.patch ---", review.getvalue())
            self.assertIn(r"\x1b", review.getvalue())
            self.assertNotIn("\x1b", review.getvalue())
            self.assertIn("SHA256", review.getvalue())
            self.assertIn(["makepkg", "--verifysource"], calls)
            self.assertIn(["git", "diff", "--quiet", "HEAD", "--"], calls)
            self.assertIn(["makepkg", "--syncdeps", "--cleanbuild"], calls)
            self.assertEqual(
                [command[:3] for command in calls if command[0] == "sudo"],
                [["sudo", "pacman", "-U"]]
            )
            for answer in ("", "yes", commit):
                with self.subTest(answer=answer):
                    calls.clear()
                    with mock.patch.object(sys, "argv", ["build-aur.py", "brave", "--auto"]), \
                         mock.patch.object(Path, "home", return_value=Path(root)), \
                         mock.patch("os.geteuid", return_value=1000), \
                         mock.patch("builtins.input", return_value=answer), \
                         mock.patch("subprocess.run", side_effect=run), \
                         mock.patch("subprocess.check_output", side_effect=check_output):
                        with self.assertRaises(SystemExit) as cancelled:
                            runpy.run_path(str(ROOT / "tools/build-aur.py"),
                                           run_name="__main__")
                        self.assertEqual(cancelled.exception.code, 3)
                    self.assertFalse(any(command[0] in ("makepkg", "sudo")
                                         for command in calls))
                    self.assertTrue(any((Path(root) / ".cache/eos/aur").glob(
                        f"{package}-*"
                    )))
                    if answer != "":
                        self.assertFalse(any(command[:2] == ["git", "clone"]
                                             for command in calls))

    def test_commit_changed_after_review_or_verification_never_builds(self):
        commit = "a" * 40
        with tempfile.TemporaryDirectory() as root:
            for changed_at in (2, 3, 4):
                with self.subTest(changed_at=changed_at):
                    calls = []
                    revisions = 0

                    def run(command, **kwargs):
                        calls.append(command)
                        if command[:2] == ["git", "clone"]:
                            (Path(command[-1]) / "PKGBUILD").write_text("pkgname=brave-origin-bin\n")
                        return subprocess.CompletedProcess(command, 0)

                    def check_output(command, **kwargs):
                        nonlocal revisions
                        if command[:2] == ["git", "rev-parse"]:
                            revisions += 1
                            return "b" * 40 if revisions == changed_at else commit
                        if command[:2] == ["git", "ls-files"]:
                            return b"PKGBUILD\0"
                        if command[:2] == ["git", "remote"]:
                            return "https://aur.archlinux.org/brave-origin-bin.git"
                        if command[:2] == ["git", "status"]:
                            return ""
                        raise AssertionError(command)

                    with mock.patch.object(sys, "argv", ["build-aur.py", "brave", "--auto"]), \
                         mock.patch.object(Path, "home", return_value=Path(root)), \
                         mock.patch("os.geteuid", return_value=1000), \
                         mock.patch("builtins.input", return_value="SI"), \
                         mock.patch("subprocess.run", side_effect=run), \
                         mock.patch("subprocess.check_output", side_effect=check_output):
                        with self.assertRaisesRegex(SystemExit, "changed|does not match"):
                            runpy.run_path(str(ROOT / "tools/build-aur.py"),
                                           run_name="__main__")
                    self.assertFalse(any(command[0] == "sudo" for command in calls))
                    self.assertEqual(
                        any(command[:2] == ["makepkg", "--syncdeps"]
                            for command in calls), changed_at == 4
                    )

    def test_tracked_files_changed_after_source_verification_never_build(self):
        calls = []
        with tempfile.TemporaryDirectory() as root:
            def run(command, **kwargs):
                calls.append(command)
                if command[:2] == ["git", "clone"]:
                    (Path(command[-1]) / "PKGBUILD").write_text(
                        "pkgname=brave-origin-bin\n"
                    )
                return subprocess.CompletedProcess(
                    command, 1 if command[:2] == ["git", "diff"] else 0
                )

            def check_output(command, **kwargs):
                if command[:2] == ["git", "rev-parse"]:
                    return "a" * 40
                if command[:2] == ["git", "ls-files"]:
                    return b"PKGBUILD\0"
                if command[:2] == ["git", "remote"]:
                    return "https://aur.archlinux.org/brave-origin-bin.git"
                if command[:2] == ["git", "status"]:
                    return ""
                raise AssertionError(command)

            with mock.patch.object(sys, "argv", ["build-aur.py", "brave", "--auto"]), \
                 mock.patch.object(Path, "home", return_value=Path(root)), \
                 mock.patch("os.geteuid", return_value=1000), \
                 mock.patch("builtins.input", return_value="SI"), \
                 mock.patch("subprocess.run", side_effect=run), \
                 mock.patch("subprocess.check_output", side_effect=check_output):
                with self.assertRaisesRegex(SystemExit, "tracked files changed"):
                    runpy.run_path(str(ROOT / "tools/build-aur.py"),
                                   run_name="__main__")
            self.assertIn(["makepkg", "--verifysource"], calls)
            self.assertFalse(any(command[:2] == ["makepkg", "--syncdeps"]
                                 or command[0] == "sudo" for command in calls))


class SettingsBuildTests(unittest.TestCase):
    def test_ignores_prebuilt_binary_and_compiles_separate_source_copy(self):
        with tempfile.TemporaryDirectory() as root:
            project, home = Path(root) / "project", Path(root) / "home"
            (project / "packaging/settings-tui").mkdir(parents=True)
            (project / "third_party/settings-tui").mkdir(parents=True)
            (project / "packaging/settings-tui/PKGBUILD").write_text(
                "pkgname=eos-settings-tui\n"
            )
            (project / "third_party/settings-tui/Cargo.toml").write_text("[package]\n")
            prebuilt = project / "packaging/settings-tui/old.pkg.tar.zst"
            prebuilt.touch()
            calls = []

            def run(command, **kwargs):
                calls.append((command, kwargs))
                if command[0] == "makepkg":
                    (kwargs["cwd"] / "new.pkg.tar.zst").touch()
                return subprocess.CompletedProcess(command, 0)

            def check_output(command, **kwargs):
                if command[0] == "makepkg":
                    return "new.pkg.tar.zst\n"
                if command[:2] == ["pacman", "-Qp"]:
                    return "eos-settings-tui 1-1\n"
                raise AssertionError(command)

            with mock.patch("subprocess.run", side_effect=run), \
                 mock.patch("subprocess.check_output", side_effect=check_output):
                settings_build.build(project, home)
            self.assertNotEqual(calls[0][1]["cwd"], prebuilt.parent)
            self.assertEqual(calls[-1][0][:3], ["sudo", "pacman", "-U"])
            self.assertNotIn(str(prebuilt), calls[-1][0])
            self.assertTrue(prebuilt.exists())


class ServiceTests(unittest.TestCase):
    def test_preserves_existing_network_manager(self):
        with tempfile.TemporaryDirectory() as root:
            real_path = Path
            def mapped(value):
                return real_path(root) if value == "/sys/class/bluetooth" else real_path(value)
            with mock.patch.object(system_setup, "Path", side_effect=mapped), \
                 mock.patch.object(system_setup, "service_state",
                                   side_effect=lambda action, name:
                                   name == "systemd-networkd.service"), \
                 mock.patch("subprocess.run") as run:
                system_setup.configure_services()
                run.assert_not_called()

    def test_enables_services_only_when_unmanaged_hardware_is_present(self):
        with tempfile.TemporaryDirectory() as root:
            real_path = Path
            (real_path(root) / "hci0").mkdir()
            def mapped(value):
                return real_path(root) if value == "/sys/class/bluetooth" else real_path(value)
            with mock.patch.object(system_setup, "Path", side_effect=mapped), \
                 mock.patch.object(system_setup, "service_state", return_value=False), \
                 mock.patch("subprocess.run") as run:
                system_setup.configure_services()
                self.assertEqual([call.args[0] for call in run.call_args_list], [
                    ["sudo", "systemctl", "enable", "NetworkManager.service"],
                    ["sudo", "systemctl", "enable", "bluetooth.service"],
                ])


class DesktopTests(unittest.TestCase):
    @unittest.skipUnless(shutil.which("sway"), "Sway validator unavailable")
    def test_original_sway_config_and_shortcuts_parse(self):
        original = ROOT / "desktop/sway/config"
        config = original.read_text().replace(
            "@EOS_HOME@/.local/share/eos/wallpapers/eos_ascii_small.png",
            str(ROOT / "assets/wallpapers/eos_ascii_small.png")
        ).replace(
            "include ~/.config/sway/keybindings",
            f"include {ROOT / 'desktop/sway/keybindings'}"
        )
        with tempfile.TemporaryDirectory() as root:
            candidate = Path(root) / "config"
            candidate.write_text(config)
            result = subprocess.run(
                ["sway", "--validate", "--config", str(candidate)],
                capture_output=True, text=True
            )
            self.assertEqual(result.returncode, 0,
                             result.stdout + result.stderr)


if __name__ == "__main__":
    unittest.main()
