from __future__ import annotations

import threading
from collections.abc import Callable
from typing import Any

from gi.repository import GLib


def run_async(func: Callable[[], Any], on_success: Callable[[Any], None], on_error: Callable[[BaseException], None]) -> None:
    def worker() -> None:
        try:
            result = func()
        except BaseException as exc:  # noqa: BLE001 — surface any worker failure in the UI
            GLib.idle_add(_call, on_error, exc)
            return
        GLib.idle_add(_call, on_success, result)

    threading.Thread(target=worker, daemon=True).start()


def _call(callback: Callable[..., None], value: Any) -> bool:
    callback(value)
    return False
