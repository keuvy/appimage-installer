from __future__ import annotations

import struct
from pathlib import Path

ELF_MAGIC = b"\x7fELF"
AI_TYPE1 = b"AI\x01"
AI_TYPE2 = b"AI\x02"
SQUASHFS_MAGIC = b"hsqs"
DWARFS_MAGIC = b"DWARFS"


class AppImageError(Exception):
    pass


def detect_type(path: Path) -> int:
    with path.open("rb") as handle:
        ident = handle.read(16)
        if ident[:4] != ELF_MAGIC:
            raise AppImageError(f"{path.name} is not an ELF AppImage")
        handle.seek(8)
        marker = handle.read(3)
    if marker == AI_TYPE1:
        return 1
    if marker == AI_TYPE2:
        return 2
    return 2


def payload_offset(path: Path) -> int:
    with path.open("rb") as handle:
        header = handle.read(64)
    if len(header) < 52 or header[:4] != ELF_MAGIC:
        raise AppImageError(f"{path.name} is not an ELF AppImage")

    bitness = header[4]
    endian_code = "<" if header[5] == 1 else ">"
    if bitness == 2:
        if len(header) < 64:
            raise AppImageError(f"{path.name} has a truncated ELF header")
        unpacked = struct.unpack(endian_code + "HHIQQQIHHHHHH", header[16:64])
        shoff = unpacked[5]
        shentsize = unpacked[10]
        shnum = unpacked[11]
    elif bitness == 1:
        unpacked = struct.unpack(endian_code + "HHIIIIIHHHHHH", header[16:52])
        shoff = unpacked[5]
        shentsize = unpacked[10]
        shnum = unpacked[11]
    else:
        raise AppImageError(f"{path.name} has an unsupported ELF class")

    if shnum == 0:
        raise AppImageError(f"{path.name} has no ELF section headers")
    return int(shoff + shentsize * shnum)


def read_section(path: Path, name: str) -> bytes | None:
    with path.open("rb") as handle:
        header = handle.read(64)
        if header[:4] != ELF_MAGIC:
            return None
        bitness = header[4]
        endian_code = "<" if header[5] == 1 else ">"
        if bitness == 2:
            e_shoff, e_shentsize, e_shnum, e_shstrndx = _elf64_sh_meta(header, endian_code)
            shdr_fmt = endian_code + "IIQQQQIIQQ"
            shdr_size = 64
        elif bitness == 1:
            e_shoff, e_shentsize, e_shnum, e_shstrndx = _elf32_sh_meta(header, endian_code)
            shdr_fmt = endian_code + "IIIIIIIIII"
            shdr_size = 40
        else:
            return None

        if e_shnum == 0 or e_shstrndx >= e_shnum:
            return None

        handle.seek(e_shoff)
        table = handle.read(e_shentsize * e_shnum)
        if len(table) < e_shentsize * e_shnum:
            return None

        headers = [
            struct.unpack(shdr_fmt, table[i * e_shentsize : i * e_shentsize + shdr_size])
            for i in range(e_shnum)
        ]
        str_header = headers[e_shstrndx]
        str_off = str_header[4]
        str_size = str_header[5]
        handle.seek(str_off)
        strtab = handle.read(str_size)

        for sh_name, _, _, _, sh_offset, sh_size, *_ in headers:
            end = strtab.find(b"\x00", sh_name)
            section_name = strtab[sh_name:end].decode("utf-8", "replace")
            if section_name == name:
                handle.seek(sh_offset)
                return handle.read(sh_size)
    return None


def _elf64_sh_meta(header: bytes, endian_code: str) -> tuple[int, int, int, int]:
    unpacked = struct.unpack(endian_code + "HHIQQQIHHHHHH", header[16:64])
    return int(unpacked[5]), int(unpacked[10]), int(unpacked[11]), int(unpacked[12])


def _elf32_sh_meta(header: bytes, endian_code: str) -> tuple[int, int, int, int]:
    unpacked = struct.unpack(endian_code + "HHIIIIIHHHHHH", header[16:52])
    return int(unpacked[5]), int(unpacked[10]), int(unpacked[11]), int(unpacked[12])


def payload_kind(path: Path) -> str:
    offset = payload_offset(path)
    with path.open("rb") as handle:
        handle.seek(offset)
        magic = handle.read(6)
    if magic.startswith(SQUASHFS_MAGIC):
        return "squashfs"
    if magic.startswith(DWARFS_MAGIC):
        return "dwarfs"
    return "unknown"


def read_update_info(path: Path) -> str:
    data = read_section(path, ".upd_info")
    if not data:
        return ""
    return data.split(b"\x00", 1)[0].decode("utf-8", "replace").strip()
