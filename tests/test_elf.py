import struct
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

from appimage_installer.core.elf import payload_offset, read_section


def fake_elf64(*, section_name: bytes = b".upd_info", section_data: bytes = b"gh-releases-zsync|a|b|c|d\x00") -> bytes:
    shoff = 64
    shentsize = 64
    shnum = 2
    shstrndx = 1
    header = bytearray(64)
    header[0:4] = b"\x7fELF"
    header[4] = 2
    header[5] = 1
    header[6] = 1
    struct.pack_into("<HHIQQQIHHHHHH", header, 16, 2, 62, 1, 0, 64, shoff, 0, 64, 56, 1, shentsize, shnum, shstrndx)

    # section 0: .upd_info payload placed after headers + strtab
    strtab = b"\x00.upd_info\x00.shstrtab\x00"
    data_off = shoff + shentsize * shnum + len(strtab)
    shdr0 = struct.pack("<IIQQQQIIQQ", 1, 1, 0, 0, data_off, len(section_data), 0, 0, 1, 0)
    shdr1 = struct.pack("<IIQQQQIIQQ", 11, 3, 0, 0, shoff + shentsize * shnum, len(strtab), 0, 0, 1, 0)
    return bytes(header) + shdr0 + shdr1 + strtab + section_data


class ElfTests(unittest.TestCase):
    def test_payload_offset(self) -> None:
        data = fake_elf64()
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "app.AppImage"
            path.write_bytes(data)
            self.assertEqual(payload_offset(path), 64 + 64 * 2)

    def test_read_upd_info(self) -> None:
        data = fake_elf64()
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / "app.AppImage"
            path.write_bytes(data)
            section = read_section(path, ".upd_info")
            assert section is not None
            self.assertTrue(section.startswith(b"gh-releases-zsync"))


if __name__ == "__main__":
    unittest.main()
