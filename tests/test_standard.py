# SPDX-FileCopyrightText: 2026 retrospecced
#
# SPDX-License-Identifier: MIT
"""Do the codes follow ISO/IEC 18004:2006? The section numbers are those of this edition."""

import itertools
import unittest
import zlib

from strict_reader import Symbol

import adafruit_miniqr
from adafruit_miniqr import masks, segments
from adafruit_miniqr.micro import MicroQRCode

LEVELS = {name: getattr(adafruit_miniqr, name) for name in "LMQH"}

# CRC-32 of the matrices that python-qrcode 8.3.1 draws, see test_other_generator
KNOWN = (
    0xBD052585,
    0xFC76C1BC,
    0xBF8A3485,
    0xD340F7EB,
    0x5CBE0B38,
    0x8DD401B7,
    0xF1EF0686,
    0x03325B8E,
    0xE81D4B1C,
    0x2E21F2C5,
    0x1B23BB7B,
    0x51FF7027,
    0x1AAD8CAC,
    0xEB9BF24F,
    0x532892A2,
    0x80AE649B,
    0xF75B6C88,
    0x75DF9200,
    0x53DEFC64,
    0x8DE3996C,
    0xC321ED05,
    0x0E80D51A,
    0x7A8E460A,
    0x5B2483A3,
    0x93943012,
    0x1952684D,
    0x916E1BB6,
    0x4F714CAC,
    0xC6057E70,
    0xAA3C4460,
    0x02EDADFD,
    0x6354B98A,
    0xFA48EC80,
    0x49A3009A,
    0xEA10D636,
    0x0DC416C2,
    0x5073B90B,
    0xFCA0C23D,
    0xF22DB1B4,
    0xBC78264B,
)


def rows(matrix):
    return [[int(matrix[x, y]) for x in range(matrix.width)] for y in range(matrix.height)]


def make(*data, micro=False, mask_pattern=None, **args):
    """A finished code, checked by the strict reader. ``data`` can be text, bytes or segments."""
    qr = (MicroQRCode if micro else adafruit_miniqr.QRCode)(**args)
    for part in data:
        if isinstance(part, tuple):
            qr.add_segment(part)
        else:
            qr.add_data(part)
    qr.make(mask_pattern=mask_pattern)
    symbol = Symbol(rows(qr.matrix))
    assert symbol.version == qr.type
    assert mask_pattern in {None, symbol.mask}
    return qr, symbol


