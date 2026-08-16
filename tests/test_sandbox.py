import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from appimage_installer.core.sandbox import SandboxOptions, build_bwrap_command


class SandboxTests(unittest.TestCase):
    def test_unshare_net_when_disabled(self) -> None:
        with TemporaryDirectory() as tmp:
            os.environ["XDG_DATA_HOME"] = tmp
            appimage = Path(tmp) / "app.AppImage"
            appimage.write_bytes(b"x")
            command = build_bwrap_command("demo", appimage, SandboxOptions(enabled=True, network=False, home=False))
        self.assertIn("bwrap", command)
        self.assertIn("--unshare-net", command)
        self.assertIn(str(appimage), command)

    def test_bind_real_home_when_allowed(self) -> None:
        with TemporaryDirectory() as tmp:
            os.environ["XDG_DATA_HOME"] = tmp
            appimage = Path(tmp) / "app.AppImage"
            appimage.write_bytes(b"x")
            command = build_bwrap_command("demo", appimage, SandboxOptions(enabled=True, network=True, home=True))
        self.assertNotIn("--unshare-net", command)
        self.assertIn("--bind", command)


if __name__ == "__main__":
    unittest.main()
