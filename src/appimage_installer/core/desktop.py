from __future__ import annotations

import re
from dataclasses import dataclass, field
from pathlib import Path


STANDARD_CATEGORIES = [
    "AudioVideo",
    "Audio",
    "Video",
    "Development",
    "Education",
    "Game",
    "Graphics",
    "Network",
    "Office",
    "Science",
    "Settings",
    "System",
    "Utility",
]


@dataclass
class DesktopEntry:
    name: str = ""
    comment: str = ""
    exec: str = ""
    icon: str = ""
    categories: list[str] = field(default_factory=list)
    terminal: bool = False
    startup_wm_class: str = ""
    mime_types: list[str] = field(default_factory=list)
    no_display: bool = False
    extra: dict[str, str] = field(default_factory=dict)

    @property
    def field_codes(self) -> str:
        match = re.search(r"(?:\s+%[fFuUdDnNickvm]+)+$", self.exec)
        if not match:
            return ""
        return match.group(0).strip()


def parse_desktop_text(text: str) -> DesktopEntry:
    values: dict[str, str] = {}
    in_entry = False
    for raw in text.splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("[") and line.endswith("]"):
            in_entry = line == "[Desktop Entry]"
            continue
        if not in_entry or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        if "[" in key:
            continue
        values.setdefault(key, value.strip())

    categories = _split_desktop_list(values.pop("Categories", ""))
    mime_types = _split_desktop_list(values.pop("MimeType", ""))
    name = values.pop("Name", "")
    comment = values.pop("Comment", "")
    exec_line = values.pop("Exec", "")
    icon = values.pop("Icon", "")
    terminal = values.pop("Terminal", "false").lower() in {"1", "true", "yes"}
    wm_class = values.pop("StartupWMClass", "")
    no_display = values.pop("NoDisplay", "false").lower() in {"1", "true", "yes"}
    values.pop("Type", None)
    values.pop("Version", None)
    return DesktopEntry(
        name=name,
        comment=comment,
        exec=exec_line,
        icon=icon,
        categories=categories,
        terminal=terminal,
        startup_wm_class=wm_class,
        mime_types=mime_types,
        no_display=no_display,
        extra=values,
    )


def parse_desktop_file(path) -> DesktopEntry:
    return parse_desktop_text(path.read_text(encoding="utf-8", errors="replace"))


def write_desktop_file(path, entry: DesktopEntry) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    lines = [
        "[Desktop Entry]",
        "Type=Application",
        "Version=1.0",
        f"Name={entry.name}",
    ]
    if entry.comment:
        lines.append(f"Comment={entry.comment}")
    lines.append(f"Exec={entry.exec}")
    if entry.icon:
        lines.append(f"Icon={entry.icon}")
    lines.append(f"Terminal={'true' if entry.terminal else 'false'}")
    if entry.categories:
        lines.append("Categories=" + ";".join(_unique(entry.categories)) + ";")
    if entry.mime_types:
        lines.append("MimeType=" + ";".join(_unique(entry.mime_types)) + ";")
    if entry.startup_wm_class:
        lines.append(f"StartupWMClass={entry.startup_wm_class}")
    if entry.no_display:
        lines.append("NoDisplay=true")
    lines.append("StartupNotify=true")
    for key in sorted(entry.extra):
        if key in {"Type", "Version", "Name", "Comment", "Exec", "Icon", "Terminal", "Categories", "StartupWMClass", "NoDisplay"}:
            continue
        lines.append(f"{key}={entry.extra[key]}")
    lines.append("")
    path.write_text("\n".join(lines), encoding="utf-8")


def quote_exec_path(path: str) -> str:
    if any(ch in path for ch in ' \t"\'\\'):
        escaped = path.replace("\\", "\\\\").replace('"', '\\"')
        return f'"{escaped}"'
    return path


def window_identity(desktop: DesktopEntry, desktop_name: str, fallback: str) -> str:
    """Return the id GNOME/KDE use to match a running window to a .desktop file."""
    icon_stem = ""
    if desktop.icon and not desktop.icon.startswith("/"):
        icon_stem = Path(desktop.icon).stem
    candidates = [desktop.startup_wm_class, Path(desktop_name).stem, icon_stem]
    for candidate in candidates:
        cleaned = candidate.strip()
        if _looks_like_app_id(cleaned):
            return cleaned
    base = fallback
    for candidate in candidates:
        cleaned = candidate.strip()
        if cleaned:
            base = cleaned.replace(" ", "-")
            break
    if is_electron_app(desktop) and _needs_electron_desktop_suffix(base):
        return f"{base}-desktop"
    return base


def identity_aliases(primary: str, desktop: DesktopEntry, desktop_name: str) -> list[str]:
    icon_stem = ""
    if desktop.icon and not desktop.icon.startswith("/"):
        icon_stem = Path(desktop.icon).stem
    aliases: list[str] = []
    for raw in (desktop.startup_wm_class, Path(desktop_name).stem, icon_stem):
        cleaned = raw.strip().replace(" ", "-")
        if cleaned and cleaned != primary and cleaned not in aliases:
            aliases.append(cleaned)
    return aliases


def is_electron_app(desktop: DesktopEntry) -> bool:
    blob = f"{desktop.exec} {desktop.comment}".lower()
    return "--no-sandbox" in blob or "electron" in blob


def _needs_electron_desktop_suffix(value: str) -> bool:
    if not value or _looks_like_app_id(value):
        return False
    return not value.endswith("-desktop")


def _looks_like_app_id(value: str) -> bool:
    if value.count(".") < 2 or value.startswith("."):
        return False
    return all(part and part[0].isalnum() for part in value.split("."))


def _split_desktop_list(value: str) -> list[str]:
    return [part for part in value.split(";") if part]


def _unique(values: list[str]) -> list[str]:
    seen: set[str] = set()
    result: list[str] = []
    for value in values:
        if value not in seen:
            seen.add(value)
            result.append(value)
    return result