class TestStandard(unittest.TestCase):
    def test_example(self):
        # The example of Annex I.2: all codewords and the best mask
        qr, symbol = make("01234567", error_correct=adafruit_miniqr.M)
        self.assertEqual(
            qr._codewords().hex(),
            "10200c566180ec11ec11ec11ec11ec11" + "a524d4c1ed36c7872c55",
        )
        self.assertEqual((symbol.version, symbol.mask), (1, 2))
        self.assertEqual(symbol.segments, [("numeric", b"01234567")])

    def test_all_sizes(self):
        # Each size and level has room for as many bytes as Table 7 says, and not for more
        for version, (name, level) in itertools.product(range(1, 41), LEVELS.items()):
            with self.subTest(version=version, level=name):
                qr = adafruit_miniqr.QRCode(qr_type=version, error_correct=level)
                size = (qr._capacity(version)[0] - (12 if version < 10 else 20)) // 8
                data = bytes([i * i % 251 for i in range(size)])
                mask = (version + level) % 8
                _, symbol = make(data, qr_type=version, error_correct=level, mask_pattern=mask)
                self.assertEqual(symbol.data, data)
                self.assertEqual(symbol.level, name)
                with self.assertRaises(RuntimeError):
                    make(data + b"a", qr_type=version, error_correct=level)

    def test_capacity(self):
        # Some values of Table 7: version, level, digits, letters, bytes, Kanji
        for version, name, *counts in (
            (1, "L", 41, 25, 17, 10),
            (1, "H", 17, 10, 7, 4),
            (9, "L", 552, 335, 230, 141),
            (10, "L", 652, 395, 271, 167),
            (26, "Q", 1804, 1094, 751, 462),
            (27, "M", 2701, 1637, 1125, 692),
            (40, "L", 7089, 4296, 2953, 1817),
            (40, "H", 3057, 1852, 1273, 784),
        ):
            for data, count in zip(("7", "K", "k"), counts):
                for extra in range(2):
                    qr = adafruit_miniqr.QRCode(error_correct=LEVELS[name])
                    qr.add_data(data * (count + extra))
                    room = qr._length(version) <= qr._capacity(version)[0]
                    self.assertEqual(room, not extra, (version, name, data))
            qr = adafruit_miniqr.QRCode(error_correct=LEVELS[name])
            qr.add_segment(segments.kanji(b"\x93\xfa" * counts[3]))
            self.assertLessEqual(qr._length(version), qr._capacity(version)[0])
            self.assertGreater(qr._length(version) + 13, qr._capacity(version)[0])

    def test_automatic_size(self):
        # For every length the smallest size that has room, also at the limits
        for count in range(0, 280):
            for name, level in LEVELS.items():
                qr = adafruit_miniqr.QRCode(error_correct=level)
                qr.add_data(b"a" * count)
                qr.make(mask_pattern=0)
                with self.subTest(count=count, level=name):
                    self.assertGreaterEqual(qr._capacity(qr.type)[0], qr._length(qr.type))
                    if qr.type > 1:
                        smaller = qr.type - 1
                        self.assertLess(qr._capacity(smaller)[0], qr._length(smaller))

    def test_all_masks(self):
        for version in (1, 2, 7, 9, 10, 22):
            for mask in range(8):
                _, symbol = make("mask", qr_type=version, mask_pattern=mask)
                self.assertEqual(symbol.mask, mask)
                self.assertEqual(symbol.data, b"mask")

    def test_other_generator(self):
        # The same modules as python-qrcode, in all sizes and levels
        for version, known in enumerate(KNOWN, 1):
            crc = 0
            for i, name in enumerate("LMQH"):
                qr = adafruit_miniqr.QRCode(qr_type=version, error_correct=LEVELS[name])
                data = bytes([(j * 73 + version * 31 + j * j) % 256 for j in range(7 * version)])
                qr.add_data(data, adafruit_miniqr.BYTE)
                qr.make(mask_pattern=(version + i) % 8)
                crc = zlib.crc32(qr.matrix.buffer, crc)
            self.assertEqual(crc, known, version)

    def test_penalty(self):
        # The fast calculation against one that follows 6.8.2.1 word by word
        for version, text in ((1, "a"), (2, "HELLO WORLD"), (4, "1234"), (7, "\0" * 99)):
            scores = []
            for mask in range(8):
                qr, _ = make(text, qr_type=version, mask_pattern=mask)
                scores.append(slow_penalty(rows(qr.matrix)))
                self.assertEqual(masks.penalty(qr.matrix), scores[-1])
            _, symbol = make(text, qr_type=version)
            self.assertEqual(symbol.mask, scores.index(min(scores)))


def slow_penalty(matrix):
    size = len(matrix)
    score = 0
    for line in matrix + [list(column) for column in zip(*matrix)]:
        for _, run in itertools.groupby(line):
            length = len(list(run))
            if length >= 5:
                score += length - 2
        for i in range(size - 6):
            if line[i : i + 7] == [1, 0, 1, 1, 1, 0, 1]:
                if not any(line[max(i - 4, 0) : i]) or not any(line[i + 7 : i + 11]):
                    score += 40
    for x, y in itertools.product(range(size - 1), repeat=2):
        block = {matrix[y][x], matrix[y][x + 1], matrix[y + 1][x], matrix[y + 1][x + 1]}
        score += 3 * (len(block) == 1)
    dark = sum(map(sum, matrix))
    return score + abs(dark * 20 - size * size * 10) // (size * size) * 10


