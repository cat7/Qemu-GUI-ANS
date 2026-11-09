import struct
import tempfile
import unittest
from pathlib import Path

from qemugui import arcdisk


class ArcDisk(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = Path(self.dir.name) / "nt.img"

    def tearDown(self):
        self.dir.cleanup()

    def entries(self):
        mbr = self.path.read_bytes()[:512]
        self.assertEqual(mbr[510:], b"\x55\xaa")
        out = []
        for i in range(4):
            e = mbr[0x1BE + 16 * i:0x1CE + 16 * i]
            out.append((e[0], e[4]) + struct.unpack("<II", e[8:16]))
        return out

    def test_one_gb_layout(self):
        arcdisk.create(self.path, 1 << 30)
        self.assertEqual(self.path.stat().st_size, 1 << 30)
        e = self.entries()
        self.assertEqual(e[0], (0x80, 0x06, 4096, 65536))
        self.assertEqual(e[1], (0x00, 0x06, 69632, (1 << 21) - 69632))
        self.assertEqual(e[2][1], 0)
        data = self.path.read_bytes()
        for start in (4096, 69632):
            bs = data[start * 512:start * 512 + 512]
            self.assertEqual(bs[0x36:0x3E], b"FAT16   ")
            self.assertEqual(struct.unpack_from("<I", bs, 0x1C)[0], start)

    def test_large_disk_caps_the_install_partition(self):
        arcdisk.create(self.path, 9 << 30)
        start, sectors = self.entries()[1][2:]
        self.assertEqual(sectors, arcdisk.max_fat16_sectors())
        arcdisk._geometry(sectors)

    def test_never_overwrites(self):
        self.path.write_bytes(b"keep")
        with self.assertRaises(FileExistsError):
            arcdisk.create(self.path, 1 << 30)
        self.assertEqual(self.path.read_bytes(), b"keep")

    def test_too_small(self):
        with self.assertRaises(arcdisk.ArcDiskError):
            arcdisk.partitions(64 << 20)


if __name__ == "__main__":
    unittest.main()
