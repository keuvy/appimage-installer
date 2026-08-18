from __future__ import annotations

import re
import shutil
from dataclasses import dataclass, field
from pathlib import Path

from appimage_installer import DESKTOP_ID_KEY, DESKTOP_MARK
from appimage_installer import paths
from appimage_installer.host import run_host
from appimage_installer.core.desktop import (
    DesktopEntry,
    identity_aliases,
    parse_desktop_file,
    quote_exec_path,
    window_identity,
    write_desktop_file,
)
from appimage_installer.core.extract import InspectedAppImage
from appimage_installer.core.sandbox import SandboxOptions, parse_sandbox_extra, sandbox_to_extra, write_wrapper


@dataclass
class InstallRequest:
    inspected: InspectedAppImage
    name: str
    comment: str
    categories: list[str]
    sandbox: SandboxOptions = field(default_factory=SandboxOptions)
    replace_id: str | None = None


@dataclass
class InstalledApp:
    app_id: str
    name: str
    comment: str
    version: str
    categories: list[str]
    desktop_path: Path
    appimage_path: Path
    icon_path: Path | None
    update_info: str
    sha256: str
    sandbox: SandboxOptions
    wrapper_path: Path
    aliases: list[str] = field(default_factory=list)

    @property
    def exec_path(self) -> Path:
        return self.wrapper_path if self.wrapper_path.exists() else self.appimage_path


def list_installed() -> list[InstalledApp]:
    paths.ensure_user_dirs()
    apps: list[InstalledApp] = []
    for desktop_path in sorted(paths.desktop_dir().glob("*.desktop")):
        try:
            entry = parse_desktop_file(desktop_path)
        except OSError:
            continue
        if entry.extra.get(DESKTOP_MARK, "").lower() != "true":
            continue
        if entry.no_display or entry.extra.get("X-AppImageInstaller-Alias", "").lower() == "true":
            continue
        app_id = entry.extra.get(DESKTOP_ID_KEY) or desktop_path.stem
        appimage = Path(entry.extra.get("X-AppImageInstaller-Target", ""))
        if not appimage:
            appimage = _appimage_from_exec(entry.exec)
        stored_icon = entry.extra.get("X-AppImageInstaller-Icon", "")
        icon = Path(stored_icon) if stored_icon else None
        if icon is None or not icon.exists():
            icon = Path(entry.icon) if entry.icon.startswith("/") else None
            if icon and not icon.exists():
                icon = None
        wrapper_raw = entry.extra.get("X-AppImageInstaller-Wrapper", "")
        apps.append(
            InstalledApp(
                app_id=app_id,
                name=entry.name or app_id,
                comment=entry.comment,
                version=entry.extra.get("X-AppImage-Version", ""),
                categories=entry.categories,
                desktop_path=desktop_path,
                appimage_path=appimage,
                icon_path=icon,
                update_info=entry.extra.get("X-AppImageInstaller-UpdateInfo", ""),
                sha256=entry.extra.get("X-AppImageInstaller-Sha256", ""),
                sandbox=parse_sandbox_extra(entry.extra),
                wrapper_path=Path(wrapper_raw) if wrapper_raw else Path(),
                aliases=_split_aliases(entry.extra.get("X-AppImageInstaller-Aliases", "")),
            )
        )
    apps.sort(key=lambda app: app.name.lower())
    return apps


def find_installed(app_id: str) -> InstalledApp | None:
    for app in list_installed():
        if app.app_id == app_id:
            return app
    return None


