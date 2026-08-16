import os
from pathlib import Path

from appimage_installer import APP_ID


def home() -> Path:
    return Path(os.environ.get("HOME", str(Path.home())))


def applications_dir() -> Path:
    return home() / "Applications"


def data_home() -> Path:
    xdg = os.environ.get("XDG_DATA_HOME")
    if xdg:
        return Path(xdg)
    return home() / ".local" / "share"


def config_home() -> Path:
    return home() / ".config"


def desktop_dir() -> Path:
    return data_home() / "applications"


def icons_root() -> Path:
    return data_home() / "icons" / "hicolor"


def app_data_dir() -> Path:
    return data_home() / APP_ID


def wrappers_dir() -> Path:
    return app_data_dir() / "wrappers"


def sandbox_homes_dir() -> Path:
    return app_data_dir() / "sandbox-homes"


def ensure_user_dirs() -> None:
    for path in (
        applications_dir(),
        desktop_dir(),
        icons_root(),
        wrappers_dir(),
        sandbox_homes_dir(),
    ):
        path.mkdir(parents=True, exist_ok=True)
