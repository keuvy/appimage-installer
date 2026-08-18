import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from appimage_installer import host, paths


class HostTests(unittest.TestCase):
    def test_host_command_is_unchanged_outside_flatpak(self) -> None:
        with patch.object(host, "running_in_flatpak", return_value=False):
            self.assertEqual(host.host_command(["gtk-launch", "demo"]), ["gtk-launch", "demo"])

    def test_host_command_uses_flatpak_spawn(self) -> None:
        with patch.object(host, "running_in_flatpak", return_value=True):
            self.assertEqual(
                host.host_command(["/tmp/wrapper.sh"]),
                ["flatpak-spawn", "--host", "/tmp/wrapper.sh"],
            )


class PathsTests(unittest.TestCase):
    def test_honors_home_and_xdg_data_home(self) -> None:
        with TemporaryDirectory() as tmp:
            env = {
                "HOME": tmp,
                "XDG_DATA_HOME": str(Path(tmp) / "data"),
            }
            with patch.dict(os.environ, env, clear=False):
                os.environ.pop("FLATPAK_ID", None)
                self.assertEqual(paths.home(), Path(tmp))
                self.assertEqual(paths.data_home(), Path(tmp) / "data")
                self.assertEqual(paths.applications_dir(), Path(tmp) / "Applications")
                self.assertEqual(paths.desktop_dir(), Path(tmp) / "data" / "applications")

    def test_detects_flatpak_sandbox_home(self) -> None:
        sandbox = Path("/home/me/.var/app/io.github.keuvy.AppImageInstaller")
        self.assertTrue(paths._is_flatpak_sandbox_home(sandbox, "io.github.keuvy.AppImageInstaller"))
        self.assertFalse(paths._is_flatpak_sandbox_home(Path("/tmp/pytest-home"), "io.github.keuvy.AppImageInstaller"))

    def test_flatpak_ignores_sandbox_xdg_data_home(self) -> None:
        host_home = Path("/home/me")
        sandbox_data = host_home / ".var" / "app" / "io.github.keuvy.AppImageInstaller" / "data"
        env = {
            "HOME": str(host_home),
            "FLATPAK_ID": "io.github.keuvy.AppImageInstaller",
            "XDG_DATA_HOME": str(sandbox_data),
        }
        with (
            patch.dict(os.environ, env, clear=False),
            patch.object(paths, "running_in_flatpak", return_value=True),
        ):
            self.assertEqual(paths.home(), host_home)
            self.assertEqual(paths.data_home(), host_home / ".local" / "share")
            self.assertEqual(paths.applications_dir(), host_home / "Applications")
            self.assertEqual(paths.desktop_dir(), host_home / ".local" / "share" / "applications")

    def test_flatpak_remapped_home_uses_passwd(self) -> None:
        sandbox_home = Path("/home/me/.var/app/io.github.keuvy.AppImageInstaller")
        host_home = Path("/home/me")
        env = {
            "HOME": str(sandbox_home),
            "FLATPAK_ID": "io.github.keuvy.AppImageInstaller",
            "XDG_DATA_HOME": str(sandbox_home / "data"),
        }
        with (
            patch.dict(os.environ, env, clear=False),
            patch.object(paths, "running_in_flatpak", return_value=True),
            patch.object(paths, "_passwd_home", return_value=host_home),
        ):
            self.assertEqual(paths.home(), host_home)
            self.assertEqual(paths.data_home(), host_home / ".local" / "share")


if __name__ == "__main__":
    unittest.main()