def install_app(request: InstallRequest) -> InstalledApp:
    paths.ensure_user_dirs()
    inspected = request.inspected
    fallback_id = _make_app_id(request.name, inspected.sha256)
    app_id = request.replace_id or window_identity(inspected.desktop, inspected.desktop_name, fallback_id)
    previous = find_installed(request.replace_id) if request.replace_id else _find_by_hash(inspected.sha256)
    aliases = identity_aliases(app_id, inspected.desktop, inspected.desktop_name)

    dest_appimage = paths.applications_dir() / f"{app_id}.AppImage"
    if inspected.source.resolve() != dest_appimage.resolve():
        shutil.copy2(inspected.source, dest_appimage)
    dest_appimage.chmod(dest_appimage.stat().st_mode | 0o111)

    icon_name, icon_dest = _install_icon(app_id, inspected.icon_path, inspected.desktop.icon, aliases)
    wrapper = write_wrapper(app_id, dest_appimage, request.sandbox)
    field_codes = inspected.desktop.field_codes or "%F"
    wm_class = app_id
    extra = {
        DESKTOP_MARK: "true",
        DESKTOP_ID_KEY: app_id,
        "X-AppImage-Version": inspected.version,
        "X-AppImageInstaller-Target": str(dest_appimage),
        "X-AppImageInstaller-Wrapper": str(wrapper),
        "X-AppImageInstaller-UpdateInfo": inspected.update_info,
        "X-AppImageInstaller-Sha256": inspected.sha256,
        "X-AppImageInstaller-SourceName": inspected.source.name,
        "X-AppImageInstaller-Icon": str(icon_dest) if icon_dest else "",
        "X-AppImageInstaller-Aliases": ";".join(aliases),
        **sandbox_to_extra(request.sandbox),
    }
    entry = DesktopEntry(
        name=request.name.strip() or inspected.name,
        comment=request.comment.strip(),
        exec=f"{quote_exec_path(str(wrapper))} {field_codes}".strip(),
        icon=icon_name,
        categories=request.categories or ["Utility"],
        terminal=inspected.desktop.terminal,
        startup_wm_class=wm_class,
        mime_types=inspected.desktop.mime_types,
        extra=extra,
    )
    desktop_path = paths.desktop_dir() / f"{app_id}.desktop"
    write_desktop_file(desktop_path, entry)
    desktop_path.chmod(0o755)
    written = {desktop_path, dest_appimage, wrapper, icon_dest}
    for alias in aliases:
        alias_entry = DesktopEntry(
            name=entry.name,
            comment=entry.comment,
            exec=entry.exec,
            icon=alias,
            categories=entry.categories,
            terminal=entry.terminal,
            startup_wm_class=alias,
            mime_types=entry.mime_types,
            no_display=True,
            extra={**extra, "X-AppImageInstaller-Alias": "true"},
        )
        alias_path = paths.desktop_dir() / f"{alias}.desktop"
        write_desktop_file(alias_path, alias_entry)
        alias_path.chmod(0o755)
        written.add(alias_path)
    _refresh_icon_cache()
    if previous is not None:
        _remove_replaced(previous, keep=written)
    return InstalledApp(
        app_id=app_id,
        name=entry.name,
        comment=entry.comment,
        version=inspected.version,
        categories=entry.categories,
        desktop_path=desktop_path,
        appimage_path=dest_appimage,
        icon_path=icon_dest,
        update_info=inspected.update_info,
        sha256=inspected.sha256,
        sandbox=request.sandbox,
        wrapper_path=wrapper,
        aliases=aliases,
    )


def update_installed(app: InstalledApp, *, name: str | None = None, comment: str | None = None, categories: list[str] | None = None, sandbox: SandboxOptions | None = None) -> InstalledApp:
    entry = parse_desktop_file(app.desktop_path)
    if name is not None:
        entry.name = name.strip() or entry.name
    if comment is not None:
        entry.comment = comment.strip()
    if categories is not None:
        entry.categories = categories or ["Utility"]
    if sandbox is not None:
        entry.extra.update(sandbox_to_extra(sandbox))
        wrapper = write_wrapper(app.app_id, app.appimage_path, sandbox)
        field_codes = entry.field_codes or "%F"
        entry.exec = f"{quote_exec_path(str(wrapper))} {field_codes}".strip()
        entry.extra["X-AppImageInstaller-Wrapper"] = str(wrapper)
        app.sandbox = sandbox
        app.wrapper_path = wrapper
    write_desktop_file(app.desktop_path, entry)
    app.name = entry.name
    app.comment = entry.comment
    app.categories = entry.categories
    return app


