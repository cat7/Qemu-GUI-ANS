"""A raw disk laid out for Windows NT on the Network Server.

NT's text-mode Setup on an ARC machine needs a FAT system partition on the
boot disk for its loader, and Open Firmware has no tool to make one. This
writes an MBR with two primary FAT16 partitions, both empty: a 32 MB system
partition and, after it, the partition NT installs into. FAT16 stops at
65524 clusters of 32 KB, so on a disk above about 2 GB the rest stays
unpartitioned.
"""

from __future__ import annotations

import struct
from pathlib import Path

SECTOR = 512
SPT, HEADS = 63, 16
SYSTEM_START = 4096                  # LBA of the system partition
SYSTEM_SECTORS = 65536               # 32 MB
INSTALL_START = SYSTEM_START + SYSTEM_SECTORS
ROOT_ENTRIES = 512
MAX_CLUSTERS = 65524
MAX_SPC = 64
MIN_CLUSTERS = 4085


class ArcDiskError(Exception):
    pass


def _geometry(sectors: int) -> tuple[int, int, int]:
    """(sectors per cluster, sectors per FAT, root sectors) for a FAT16 volume."""
    root = ROOT_ENTRIES * 32 // SECTOR
    spc = 1
    while True:
        spf = 1
        for _ in range(64):
            clusters = (sectors - 1 - 2 * spf - root) // spc
            need = ((clusters + 2) * 2 + SECTOR - 1) // SECTOR
            if need <= spf:
                break
            spf = need
        clusters = (sectors - 1 - 2 * spf - root) // spc
        if clusters > MAX_CLUSTERS and spc < MAX_SPC:
            spc *= 2
            continue
        if not MIN_CLUSTERS <= clusters <= MAX_CLUSTERS:
            raise ArcDiskError(f"{sectors} sectors do not make a FAT16 volume")
        return spc, spf, root


def max_fat16_sectors() -> int:
    """The largest partition _geometry accepts (a little under 2 GB)."""
    return 1 + 2 * 256 + ROOT_ENTRIES * 32 // SECTOR + MAX_CLUSTERS * MAX_SPC


def _boot_sector(total: int, spc: int, spf: int, hidden: int, label: str) -> bytes:
    bs = bytearray(SECTOR)
    bs[0:3] = b"\xeb\x3c\x90"
    bs[3:11] = b"MSDOS5.0"
    struct.pack_into("<H", bs, 0x0B, SECTOR)
    bs[0x0D] = spc
    struct.pack_into("<H", bs, 0x0E, 1)              # reserved sectors
    bs[0x10] = 2                                     # FATs
    struct.pack_into("<H", bs, 0x11, ROOT_ENTRIES)
    struct.pack_into("<H", bs, 0x13, total if total < 0x10000 else 0)
    bs[0x15] = 0xF8                                  # fixed disk
    struct.pack_into("<H", bs, 0x16, spf)
    struct.pack_into("<H", bs, 0x18, SPT)
    struct.pack_into("<H", bs, 0x1A, HEADS)
    struct.pack_into("<I", bs, 0x1C, hidden)
    struct.pack_into("<I", bs, 0x20, 0 if total < 0x10000 else total)
    bs[0x24] = 0x80
    bs[0x26] = 0x29                                  # extended boot signature
    struct.pack_into("<I", bs, 0x27, 0x4E544653)     # volume serial
    bs[0x2B:0x36] = label.ljust(11)[:11].encode("ascii")
    bs[0x36:0x3E] = b"FAT16   "
    bs[0x1FE:0x200] = b"\x55\xaa"
    return bytes(bs)


def _chs(lba: int) -> bytes:
    c, h, s = lba // (SPT * HEADS), (lba // SPT) % HEADS, lba % SPT + 1
    if c > 1023:
        c, h, s = 1023, HEADS - 1, SPT
    return bytes((h, s | ((c >> 2) & 0xC0), c & 0xFF))


def partitions(size_bytes: int) -> list[tuple[int, int]]:
    """(start, sectors) of the system and install partitions."""
    disk = size_bytes // SECTOR
    install = min(disk - INSTALL_START, max_fat16_sectors())
    if install < 256 * 2048:
        raise ArcDiskError("A Windows NT disk needs at least 300 MB.")
    return [(SYSTEM_START, SYSTEM_SECTORS), (INSTALL_START, install)]


def create(path: Path, size_bytes: int) -> None:
    """Makes ``path`` (which must not exist) as a raw NT disk."""
    path = Path(path)
    parts = partitions(size_bytes)
    mbr = bytearray(SECTOR)
    struct.pack_into("<I", mbr, 0x1B8, 0x4E544844)   # NT disk signature
    mbr[0x1FE:0x200] = b"\x55\xaa"
    with open(path, "xb") as f:
        f.truncate(size_bytes)
        for i, (start, sectors) in enumerate(parts):
            spc, spf, root = _geometry(sectors)
            e = 0x1BE + i * 16
            mbr[e] = 0x80 if i == 0 else 0x00        # the system partition is active
            mbr[e + 1:e + 4] = _chs(start)
            mbr[e + 4] = 0x06                        # FAT16
            mbr[e + 5:e + 8] = _chs(start + sectors - 1)
            struct.pack_into("<I", mbr, e + 8, start)
            struct.pack_into("<I", mbr, e + 12, sectors)
            fat = bytearray(spf * SECTOR)
            fat[0:4] = b"\xf8\xff\xff\xff"
            f.seek(start * SECTOR)
            f.write(_boot_sector(sectors, spc, spf, start, "ARCSYSTEM"))
            f.write(fat)
            f.write(fat)
            f.write(bytes(root * SECTOR))
        f.seek(0)
        f.write(mbr)