class TestKinds(unittest.TestCase):
    def test_automatic_kind(self):
        for text, kind in (
            ("0123456789", "numeric"),
            ("HTTPS://ADAFRU.IT/QR", "alphanumeric"),
            ("$%*+-./: ", "alphanumeric"),
            ("https://adafru.it/qr", "byte"),
            ("", "byte"),
            ("Grüße", "byte"),
        ):
            _, symbol = make(text)
            self.assertEqual(symbol.segments, [(kind, text.encode())])

    def test_wanted_kind(self):
        qr = adafruit_miniqr.QRCode()
        qr.add_data("123", adafruit_miniqr.NUMERIC)
        qr.add_data(bytearray(b"123"), adafruit_miniqr.ALPHANUMERIC)
        qr.add_data(b"123", adafruit_miniqr.BYTE)
        qr.make()
        self.assertEqual(
            Symbol(rows(qr.matrix)).segments,
            [("numeric", b"123"), ("alphanumeric", b"123"), ("byte", b"123")],
        )
        for data, kind in (
            ("12a", adafruit_miniqr.NUMERIC),
            ("abc", adafruit_miniqr.ALPHANUMERIC),
            ("", adafruit_miniqr.NUMERIC),
            (b"\x93\xfa", adafruit_miniqr.KANJI),  # that is what segments.kanji is for
        ):
            with self.assertRaises(ValueError):
                qr.add_data(data, kind)

    def test_kanji(self):
        # The examples of 6.4.6 and the corners of both ranges
        for text, value in ((b"\x93\x5f", 0xD9F), (b"\xe4\xaa", 0x1AAA)):
            segment = segments.kanji(text)
            self.assertEqual(segment[1:3], (1, 13))
            self.assertEqual(int.from_bytes(segment[3], "big") >> 3, value)
        text = b"\x81\x40\x9f\xfc\xe0\x40\xeb\xbf"
        _, symbol = make(segments.kanji(text))
        self.assertEqual(symbol.segments, [("kanji", text)])
        for wrong in (
            b"\x81",
            b"ab",
            b"\xa0\x40",
            b"\xeb\xc0",
            b"\x93\xfa\x93",
            b"\x82\x30",
            b"\x82\x7f",
        ):
            with self.assertRaises(ValueError):
                segments.kanji(wrong)

    def test_eci(self):
        for number in (0, 26, 127, 128, 899, 16383, 16384, 999999):
            _, symbol = make(segments.eci(number), "Grüße")
            self.assertEqual(symbol.segments, [("eci", number), ("byte", "Grüße".encode())])
        for number in (-1, 1000000):
            with self.assertRaises(ValueError):
                segments.eci(number)

    def test_fnc1(self):
        _, symbol = make(segments.gs1(), "01049123451234591597033130128", "%10ABC123")
        self.assertEqual([kind for kind, _ in symbol.segments], ["gs1", "numeric", "alphanumeric"])
        for indicator, value in ((37, 37), ("a", 197), ("Z", 190)):
            _, symbol = make(segments.fnc1(indicator), "AA1234BBB112")
            self.assertEqual(symbol.segments[0], ("fnc1", value))
        for indicator in (100, -1, "", "ab", "1"):
            with self.assertRaises(ValueError):
                segments.fnc1(indicator)

    def test_structured_append(self):
        parts = [
            b"0123",
            b"4567",
            b"89\x93\xfa\x96\x7b",
        ]  # the parity in the example of 7.3 is 0x85
        for i, header in enumerate(segments.structured_append(parts)):
            _, symbol = make(header, parts[i])
            self.assertEqual(symbol.segments[0], ("append", (i, 3, 0x85)))
            self.assertEqual(symbol.data, parts[i])
        for count in (0, 1, 17):
            with self.assertRaises(ValueError):
                segments.structured_append([b"a"] * count)

    def test_split(self):
        self.assertEqual(segments.split(""), [])
        for text, kinds in (
            ("1234", "n"),
            ("https://example.com/12345678901234567890", "bn"),
            ("ORDER 123456789012345678901234567890", "an"),
            ("a1b2c3", "b"),
        ):
            result = segments.split(text)
            self.assertEqual("".join("nab"[segment[0]] for segment in result), kinds)
            _, symbol = make(*result)
            self.assertEqual(symbol.data, text.encode())

    def test_split_is_shortest(self):
        # Against all possibilities
        for text in ("AB12345", "a123456", "ABCDEFa", "12ABC$a", "1234aAB", "a123a12"):
            possible = []
            for character in text:
                kinds = [2]
                if character.isdigit():
                    kinds = [0, 1, 2]
                elif character.isupper() or character == "$":
                    kinds = [1, 2]
                possible.append(kinds)
            for size, micro, headers in (
                (1, False, (14, 13, 12)),
                (10, False, (16, 15, 20)),
                (27, False, (18, 17, 20)),
                (2, True, (5, 4, 4)),
                (3, True, (7, 6, 6)),
                (4, True, (9, 8, 8)),
            ):
                shortest = 1 << 20
                for kinds in itertools.product(*possible):
                    length = 0
                    for kind, run in itertools.groupby(kinds):
                        n = len(list(run))
                        length += headers[kind]
                        length += (-(-n * 10 // 3), -(-n * 11 // 2), n * 8)[kind]
                    shortest = min(shortest, length)
                result = segments.split(text, size, micro=micro)
                self.assertEqual(sum(headers[s[0]] + s[2] for s in result), shortest)


class TestMicro(unittest.TestCase):
    def test_example(self):
        # The example of Annex I.3
        qr, symbol = make("01234567", micro=True, error_correct=adafruit_miniqr.L)
        self.assertEqual(qr._codewords().hex(), "4018acc300" + "860d22ae30")
        self.assertEqual((symbol.version, symbol.mask), (2, 1))

    def test_capacity(self):
        # All values of Table 7: digits, letters, bytes, Kanji
        for version, name, *counts in (
            (1, None, 5, 0, 0, 0),
            (2, "L", 10, 6, 0, 0),
            (2, "M", 8, 5, 0, 0),
            (3, "L", 23, 14, 9, 6),
            (3, "M", 18, 11, 7, 4),
            (4, "L", 35, 21, 15, 9),
            (4, "M", 30, 18, 13, 8),
            (4, "Q", 21, 13, 9, 5),
        ):
            args = {"micro": True, "qr_type": version, "error_correct": LEVELS.get(name)}
            for data, most in zip(("7", "K", "k", b"\x93\xfa"), counts):
                for count in range(1, most + 2):
                    content = segments.kanji(data * count) if data == b"\x93\xfa" else data * count
                    if count > most:
                        with self.assertRaises(RuntimeError):
                            make(content, **args)
                        continue
                    _, symbol = make(content, **args)
                    self.assertEqual((symbol.version, symbol.level), (version, name))
                    expected = data if isinstance(data, bytes) else data.encode()
                    self.assertEqual(symbol.data, expected * count)

    def test_split(self):
        # In size 3, a separate segment for each "123" is one bit shorter than bytes for all
        parts = segments.split("a123a123", 3, micro=True)
        self.assertEqual([part[0] for part in parts], [2, 0, 2, 0])
        qr, symbol = make(*parts, micro=True, qr_type=3)
        self.assertEqual((qr._length(3), symbol.data), (62, b"a123a123"))
        # Letters are not possible in size 1, and bytes not in size 2
        for text, size in (("A", 1), ("a", 2)):
            with self.assertRaises(RuntimeError):
                make(*segments.split(text, size, micro=True), micro=True, qr_type=size)

    def test_masks(self):
        for mask in range(4):
            _, symbol = make("hello", micro=True, mask_pattern=mask)
            self.assertEqual(symbol.mask, mask)

    def test_empty(self):
        # Also a code without data gets a size that has the level
        for level, version in ((None, 1), ("L", 2), ("M", 2), ("Q", 4)):
            _, symbol = make(micro=True, error_correct=LEVELS.get(level))
            self.assertEqual((symbol.version, symbol.level, symbol.data), (version, level, b""))

    def test_errors(self):
        for args in (
            {"qr_type": 5},
            {"qr_type": -1},
            {"error_correct": adafruit_miniqr.H},
            {"mask_pattern": 4},
        ):
            with self.assertRaises(ValueError):
                make("1", micro=True, **args)
        for args in (
            {"qr_type": 1, "error_correct": adafruit_miniqr.L},
            {"qr_type": 1, "error_correct": adafruit_miniqr.M},
            {"qr_type": 3, "error_correct": adafruit_miniqr.Q},
        ):
            for data in ((), ("1",)):
                with self.assertRaises(ValueError):
                    make(*data, micro=True, **args)
        with self.assertRaises(ValueError):
            make(segments.eci(26), "1", micro=True)


if __name__ == "__main__":
    unittest.main()
