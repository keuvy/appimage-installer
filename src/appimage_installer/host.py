from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path


def running_in_flatpak() -> bool:
    return bool(os.environ.get("FLATPAK_ID")) or Path("/.flatpak-info").is_file()


def host_command(argv: list[str]) -> list[str]:
    if running_in_flatpak():
        return ["flatpak-spawn", "--host", *argv]
    return list(argv)


def run_host(argv: list[str], **kwargs) -> subprocess.CompletedProcess:
    kwargs.setdefault("check", False)
    command = host_command(argv)
    if not running_in_flatpak() and shutil.which(command[0]) is None:
        empty = "" if kwargs.get("text") or kwargs.get("universal_newlines") else b""
        return subprocess.CompletedProcess(command, 127, empty, empty)
    return subprocess.run(command, **kwargs)


def spawn_host(argv: list[str]) -> subprocess.Popen:
    return subprocess.Popen(host_command(argv), start_new_session=True)
