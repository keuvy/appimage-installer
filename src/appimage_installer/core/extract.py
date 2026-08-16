from __future__ import annotations

import hashlib
import os
import shutil
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path

from appimage_installer.core.desktop import DesktopEntry, parse_desktop_file
from appimage_installer.core.elf import AppImageError, detect_type, payload_kind, payload_offset, read_update_info

ICON_CANDIDATE_DIRS = [
    "usr/share/icons/hicolor/scalable/apps",
    "usr/share/icons/hicolor/512x512/apps",
    "usr/share/icons/hicolor/256x256/apps",
    "usr/share/icons/hicolor/128x128/apps",
    "usr/share/pixmaps",
]


@dataclass
class InspectedAppImage:
    source: Path
    sha256: str
    appimage_type: int
    payload: str
    desktop: DesktopEntry
    desktop_name: str
    icon_path: Path | None
    version: str
    update_info: str
    workdir: Path

    @property
    def name(self) -> str:
        return self.desktop.name or self.source.stem

    def cleanup(self) -> None:
        shutil.rmtree(self.workdir, ignore_errors=True)


def inspect_appimage(source: Path) -> InspectedAppImage:
    source = source.expanduser().resolve()
    if not source.is_file():
        raise AppImageError(f"{source} is not a file")

    appimage_type = detect_type(source)
    kind = payload_kind(source)
    if kind == "dwarfs":
        raise AppImageError("This AppImage uses dwarfs; install dwarfsextract to inspect it")
    if kind == "unknown" and appimage_type != 1:
        # Still try 7z; some runtimes put unexpected bytes at the computed offset.
        pass

    workdir = Path(tempfile.mkdtemp(prefix="appimage-installer-"))
    try:
        _extract_metadata(source, workdir)
        desktop_path = _find_desktop(workdir)
        if desktop_path is None:
            raise AppImageError("No .desktop file found inside this AppImage")
        desktop = parse_desktop_file(desktop_path)
        if not desktop.name:
            desktop.name = source.stem
        icon_path = _find_icon(workdir, desktop.icon)
        version = (
            desktop.extra.get("X-AppImage-Version")
            or desktop.extra.get("Version")
            or _version_from_filename(source.name)
        )
        return InspectedAppImage(
            source=source,
            sha256=_sha256(source),
            appimage_type=appimage_type,
            payload=kind,
            desktop=desktop,
            desktop_name=desktop_path.name,
            icon_path=icon_path,
            version=version,
            update_info=read_update_info(source),
            workdir=workdir,
        )
    except Exception:
        shutil.rmtree(workdir, ignore_errors=True)
        raise


def _extract_metadata(source: Path, dest: Path) -> None:
    dest.mkdir(parents=True, exist_ok=True)
    if _try_7z(source, dest):
        return

    offset = payload_offset(source)
    payload = dest / "payload.squashfs"
    _copy_from_offset(source, payload, offset)
    if _try_7z(payload, dest):
        payload.unlink(missing_ok=True)
        return
    payload.unlink(missing_ok=True)
    raise AppImageError(
        "Could not read AppImage contents. Install p7zip/7zip with SquashFS support."
    )


def _try_7z(archive: Path, dest: Path) -> bool:
    seven = shutil.which("7z") or shutil.which("7zz")
    if not seven:
        return False
    command = [
        seven,
        "x",
        str(archive),
        f"-o{dest}",
        "-y",
        "-bd",
        "-ir!*.desktop",
        "-ir!*.png",
        "-ir!*.svg",
        "-ir!.DirIcon",
    ]
    result = subprocess.run(
        command,
        capture_output=True,
        text=True,
        timeout=90,
        check=False,
    )
    if result.returncode != 0:
        return False
    return _find_desktop(dest) is not None


def _copy_from_offset(source: Path, dest: Path, offset: int) -> None:
    with source.open("rb") as incoming, dest.open("wb") as outgoing:
        incoming.seek(offset)
        remaining_offset = offset
        try:
            while True:
                sent = os.sendfile(outgoing.fileno(), incoming.fileno(), remaining_offset, 8 * 1024 * 1024)
                if sent == 0:
                    break
                remaining_offset += sent
        except OSError:
            incoming.seek(offset)
            outgoing.seek(0)
            outgoing.truncate()
            while True:
                chunk = incoming.read(8 * 1024 * 1024)
                if not chunk:
                    break
                outgoing.write(chunk)


def _find_desktop(root: Path) -> Path | None:
    found = [path for path in root.rglob("*.desktop") if path.is_file()]
    if not found:
        return None

    def rank(path: Path) -> tuple[int, int, str]:
        stem = path.stem
        dns = 0 if stem.count(".") >= 2 else 1
        return (dns, len(path.parts), str(path))

    found.sort(key=rank)
    return found[0]


def _find_icon(root: Path, icon_name: str) -> Path | None:
    cleaned = icon_name
    if cleaned.endswith((".png", ".svg", ".xpm")):
        cleaned = Path(cleaned).stem
    candidates: list[Path] = []
    if icon_name:
        direct = root / icon_name
        if direct.is_file():
            candidates.append(direct)
        for ext in (".svg", ".png", ".xpm"):
            candidates.append(root / f"{cleaned}{ext}")
            candidates.append(root / icon_name)
        for folder in ICON_CANDIDATE_DIRS:
            for ext in (".svg", ".png", ".xpm"):
                candidates.append(root / folder / f"{cleaned}{ext}")
    diricon = root / ".DirIcon"
    if diricon.exists():
        candidates.append(diricon)

    for candidate in candidates:
        resolved = candidate
        if candidate.is_symlink():
            try:
                resolved = candidate.resolve()
            except OSError:
                continue
        if resolved.is_file() and resolved.stat().st_size > 0:
            return resolved

    for pattern in ("*.svg", "*.png"):
        found = sorted(root.rglob(pattern))
        if found:
            return found[0]
    return None


def _sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _version_from_filename(name: str) -> str:
    stem = name.removesuffix(".AppImage").removesuffix(".appimage")
    parts = stem.split("-")
    skip = {"x86_64", "x86-64", "amd64", "aarch64", "arm64", "i386", "i686", "armhf"}
    for part in reversed(parts):
        lowered = part.lower()
        if lowered in skip:
            continue
        if any(ch.isdigit() for ch in part) and not lowered.startswith("x86"):
            return part
    return ""