def uninstall_app(app: InstalledApp) -> None:
    extra_desktops = [paths.desktop_dir() / f"{alias}.desktop" for alias in app.aliases]
    extra_icons = _alias_icon_paths(app)
    for path in (app.desktop_path, app.wrapper_path, app.icon_path, app.appimage_path, *extra_desktops, *extra_icons):
        if path and path.is_file():
            path.unlink()
    sandbox_home = paths.sandbox_homes_dir() / app.app_id
    shutil.rmtree(sandbox_home, ignore_errors=True)


def _install_icon(app_id: str, icon_path: Path | None, original_icon: str = "", aliases: list[str] | None = None) -> tuple[str, Path | None]:
    if icon_path is None or not icon_path.exists():
        return "application-x-executable", None
    suffix = icon_path.suffix.lower()
    if suffix not in {".png", ".svg", ".xpm"}:
        suffix = ".png"
    names = [app_id]
    original = Path(original_icon).stem if original_icon and not original_icon.startswith("/") else ""
    for name in [original, *(aliases or [])]:
        if name and name not in names:
            names.append(name)
    dest: Path | None = None
    for name in names:
        if suffix == ".svg":
            candidate = paths.icons_root() / "scalable" / "apps" / f"{name}.svg"
        else:
            candidate = paths.icons_root() / "256x256" / "apps" / f"{name}{suffix}"
        candidate.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(icon_path, candidate)
        if dest is None:
            dest = candidate
    return app_id, dest


def _alias_icon_paths(app: InstalledApp) -> list[Path]:
    found: list[Path] = []
    for alias in app.aliases:
        for relative in (
            paths.icons_root() / "256x256" / "apps" / f"{alias}.png",
            paths.icons_root() / "scalable" / "apps" / f"{alias}.svg",
        ):
            found.append(relative)
    return found


def _remove_replaced(previous: InstalledApp, keep: set[Path | None]) -> None:
    kept = {path.resolve() for path in keep if path}
    extra = [paths.desktop_dir() / f"{alias}.desktop" for alias in previous.aliases]
    extra.extend(_alias_icon_paths(previous))
    for path in (previous.desktop_path, previous.wrapper_path, previous.icon_path, previous.appimage_path, *extra):
        if path and path.exists() and path.is_file() and path.resolve() not in kept:
            path.unlink()


def _refresh_icon_cache() -> None:
    run_host(
        ["update-desktop-database", str(paths.desktop_dir())],
        check=False,
        capture_output=True,
    )
    for command in ("gtk4-update-icon-cache", "gtk-update-icon-cache"):
        result = run_host(
            [command, "-f", "-t", str(paths.icons_root())],
            check=False,
            capture_output=True,
        )
        if result.returncode == 0:
            return


def _make_app_id(name: str, sha256: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-") or "app"
    slug = slug[:48]
    return f"{slug}-{sha256[:8]}"


def _find_by_hash(sha256: str) -> InstalledApp | None:
    if not sha256:
        return None
    for app in list_installed():
        if app.sha256 == sha256:
            return app
    return None


def _split_aliases(value: str) -> list[str]:
    return [part for part in value.split(";") if part]


def _appimage_from_exec(exec_line: str) -> Path:
    match = re.search(r'(?:^| )("(?:\\.|[^"])+"|\S+)', exec_line)
    if not match:
        return Path()
    token = match.group(1)
    if token.startswith('"') and token.endswith('"'):
        token = token[1:-1].replace('\\"', '"').replace("\\\\", "\\")
    return Path(token)
