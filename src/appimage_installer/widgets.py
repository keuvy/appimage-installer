from __future__ import annotations

from pathlib import Path

from gi.repository import GdkPixbuf, Gtk


def icon_image(path: Path | None, size: int) -> Gtk.Image:
    if path is not None and path.exists():
        try:
            pixbuf = GdkPixbuf.Pixbuf.new_from_file_at_scale(str(path), size, size, True)
            image = Gtk.Image.new_from_pixbuf(pixbuf)
            image.set_pixel_size(size)
            return image
        except Exception:
            pass
    image = Gtk.Image.new_from_icon_name("application-x-executable")
    image.set_pixel_size(size)
    return image
