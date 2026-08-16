import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from appimage_installer.core.desktop import parse_desktop_text, quote_exec_path, write_desktop_file, parse_desktop_file, DesktopEntry


class DesktopTests(unittest.TestCase):
    def test_parse_ignores_localized_keys(self) -> None:
        text = """
[Desktop Entry]
Name=Krita
Name[de]=Krita Malen
Comment=Painting
Exec=krita %F
Icon=krita
Categories=Graphics;2DGraphics;
Terminal=false
"""
        entry = parse_desktop_text(text)
        self.assertEqual(entry.name, "Krita")
        self.assertEqual(entry.categories, ["Graphics", "2DGraphics"])
        self.assertEqual(entry.field_codes, "%F")

    def test_roundtrip(self) -> None:
        entry = DesktopEntry(
            name="Demo",
            comment="Hello",
            exec='"/tmp/My App.AppImage" %U',
            icon="/tmp/icon.png",
            categories=["Utility"],
            extra={"X-AppImageInstaller-Managed": "true"},
        )
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "demo.desktop"
            write_desktop_file(path, entry)
            loaded = parse_desktop_file(path)
            self.assertEqual(loaded.name, "Demo")
            self.assertEqual(loaded.extra["X-AppImageInstaller-Managed"], "true")

    def test_quote_exec_path(self) -> None:
        self.assertEqual(quote_exec_path("/tmp/app.AppImage"), "/tmp/app.AppImage")
        self.assertEqual(quote_exec_path("/tmp/My App.AppImage"), '"/tmp/My App.AppImage"')

    def test_window_identity_prefers_reverse_dns(self) -> None:
        from appimage_installer.core.desktop import window_identity

        entry = DesktopEntry(name="T3 Code", startup_wm_class="", icon="t3-code")
        self.assertEqual(
            window_identity(entry, "org.haskell.example.desktop", "fallback"),
            "org.haskell.example",
        )

    def test_window_identity_uses_startup_wm_class(self) -> None:
        from appimage_installer.core.desktop import window_identity

        entry = DesktopEntry(name="T3 Code", startup_wm_class="org.haskell.example")
        self.assertEqual(
            window_identity(entry, "t3-code.desktop", "fallback"),
            "org.haskell.example",
        )

    def test_electron_app_uses_desktop_suffix(self) -> None:
        from appimage_installer.core.desktop import identity_aliases, window_identity

        entry = DesktopEntry(
            name="bb",
            comment="macOS and Linux Electron shell for bb",
            exec="AppRun --no-sandbox %U",
            icon="bb",
            startup_wm_class="bb",
        )
        self.assertEqual(window_identity(entry, "bb.desktop", "fallback"), "bb-desktop")
        self.assertEqual(identity_aliases("bb-desktop", entry, "bb.desktop"), ["bb"])


if __name__ == "__main__":
    unittest.main()
