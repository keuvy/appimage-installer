import os
import pwd
from pathlib import Path

from appimage_installer import APP_ID
from appimage_installer.host import running_in_flatpak


def home() -> Path:
    env_home = Path(os.environ.get("HOME", str(Path.home())))
    if running_in_flatpak() and _is_flatpak_sandbox_home(env_home, os.environ.get("FLATPAK_ID", "")):
        return _passwd_home() or env_home
    return env_home


def applications_dir() -> Path:
    return home() / "Applications"


def data_home() -> Path:
    xdg = os.environ.get("XDG_DATA_HOME")
    if running_in_flatpak() and _is_flatpak_data_dir(xdg, os.environ.get("FLATPAK_ID", "")):
        return home() / ".local" / "share"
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


def _passwd_home() -> Path | None:
    try:
        return Path(pwd.getpwuid(os.getuid()).pw_dir)
    except (KeyError, OSError):
        return None


def _is_flatpak_sandbox_home(path: Path, app_id: str) -> bool:
    if not app_id:
        return ".var/app" in path.as_posix()
    return path.name == app_id and path.parent.name == "app" and path.parent.parent.name == ".var"


def _is_flatpak_data_dir(xdg: str | None, app_id: str) -> bool:
    if not xdg:
        return True
    path = Path(xdg)
    if app_id:
        return path.name == "data" and path.parent.name == app_id and path.parent.parent.name == "app" and path.parent.parent.parent.name == ".var"
    return path.name == "data" and ".var/app" in path.as_posix()
