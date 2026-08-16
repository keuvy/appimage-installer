from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from appimage_installer.core.elf import read_update_info


@dataclass
class ParsedUpdateInfo:
    raw: str
    kind: str
    download_hint: str = ""
    owner: str = ""
    repo: str = ""
    filename: str = ""


@dataclass
class UpdateCheck:
    available: bool
    message: str
    download_url: str = ""
    version: str = ""
    filename: str = ""


def parse_update_info(raw: str) -> ParsedUpdateInfo | None:
    raw = (raw or "").strip()
    if not raw:
        return None
    parts = raw.split("|")
    kind = parts[0]
    if kind in {"gh-releases-zsync", "gh-releases-direct"} and len(parts) >= 5:
        filename = parts[4].removesuffix(".zsync")
        return ParsedUpdateInfo(
            raw=raw,
            kind="github",
            owner=parts[1],
            repo=parts[2],
            filename=filename,
            download_hint=filename,
        )
    if kind == "zsync" and len(parts) >= 2:
        url = parts[1].removesuffix(".zsync")
        return ParsedUpdateInfo(raw=raw, kind="zsync", download_hint=url, filename=Path(url).name)
    if raw.startswith("http://") or raw.startswith("https://"):
        url = raw.removesuffix(".zsync")
        return ParsedUpdateInfo(raw=raw, kind="url", download_hint=url, filename=Path(url).name)
    return ParsedUpdateInfo(raw=raw, kind="unknown")


def check_for_update(appimage: Path, stored_info: str = "", current_sha256: str = "") -> UpdateCheck:
    raw = stored_info or read_update_info(appimage)
    parsed = parse_update_info(raw)
    if parsed is None:
        return UpdateCheck(False, "This AppImage does not embed update information")
    if parsed.kind == "github":
        return _check_github(parsed, appimage.name, current_sha256)
    if parsed.kind in {"zsync", "url"} and parsed.download_hint.startswith("http"):
        return UpdateCheck(
            True,
            "A download URL is available. The file will be replaced if you update.",
            download_url=parsed.download_hint,
            filename=parsed.filename or appimage.name,
        )
    return UpdateCheck(False, f"Unsupported update method: {parsed.kind}")


def download_file(url: str, dest: Path, timeout: int = 120) -> Path:
    dest.parent.mkdir(parents=True, exist_ok=True)
    request = urllib.request.Request(url, headers={"User-Agent": "appimage-installer/0.1"})
    with urllib.request.urlopen(request, timeout=timeout) as response, dest.open("wb") as handle:
        while True:
            chunk = response.read(1024 * 1024)
            if not chunk:
                break
            handle.write(chunk)
    return dest


def _check_github(parsed: ParsedUpdateInfo, current_name: str, current_sha256: str) -> UpdateCheck:
    url = f"https://api.github.com/repos/{parsed.owner}/{parsed.repo}/releases/latest"
    payload = _get_json(url)
    if payload is None:
        return UpdateCheck(False, f"Could not reach GitHub for {parsed.owner}/{parsed.repo}")
    assets = payload.get("assets") or []
    wanted = _pick_asset(assets, parsed.filename, current_name)
    if wanted is None:
        return UpdateCheck(False, "No matching AppImage asset in the latest GitHub release")
    download_url = wanted.get("browser_download_url", "")
    filename = wanted.get("name", "")
    digest = (wanted.get("digest") or "").replace("sha256:", "")
    if current_sha256 and digest and digest == current_sha256:
        return UpdateCheck(False, "Already on the latest release", version=payload.get("tag_name", ""))
    if filename == current_name and not digest:
        return UpdateCheck(
            False,
            "Latest GitHub asset uses the same filename; version may already be installed",
            version=payload.get("tag_name", ""),
        )
    return UpdateCheck(
        True,
        f"Update available: {payload.get('tag_name') or filename}",
        download_url=download_url,
        version=str(payload.get("tag_name") or ""),
        filename=filename,
    )


def _pick_asset(assets: list[dict], pattern: str, current_name: str) -> dict | None:
    appimages = [asset for asset in assets if str(asset.get("name", "")).lower().endswith(".appimage")]
    if not appimages:
        return None
    regex = _filename_pattern(pattern)
    for asset in appimages:
        name = asset.get("name", "")
        if regex and regex.search(name):
            return asset
    for asset in appimages:
        if asset.get("name") == current_name:
            return asset
    return appimages[0]


def _filename_pattern(pattern: str) -> re.Pattern[str] | None:
    if not pattern:
        return None
    escaped = re.escape(pattern).replace(r"\*", ".*")
    return re.compile(f"^{escaped}$", re.IGNORECASE)


def _get_json(url: str) -> dict | None:
    request = urllib.request.Request(url, headers={"User-Agent": "appimage-installer/0.1", "Accept": "application/vnd.github+json"})
    try:
        with urllib.request.urlopen(request, timeout=20) as response:
            return json.loads(response.read().decode("utf-8"))
    except (urllib.error.URLError, TimeoutError, json.JSONDecodeError, OSError):
        return None
