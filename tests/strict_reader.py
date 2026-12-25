# SPDX-FileCopyrightText: 2026 retrospecced
#
# SPDX-License-Identifier: MIT
"""
A strict reader for QR codes and Micro QR codes, for tests only. It uses nothing from the library.

Real readers hide mistakes, because they correct errors and accept much that is not allowed. This
one corrects nothing. It raises an AssertionError for each module that is not what the standard
demands (the section numbers are those of ISO/IEC 18004:2006).
"""

ALPHANUMERIC = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ $%*+-./:"

# Data codewords / blocks of the versions 1 to 40 (Tables 7 and 9), as python-qrcode has them
BLOCKS = {
    "L": (
        "19/1 34/1 55/1 80/1 108/1 136/2 156/2 194/2 232/2 274/4 324/4 370/4 428/4 461/4 "
        "523/6 589/6 647/6 721/6 795/7 861/8 932/8 1006/9 1094/9 1174/10 1276/12 1370/12 "
        "1468/12 1531/13 1631/14 1735/15 1843/16 1955/17 2071/18 2191/19 2306/19 2434/20 "
        "2566/21 2702/22 2812/24 2956/25"
    ),
    "M": (
        "16/1 28/1 44/1 64/2 86/2 108/4 124/4 154/4 182/5 216/5 254/5 290/8 334/9 365/9 "
        "415/10 453/10 507/11 563/13 627/14 669/16 714/17 782/17 860/18 914/20 1000/21 "
        "1062/23 1128/25 1193/26 1267/28 1373/29 1455/31 1541/33 1631/35 1725/37 1812/38 "
        "1914/40 1992/43 2102/45 2216/47 2334/49"
    ),
    "Q": (
        "13/1 22/1 34/2 48/2 62/4 76/4 88/6 110/6 132/8 154/8 180/8 206/10 244/12 261/16 "
        "295/12 325/17 367/16 397/18 445/21 485/20 512/23 568/23 614/25 664/27 718/29 754/34 "
        "808/34 871/35 911/38 985/40 1033/43 1115/45 1171/48 1231/51 1286/53 1354/56 1426/59 "
        "1502/62 1582/65 1666/68"
    ),
    "H": (
        "9/1 16/1 26/2 36/4 46/4 60/4 66/5 86/6 100/8 122/8 140/11 158/11 180/16 197/16 "
        "223/18 253/16 283/19 313/21 341/25 385/25 406/25 442/34 464/30 514/32 538/35 596/37 "
        "628/40 661/42 701/45 745/48 793/51 845/54 901/57 961/60 986/63 1054/66 1096/70 "
        "1142/74 1222/77 1276/81"
    ),
}
# Size, level, data bits and error correction codewords for each symbol number of a Micro QR code
MICRO = (
    (1, None, 20, 2),
    (2, "L", 40, 5),
    (2, "M", 32, 6),
    (3, "L", 84, 6),
    (3, "M", 68, 8),
    (4, "L", 128, 8),
    (4, "M", 112, 10),
    (4, "Q", 80, 14),
)

