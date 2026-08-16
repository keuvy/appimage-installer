from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from appimage_installer import paths


@dataclass
class SandboxOptions:
    enabled: bool = False
    network: bool = True
    home: bool = False


def wrapper_path(app_id: str) -> Path:
    return paths.wrappers_dir() / f"{app_id}.sh"


def sandbox_home(app_id: str) -> Path:
    return paths.sandbox_homes_dir() / app_id


def write_wrapper(app_id: str, appimage: Path, options: SandboxOptions) -> Path:
    paths.ensure_user_dirs()
    target = wrapper_path(app_id)
    if not options.enabled:
        script = "\n".join(
            [
                "#!/bin/sh",
                "set -eu",
                f'exec { _shell_quote(str(appimage)) } "$@"',
                "",
            ]
        )
        target.write_text(script, encoding="utf-8")
        target.chmod(0o755)
        return target

    sandbox_home(app_id).mkdir(parents=True, exist_ok=True)
    command = build_bwrap_command(app_id, appimage, options)
    script_lines = ["#!/bin/sh", "set -eu", "exec \\"]
    for index, part in enumerate(command):
        suffix = " \\" if index < len(command) - 1 else ' "$@"'
        script_lines.append(f"  {_shell_quote(part)}{suffix}")
    script_lines.append("")
    target.write_text("\n".join(script_lines), encoding="utf-8")
    target.chmod(0o755)
    return target


def build_bwrap_command(app_id: str, appimage: Path, options: SandboxOptions) -> list[str]:
    home = paths.home()
    isolated = sandbox_home(app_id)
    isolated.mkdir(parents=True, exist_ok=True)
    command = [
        "bwrap",
        "--die-with-parent",
        "--new-session",
        "--ro-bind",
        "/",
        "/",
        "--dev",
        "/dev",
        "--proc",
        "/proc",
        "--tmpfs",
        "/tmp",
        "--ro-bind",
        str(appimage),
        str(appimage),
    ]
    if not options.network:
        command.append("--unshare-net")
    if options.home:
        command.extend(["--bind", str(home), str(home)])
    else:
        command.extend(
            [
                "--tmpfs",
                str(home),
                "--bind",
                str(isolated),
                str(isolated),
                "--bind",
                str(isolated),
                str(home / ".local" / "share" / app_id),
                "--setenv",
                "HOME",
                str(home),
                "--setenv",
                "XDG_CONFIG_HOME",
                str(isolated / "config"),
                "--setenv",
                "XDG_DATA_HOME",
                str(isolated / "data"),
                "--setenv",
                "XDG_CACHE_HOME",
                str(isolated / "cache"),
            ]
        )
        (isolated / "config").mkdir(parents=True, exist_ok=True)
        (isolated / "data").mkdir(parents=True, exist_ok=True)
        (isolated / "cache").mkdir(parents=True, exist_ok=True)
    command.append(str(appimage))
    return command


def parse_sandbox_extra(extra: dict[str, str]) -> SandboxOptions:
    return SandboxOptions(
        enabled=_truthy(extra.get("X-AppImageInstaller-Sandbox", "false")),
        network=_truthy(extra.get("X-AppImageInstaller-SandboxNetwork", "true")),
        home=_truthy(extra.get("X-AppImageInstaller-SandboxHome", "false")),
    )


def sandbox_to_extra(options: SandboxOptions) -> dict[str, str]:
    return {
        "X-AppImageInstaller-Sandbox": _flag(options.enabled),
        "X-AppImageInstaller-SandboxNetwork": _flag(options.network),
        "X-AppImageInstaller-SandboxHome": _flag(options.home),
    }


def _truthy(value: str) -> bool:
    return value.lower() in {"1", "true", "yes", "on"}


def _flag(value: bool) -> str:
    return "true" if value else "false"


def _shell_quote(value: str) -> str:
    return "'" + value.replace("'", "'\"'\"'") + "'"
