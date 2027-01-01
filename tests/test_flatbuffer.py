"""Run with python tests/test_flatbuffer.py. No game files required."""
from pathlib import Path
import struct
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'import'))
from flatbuffer import FlatRow, rows


class FlatRowTests(unittest.TestCase):
    def setUp(self):
        # Root at 24, vtable at 4, six one-based slots.
        data = bytearray(104)
        struct.pack_into('<I8H', data, 0, 24, 16, 28, 4, 8, 16, 20, 24, 0)
        struct.pack_into('<iiqIII', data, 24, 20, -2, 2**40, 12, 16, 32)
        struct.pack_into('<I4s', data, 52, 4, 'éab'.encode())
        struct.pack_into('<Iqq', data, 60, 2, 2**35, -7)
        struct.pack_into('<III3s', data, 80, 1, 4, 3, b'abc')
        self.data = data
        self.row = FlatRow(data)

    def test_numbers(self):
        self.assertEqual(self.row.int32(1), -2)
        self.assertEqual(self.row.uint32(1), 2**32 - 2)
        self.assertEqual(self.row.int64(2), 2**40)
        self.assertEqual(self.row.ids(4), (2**35, -7))
        self.assertEqual(self.row.int32s(4), (0, 8))

    def test_strings(self):
        self.assertEqual(self.row.text(3), 'éab')
        self.assertEqual(self.row.text(5, vector=True), 'abc')
        self.assertEqual(self.row.texts(5), ['abc'])
        struct.pack_into('<I', self.data, 80, 0)
        self.assertEqual(self.row.text(5, vector=True), '')

    def test_absent_fields(self):
        for slot in (6, 7):
            self.assertIsNone(self.row.int32(slot, None))
            self.assertEqual(self.row.int64(slot), 0)
            self.assertEqual(self.row.text(slot), '')
            self.assertEqual(self.row.texts(slot), [])
            self.assertEqual(self.row.ids(slot), ())
            self.assertEqual(self.row.int32s(slot), ())

    def test_rows(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / 'test.bin'
            record = struct.pack('<I', len(self.data)) + self.data
            path.write_bytes(record * 2)
            self.assertEqual([r.int32(1) for r in rows(path)], [-2, -2])
            for broken in (record[:2], record[:-1]):
                path.write_bytes(broken)
                with self.assertRaises(ValueError):
                    list(rows(path))


if __name__ == '__main__':
    unittest.main()