MASKS = (  # 6.8.1, Table 10
    lambda x, y: (y + x) % 2 == 0,
    lambda x, y: y % 2 == 0,
    lambda x, y: x % 3 == 0,
    lambda x, y: (y + x) % 3 == 0,
    lambda x, y: (y // 2 + x // 3) % 2 == 0,
    lambda x, y: y * x % 2 + y * x % 3 == 0,
    lambda x, y: (y * x % 2 + y * x % 3) % 2 == 0,
    lambda x, y: ((y + x) % 2 + y * x % 3) % 2 == 0,
)


class Symbol:
    """What was read from a code"""

    def __init__(self, rows):
        """:param rows: a list of rows, each one a list of 0 (light) and 1 (dark)"""
        self.rows = rows
        self.size = len(rows)
        assert all(len(row) == self.size for row in rows), "not square"
        self.micro = self.size < 21
        self.known = {}  # modules that hold no data
        self.segments = []  # (kind, data), with the names and data that _segment gives them
        self._patterns()
        self._format()
        bits = self._bits()
        self._blocks(bits)

    @property
    def data(self):
        """The data of all segments"""
        return b"".join(data for kind, data in self.segments if isinstance(data, bytes))

    def _expect(self, x, y, dark, what):
        assert self.rows[y][x] == dark, f"{what} is wrong at column {x}, row {y}"
        self.known[x, y] = True

    def _patterns(self):
        size = self.size
        last = size - 1
        if self.micro:
            assert size in {11, 13, 15, 17}
            self.version = (size - 9) // 2
            finders = [(3, 3)]
            line = 0
            end = size
        else:
            assert size % 4 == 1 and size <= 177
            self.version = (size - 17) // 4
            finders = [(3, 3), (last - 3, 3), (3, last - 3)]
            line = 6
            end = size - 8
        for x, y in finders:
            for i in range(max(x - 4, 0), min(x + 5, size)):
                for j in range(max(y - 4, 0), min(y + 5, size)):
                    ring = max(abs(i - x), abs(j - y))
                    self._expect(i, j, int(ring not in {2, 4}), "finder pattern")
        for i in range(8, end):
            self._expect(i, line, 1 - i % 2, "timing pattern")
            self._expect(line, i, 1 - i % 2, "timing pattern")
        if not self.micro:
            self._large_patterns()

    def _large_patterns(self):
        """What a Micro QR code doesn't have"""
        size = self.size
        last = size - 1
        for x in self._alignment():
            for y in self._alignment():
                if (x, y) not in {(6, 6), (6, last - 6), (last - 6, 6)}:
                    for i in range(-2, 3):
                        for j in range(-2, 3):
                            dark = int(max(abs(i), abs(j)) != 1)
                            self._expect(x + i, y + j, dark, "alignment pattern")
        self._expect(8, last - 7, 1, "dark module")
        if self.version > 6:
            bits = _with_check_bits(self.version, 12, 0b1111100100101)
            for i in range(18):
                self._expect(size - 11 + i % 3, i // 3, bits >> i & 1, "version information")
                self._expect(i // 3, size - 11 + i % 3, bits >> i & 1, "version information")

    def _alignment(self):
        """Annex E: evenly spaced from the last one, with an even distance. What is left over is
        between the first two. Version 32 is the only exception."""
        if self.version == 1:
            return []
        count = self.version // 7 + 2
        last = self.size - 7
        step = 26 if self.version == 32 else -(-(last - 6) // (count - 1) // 2) * 2
        return [6] + [last - step * i for i in range(count - 1)]

    def _format(self):
        """6.9"""
        size = self.size
        if self.micro:
            places = [[(8, y) for y in range(1, 9)] + [(x, 8) for x in range(7, 0, -1)]]
            mask = 0b100010001000101
        else:
            places = [
                [(8, y) for y in (0, 1, 2, 3, 4, 5, 7, 8)]
                + [(x, 8) for x in (7, 5, 4, 3, 2, 1, 0)],
                [(size - 1 - i, 8) for i in range(8)] + [(8, size - 7 + i) for i in range(7)],
            ]
            mask = 0b101010000010010
        values = []
        for place in places:
            values.append(sum(self.rows[y][x] << i for i, (x, y) in enumerate(place)) ^ mask)
            self.known.update({xy: True for xy in place})
        assert len(set(values)) == 1, "the two copies of the format information differ"
        value = values[0] >> 10
        assert values[0] == _with_check_bits(value, 10, 0b10100110111), "format information"
        if self.micro:
            version, self.level, self.data_bits, self.correction = MICRO[value >> 2]
            assert version == self.version, "wrong symbol number"
            self.blocks = 1
            self.mask = value & 3
            self.mask_function = MASKS[(1, 4, 6, 7)[self.mask]]
        else:
            self.level = "MLHQ"[value >> 3]
            data, blocks = BLOCKS[self.level].split()[self.version - 1].split("/")
            self.data_bits = int(data) * 8
            self.blocks = int(blocks)
            self.mask = value & 7
            self.mask_function = MASKS[self.mask]

    def _bits(self):
        """All other modules without their mask, in the order of 6.7.3"""
        bits = []
        size = self.size
        columns = [x for x in range(size - 1, -1, -1) if x != (0 if self.micro else 6)]
        for i in range(0, len(columns), 2):
            up = i % 4 == 0
            for y in range(size - 1, -1, -1) if up else range(size):
                for x in columns[i : i + 2]:
                    if (x, y) not in self.known:
                        bits.append(self.rows[y][x] ^ self.mask_function(x, y))
        return bits

    def _blocks(self, bits):
        if self.micro:
            assert len(bits) == self.data_bits + self.correction * 8
            data = bits[: self.data_bits]
            half = [0] * (self.data_bits % 8)  # the last codeword of M1 and M3 has 4 bits
            _check(_bytes(data + half) + _bytes(bits[self.data_bits :]), self.correction)
        else:
            count = len(bits) // 8
            assert not any(bits[count * 8 :]), "remainder bits"
            codewords = _bytes(bits[: count * 8])
            size = self.data_bits // 8
            short = size // self.blocks
            long_blocks = size % self.blocks
            correction, rest = divmod(count - size, self.blocks)
            assert not rest
            blocks = [[] for _ in range(self.blocks)]
            position = 0
            for i in range(short + 1):
                first = 0 if i < short else self.blocks - long_blocks
                for block in blocks[first:]:
                    block.append(codewords[position])
                    position += 1
            data = []
            for block in blocks:
                data += [value >> i & 1 for value in block for i in range(7, -1, -1)]
            for i, block in enumerate(blocks):
                _check(bytes(block) + codewords[size + i :: self.blocks], correction)
        self._segments(data)

    def _segments(self, bits):
        """6.4"""
        self.position = 0

        def take(count):
            value = 0
            for bit in bits[self.position : self.position + count]:
                value = value << 1 | bit
            self.position += count
            return value

        end = len(bits)
        if self.micro:
            terminator = self.version * 2 + 1
        else:
            terminator = 4
        while end - self.position >= terminator:
            if self.micro:
                if not any(bits[self.position : self.position + terminator]):
                    break
                mode = 1 << take(self.version - 1)
            else:
                mode = take(4)
                if not mode:
                    self.position -= 4
                    break
            self.segments.append(self._segment(mode, take))
            assert self.position <= end, "a segment is longer than the symbol"
        # 6.4.9 and 6.4.10: terminator, zeros up to the next codeword, then the pad codewords
        self.used_bits = self.position
        pad = min(self.position + terminator, end)
        pad = min(-(-pad // 8) * 8, end)
        assert not any(bits[self.position : pad]), "terminator"
        expected = [int(bit) for bit in "1110110000010001"] * (end // 16 + 1)
        full = end // 8 * 8
        assert bits[pad:full] == expected[: max(full - pad, 0)], "pad codewords"
        assert not any(bits[max(full, pad) :]), "last half codeword"

    def _segment(self, mode, take):
        if mode == 3:
            return "append", (take(4), take(4) + 1, take(8))
        if mode == 5:
            return "gs1", None
        if mode == 9:
            return "fnc1", take(8)
        if mode == 7:
            return "eci", _eci(take)
        group = (self.version > 9) + (self.version > 26)
        kind = {1: 0, 2: 1, 4: 2, 8: 3}[mode]
        if self.micro:
            length = self.version + (2, 1, 1, 0)[kind]
        else:
            length = ((10, 12, 14), (9, 11, 13), (8, 16, 16), (8, 10, 12))[kind][group]
        count = take(length)
        name = ("numeric", "alphanumeric", "byte", "kanji")[kind]
        return name, (_numeric, _alphanumeric, _byte, _kanji)[kind](take, count)


def _eci(take):
    first = take(8)
    if first < 128:
        return first
    if first < 192:
        return (first & 63) << 8 | take(8)
    assert first < 224, "ECI"
    return (first & 31) << 16 | take(16)


def _numeric(take, count):
    text = ""
    for i in range(0, count, 3):
        digits = min(count - i, 3)
        text += f"{take(digits * 3 + 1):0{digits}}"
    assert len(text) == count, "digits"
    return text.encode()


def _alphanumeric(take, count):
    text = ""
    for _ in range(count // 2):
        value = take(11)
        text += ALPHANUMERIC[value // 45] + ALPHANUMERIC[value % 45]
    if count % 2:
        text += ALPHANUMERIC[take(6)]
    return text.encode()


def _byte(take, count):
    return bytes([take(8) for _ in range(count)])


def _kanji(take, count):
    data = b""
    for _ in range(count):
        high, low = divmod(take(13), 0xC0)
        value = high << 8 | low
        value += 0x8140 if value < 0x1F00 else 0xC140
        data += value.to_bytes(2, "big")
    return data


def _bytes(bits):
    return bytes(int("".join(map(str, bits[i : i + 8])), 2) for i in range(0, len(bits), 8))


def _with_check_bits(value, count, divisor):
    """Annex C and D"""
    rest = value << count
    while rest.bit_length() > count:
        rest ^= divisor << rest.bit_length() - divisor.bit_length()
    return value << count | rest


def _multiply(a, b):
    """In GF(256), 6.5.2"""
    result = 0
    while b:
        if b & 1:
            result ^= a
        a = a << 1 ^ (0b100011101 if a & 128 else 0)
        b >>= 1
    return result


_TIMES = {}  # multiplication tables


def _check(block, correction):
    """A block without errors is 0 at 2**0, 2**1, ... , as many as it has check codewords"""
    root = 1
    for _ in range(correction):
        if root not in _TIMES:
            _TIMES[root] = bytes(_multiply(value, root) for value in range(256))
        times_root = _TIMES[root]
        value = 0
        for codeword in block:
            value = times_root[value] ^ codeword
        assert value == 0, "Reed-Solomon codewords"
        root = _multiply(root, 2)
