from __future__ import annotations

import sys
from pathlib import Path

import gi

gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

from gi.repository import Adw, Gio, GLib  # noqa: E402

from appimage_installer import APP_ID, APP_NAME  # noqa: E402
from appimage_installer.window import MainWindow  # noqa: E402


class Application(Adw.Application):
    def __init__(self) -> None:
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_OPEN)
        GLib.set_prgname(APP_ID)
        GLib.set_application_name(APP_NAME)
        self.connect("activate", self._on_activate)
        self.connect("open", self._on_open)

    def _ensure_window(self) -> MainWindow:
        window = self.props.active_window
        if window is None:
            window = MainWindow(application=self)
        return window

    def _on_activate(self, _app) -> None:
        self._ensure_window().present()

    def _on_open(self, _app, files, _hint) -> None:
        window = self._ensure_window()
        window.present()
        for gio_file in files:
            path = gio_file.get_path()
            if path:
                window.open_appimage(Path(path))
                break


def main(argv: list[str] | None = None) -> int:
    app = Application()
    return app.run(argv if argv is not None else sys.argv)
