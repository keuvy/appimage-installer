import unittest

from appimage_installer.core.updates import parse_update_info


class UpdateInfoTests(unittest.TestCase):
    def test_github(self) -> None:
        parsed = parse_update_info("gh-releases-zsync|foo|bar|latest|Foo-x86_64.AppImage.zsync")
        assert parsed is not None
        self.assertEqual(parsed.kind, "github")
        self.assertEqual(parsed.owner, "foo")
        self.assertEqual(parsed.repo, "bar")
        self.assertEqual(parsed.filename, "Foo-x86_64.AppImage")

    def test_zsync_url(self) -> None:
        parsed = parse_update_info("zsync|https://example.com/app.AppImage.zsync")
        assert parsed is not None
        self.assertEqual(parsed.kind, "zsync")
        self.assertEqual(parsed.download_hint, "https://example.com/app.AppImage")

    def test_empty(self) -> None:
        self.assertIsNone(parse_update_info(""))


if __name__ == "__main__":
    unittest.main()
