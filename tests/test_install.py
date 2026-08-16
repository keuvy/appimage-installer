import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from appimage_installer.core.desktop import DesktopEntry
from appimage_installer.core.extract import InspectedAppImage
from appimage_installer.core.install import InstallRequest, install_app, list_installed, uninstall_app
from appimage_installer.core.sandbox import SandboxOptions


class InstallTests(unittest.TestCase):
    def test_install_list_uninstall(self) -> None:
        with TemporaryDirectory() as tmp:
            os.environ["HOME"] = tmp
            os.environ["XDG_DATA_HOME"] = str(Path(tmp) / ".local" / "share")
            source = Path(tmp) / "Demo.AppImage"
            source.write_bytes(b"demo")
            workdir = Path(tmp) / "work"
            workdir.mkdir()
            inspected = InspectedAppImage(
                source=source,
                sha256="abcd1234" * 8,
                appimage_type=2,
                payload="squashfs",
                desktop=DesktopEntry(name="Demo", comment="Test", exec="demo %F", categories=["Utility"]),
                desktop_name="demo.desktop",
                icon_path=None,
                version="1.0",
                update_info="",
                workdir=workdir,
            )
            installed = install_app(
                InstallRequest(
                    inspected=inspected,
                    name="Demo App",
                    comment="A test",
                    categories=["Utility", "Development"],
                    sandbox=SandboxOptions(enabled=False),
                )
            )
            apps = list_installed()
            self.assertEqual(len(apps), 1)
            self.assertEqual(apps[0].name, "Demo App")
            self.assertTrue(installed.appimage_path.exists())
            self.assertTrue(installed.desktop_path.exists())
            uninstall_app(apps[0])
            self.assertEqual(list_installed(), [])
            self.assertFalse(installed.appimage_path.exists())

    def test_desktop_file_uses_app_id_for_dock_matching(self) -> None:
        with TemporaryDirectory() as tmp:
            os.environ["HOME"] = tmp
            os.environ["XDG_DATA_HOME"] = str(Path(tmp) / ".local" / "share")
            source = Path(tmp) / "T3.AppImage"
            source.write_bytes(b"demo")
            workdir = Path(tmp) / "work"
            workdir.mkdir()
            inspected = InspectedAppImage(
                source=source,
                sha256="ffff1234" * 8,
                appimage_type=2,
                payload="squashfs",
                desktop=DesktopEntry(name="T3 Code", comment="Editor", exec="t3 %F", categories=["Development"]),
                desktop_name="org.haskell.example.desktop",
                icon_path=None,
                version="0.0.33",
                update_info="",
                workdir=workdir,
            )
            installed = install_app(
                InstallRequest(
                    inspected=inspected,
                    name="T3 Code",
                    comment="Editor",
                    categories=["Development"],
                    sandbox=SandboxOptions(enabled=False),
                )
            )
            self.assertEqual(installed.desktop_path.name, "org.haskell.example.desktop")
            text = installed.desktop_path.read_text(encoding="utf-8")
            self.assertIn("StartupWMClass=org.haskell.example", text)
            self.assertIn("Name=T3 Code", text)

    def test_electron_desktop_uses_wayland_app_id(self) -> None:
        with TemporaryDirectory() as tmp:
            os.environ["HOME"] = tmp
            os.environ["XDG_DATA_HOME"] = str(Path(tmp) / ".local" / "share")
            source = Path(tmp) / "bb.AppImage"
            source.write_bytes(b"demo")
            workdir = Path(tmp) / "work"
            workdir.mkdir()
            inspected = InspectedAppImage(
                source=source,
                sha256="bbbb1234" * 8,
                appimage_type=2,
                payload="squashfs",
                desktop=DesktopEntry(
                    name="bb",
                    comment="macOS and Linux Electron shell for bb",
                    exec="AppRun --no-sandbox %U",
                    icon="bb",
                    startup_wm_class="bb",
                    categories=["Development"],
                ),
                desktop_name="bb.desktop",
                icon_path=None,
                version="0.38.0",
                update_info="",
                workdir=workdir,
            )
            installed = install_app(
                InstallRequest(
                    inspected=inspected,
                    name="bb",
                    comment=inspected.desktop.comment,
                    categories=["Development"],
                    sandbox=SandboxOptions(enabled=False),
                )
            )
            self.assertEqual(installed.desktop_path.name, "bb-desktop.desktop")
            text = installed.desktop_path.read_text(encoding="utf-8")
            self.assertIn("StartupWMClass=bb-desktop", text)
            self.assertIn("Name=bb", text)
            alias = Path(tmp) / ".local" / "share" / "applications" / "bb.desktop"
            self.assertTrue(alias.exists())
            alias_text = alias.read_text(encoding="utf-8")
            self.assertIn("NoDisplay=true", alias_text)
            self.assertEqual(len(list_installed()), 1)


if __name__ == "__main__":
    unittest.main()
