# SPDX-FileCopyrightText: 2024 James Bowman
#
# SPDX-License-Identifier: MIT

import random
import unittest

import adafruit_miniqr


def enc(msg, **args):
    _q = adafruit_miniqr.QRCode(**args)
    _q.add_data(msg)
    _q.make()
    return _q.matrix


class TestMiniQR(unittest.TestCase):
    def test_example(self):
        # Confirm the simple test that is in the docs
        msg = b"https://www.adafruit.com"
        _qr = adafruit_miniqr.QRCode()
        _qr.add_data(msg)
        _qr.make()
        with open("tests/test_example.gild") as _f:
            self.assertEqual(_f.read(), repr(_qr.matrix))

    def test_qr_type(self):
        # Confirm that qr_type 1-9 increases the matrix size
        expected_size = [None, 21, 25, 29, 33, 37, 41, 45, 49, 53]
        for _t in range(1, 10):
            _m = enc(b"abc", qr_type=_t)
            self.assertEqual(_m.width, _m.height)
            self.assertEqual(_m.width, expected_size[_t])

    def test_qr_error_correct(self):
        # Confirm that error correct L,M,Q,H give different matrix
        matrices = set()
        for _ec in (
            adafruit_miniqr.L,
            adafruit_miniqr.M,
            adafruit_miniqr.Q,
            adafruit_miniqr.H,
        ):
            _m = enc(b"abc", error_correct=_ec)
            matrices.add(_m)
        self.assertEqual(len(matrices), 4)  # All 4 are unique

    def test_qr_pattern_mask(self):
        # Confirm that pattern_mask 0-7 gives different matrix
        matrices = set()
        _qr = adafruit_miniqr.QRCode()
        _qr.add_data("test_qr_pattern_mask/1Z")
        for _m in range(8):
            _qr.make(mask_pattern=_m)
            matrices.add(tuple(_qr.matrix.buffer))
        self.assertEqual(len(matrices), 8)  # All 8 are unique

    def test_qr_auto(self):
        # Confirm that increasing message size increases the matrix size monotonically
        sizes = []
        for i in range(29):
            msg = b"aBc!1234" * i
            _m = enc(msg)
            sizes.append(_m.width)
        self.assertTrue(len(set(sizes)) > 1)
        self.assertEqual(sizes, sorted(sizes))

    def test_qr_str(self):
        # Confirm that bytes and str give the same result
        for _s in ("", "abc", "https://www.adafruit.com", "AbCd12"):
            _a = enc(_s.encode())
            _b = enc(_s)
            self.assertEqual(_a.buffer, _b.buffer)

    def test_qr_all(self):
        for _ty in range(1, 10):
            for _ec in (
                adafruit_miniqr.L,
                adafruit_miniqr.M,
                adafruit_miniqr.Q,
                adafruit_miniqr.H,
            ):
                _qr = adafruit_miniqr.QRCode(qr_type=_ty, error_correct=_ec)
                _qr.add_data("abc")
                for _m in range(8):
                    _qr.matrix = None
                    _qr.make(mask_pattern=_m)
                    self.assertTrue(_qr.matrix is not None)

    def test_orientation(self):
        # matrix[x, y]: the corner without a finder pattern is at the lower right, the module that
        # is always dark is in column 8, and the timing patterns are in row 6 and column 6
        _m = enc(b"abc", qr_type=1)
        for _x, _y in ((0, 0), (20, 0), (0, 20)):
            self.assertTrue(_m[_x, _y])
        self.assertTrue(_m[8, 13])
        self.assertEqual([_m[_x, 6] for _x in range(8, 13)], [True, False, True, False, True])
        rows = repr(_m).split("\n")
        self.assertEqual([_c == "X" for _c in rows[13]], [_m[_x, 13] for _x in range(21)])
        self.assertEqual(_m.buffer[13 * _m.stride + 1] & 0x80, 0x80)

    def test_matrix(self):
        _m = adafruit_miniqr.QRBitMatrix(9, 2)
        _m[8, 1] = 1
        self.assertEqual((_m.stride, bytes(_m.buffer)), (2, b"\0\0\0\x80"))
        self.assertEqual(repr(_m), ".........\n........X\n")
        _m[8, 1] = False
        self.assertFalse(any(_m.buffer))
        for _key in ((9, 0), (0, 2), (-1, 0), (0, -1)):
            with self.assertRaises(IndexError):
                _m[_key]
            with self.assertRaises(IndexError):
                _m[_key] = True

    def test_errors(self):
        for _args in ({"qr_type": 41}, {"qr_type": -1}, {"error_correct": 4}):
            with self.assertRaises(ValueError):
                enc(b"abc", **_args)
        _qr = adafruit_miniqr.QRCode(qr_type=1)
        _qr.add_data(b"abc")
        _qr.make()
        self.assertIsNotNone(_qr.matrix)
        for _m in (-1, 8):
            with self.assertRaises(ValueError):
                _qr.make(mask_pattern=_m)
        self.assertIsNone(_qr.matrix)  # not the old code
        _qr.make()
        _qr.add_data(b"abcdefghijklmnop")
        with self.assertRaises(RuntimeError):  # programs try one size after the other like this
            _qr.make()
        self.assertIsNone(_qr.matrix)
        with self.assertRaises(RuntimeError):
            enc(b"a" * 2954)

    def test_more_data(self):
        # The automatic size grows with the data, and a code without data is possible
        _qr = adafruit_miniqr.QRCode()
        _qr.make()
        self.assertEqual(_qr.type, 1)
        for _size in (2, 3, 4):
            _qr.add_data(b"abcdefgh" * 3)
            _qr.make(mask_pattern=0)
            self.assertEqual(_qr.type, _size)
            self.assertEqual(_qr.matrix.width, _size * 4 + 17)

    def test_qr_maximum(self):
        msg = bytes([random.randrange(32, 127) for i in range(230)])
        _a = enc(msg)
        self.assertTrue(_a is not None)


if __name__ == "__main__":
    unittest.main()
