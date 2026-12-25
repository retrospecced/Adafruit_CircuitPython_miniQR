# SPDX-FileCopyrightText: 2009 Kazuhiko Arase
# SPDX-FileCopyrightText: 2021 ladyada for Adafruit Industries
# SPDX-FileCopyrightText: 2026 retrospecced
#
# SPDX-License-Identifier: MIT

# Based on the Javascript library, ported by Sam Curren
# QRCode for Javascript
# http://d-project.googlecode.com/svn/trunk/misc/qrcode/js/qrcode.js
#
# Minimized for CircuitPython by ladyada for adafruit industries
#
# The word "QR Code" is registered trademark of
# DENSO WAVE INCORPORATED
# http://www.denso-wave.com/qrcode/faqpatent-e.html
"""
`adafruit_miniqr`
====================================================

A non-hardware dependant miniature QR generator library. All native Python!

* Author(s): ladyada, retrospecced

Implementation Notes
--------------------

**Hardware:**

* Any!

**Software and Dependencies:**

* Python 3

The section numbers in the comments are those of ISO/IEC 18004:2006. In the 2015 edition they are
one higher: 6.8 is 7.8 there.

This file makes QR codes of the sizes 1 to 9. That is what fits on displays up to 64 pixels high:
size 9 is 53 modules, or 61 with the margin. Everything else is in files of its own, which are only
loaded when they are needed, so a program doesn't spend RAM on what it doesn't use:

* ``adafruit_miniqr.large``: the sizes 10 to 40 (loaded by itself, when the data needs them)
* ``adafruit_miniqr.masks``: finds the best mask (loaded by ``QRCode.make``, unless you choose one)
* ``adafruit_miniqr.segments``: Kanji, character sets, GS1, mixed data, one message in several codes
* ``adafruit_miniqr.micro``: Micro QR codes, for very small displays

"""

try:
    from typing import Optional, Tuple, Union
except ImportError:
    pass

__version__ = "0.0.0+auto.0"
__repo__ = "https://github.com/adafruit/Adafruit_CircuitPython_miniQR.git"

# Error correction levels, with the values that the format information uses (6.9.1)
M = 0
L = 1
H = 2
Q = 3

# Kinds of data. The mode indicator of a QR code is 1 << kind (6.4.1, Table 2)
NUMERIC = 0
ALPHANUMERIC = 1
BYTE = 2
KANJI = 3
RAW = -1  # bits that contain their own mode indicator, and have no character count

_ALPHANUMERIC_SET = "0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ $%*+-./:"

# Length of the character count for each kind, in sizes 1-9, 10-26 and 27-40 (6.4.1, Table 3)
_COUNT_BITS = b"\x0a\x0c\x0e\x09\x0b\x0d\x08\x10\x10\x08\x0a\x0c"

# Error correction codewords per block and number of blocks, for the levels M, L, H and Q of the
# sizes 1 to 9 (6.5.1, Table 9)
_BLOCKS = (
    b"\x0a\x01\x07\x01\x11\x01\x0d\x01"
    b"\x10\x01\x0a\x01\x1c\x01\x16\x01"
    b"\x1a\x01\x0f\x01\x16\x02\x12\x02"
    b"\x12\x02\x14\x01\x10\x04\x1a\x02"
    b"\x18\x02\x1a\x01\x16\x04\x12\x04"
    b"\x10\x04\x12\x02\x1c\x04\x18\x04"
    b"\x12\x04\x14\x02\x1a\x05\x12\x06"
    b"\x16\x04\x18\x02\x1a\x06\x16\x06"
    b"\x16\x05\x1e\x02\x18\x08\x14\x08"
)


class QRCode:
    """The generator class for QR code matrices"""

    _MASKS = 8  # number of masks
    _TIMING = 6  # column of the vertical timing pattern, which holds no data
    _terminator = 4  # bits

    def __init__(self, *, qr_type: Optional[int] = None, error_correct: int = L):
        """Initialize an empty QR code. You can define the ``qr_type`` (size)
        of the code matrix, or have the library auto-select the smallest
        match. Default ``error_correct`` is type L (7%), but you can select M (15%),
        Q (25%) or H (30%).

        :param int qr_type: The size, 1 (21x21 modules) to 40 (177x177 modules)
        :param int error_correct: The error correction level: ``L``, ``M``, ``Q`` or ``H``
        """
        if error_correct not in {L, M, Q, H}:
            raise ValueError("error_correct must be L, M, Q or H")
        self.type = qr_type
        self.ECC = error_correct
        self.matrix = None
        self.module_count = 0
        self.data_list = []
        self._automatic = None  # the size that was selected automatically

    def add_data(self, data: Union[bytes, bytearray, str], kind: Optional[int] = None) -> None:
        """Add more data to the QR code. Text is stored as UTF-8. Digits, and capital letters with
        digits, take less room than other data. This is used if all of ``data`` allows it.

        :param data: The data to add
        :param int kind: How to store it: ``NUMERIC``, ``ALPHANUMERIC`` or ``BYTE``. Leave it
          out for the shortest that is possible.
        """
        if isinstance(data, str):
            data = data.encode("utf-8")
        data = bytes(data)
        shortest = _kind_of(data)
        if kind is None:
            kind = shortest
        elif not shortest <= kind <= BYTE:
            raise ValueError("Data doesn't match this kind")
        size = len(data)
        if kind == NUMERIC:
            bits = (size * 10 + 2) // 3
        elif kind == ALPHANUMERIC:
            bits = (size * 11 + 1) // 2
        else:
            bits = size * 8
        self.add_segment((kind, size, bits, data))

    def add_segment(self, segment: Tuple[int, int, int, bytes]) -> None:
        """Add a segment that was made by one of the functions in ``adafruit_miniqr.segments``"""
        self.data_list.append(segment)

    def make(self, *, mask_pattern: Optional[int] = None) -> None:
        """Perform the actual generation of the QR matrix. The result is in ``matrix``. If the
        data doesn't fit, there is a RuntimeError, and ``matrix`` is None.

        :param int mask_pattern: The mask to use, 0 to 7. If you leave it out, all of them are
          tried and the best is used, as the standard demands. A fixed mask is faster and needs
          less RAM, but the code may have large areas or patterns that are harder to scan.
        """
        self.matrix = None  # never leave an old code there; this also frees its RAM
        if mask_pattern is not None and not 0 <= mask_pattern < self._MASKS:
            raise ValueError(f"mask_pattern must be 0 to {self._MASKS - 1}")
        if not self.type or self.type == self._automatic:
            self.type = self._automatic = self._smallest_type()
        codewords = self._codewords()
        self.module_count = self._size()
        self.matrix = QRBitMatrix(self.module_count, self.module_count)
        used = QRBitMatrix(self.module_count, self.module_count)
        self._draw_patterns(used)
        self._draw_codewords(codewords, used)
        codewords = None
        if mask_pattern is None:
            mask_pattern = self._best_mask(used)
        self._draw_format(mask_pattern, used)
        self._apply_mask(mask_pattern, used)

    # Size of the symbol. Micro QR codes have other rules for the methods from here to _best_mask

    def _size(self) -> int:
        """Width and height in modules"""
        if not 1 <= self.type <= 40:
            raise ValueError("qr_type must be 1 to 40")
        return self.type * 4 + 17

    def _smallest_type(self) -> int:
        """The smallest size that has room for the data"""
        for qr_type in range(1, 41):
            if self._length(qr_type) <= self._capacity(qr_type)[0]:
                return qr_type
        raise RuntimeError("Too much data for a QR code")

    def _capacity(self, qr_type: int) -> Tuple[int, int, int]:
        """Number of data bits, of error correction codewords per block, and of blocks"""
        table = _BLOCKS
        index = qr_type * 8 - 8 + self.ECC * 2
        if qr_type > 9:
            from adafruit_miniqr.large import BLOCKS as table  # noqa: PLC0415

            index -= 72
        correction = table[index]
        blocks = table[index + 1]
        # All modules, without the finder and timing patterns and the format information
        modules = (qr_type * 16 + 128) * qr_type + 64
        if qr_type > 1:  # without the alignment patterns, some of which are on a timing pattern
            count = qr_type // 7 + 2
            modules -= (count * 25 - 10) * count - 55
        if qr_type > 6:  # without the version information
            modules -= 36
        return (modules // 8 - correction * blocks) * 8, correction, blocks

    def _header(self, kind: int, qr_type: int) -> Tuple[int, int, int]:
        """The mode indicator, its length, and the length of the character count"""
        return 1 << kind, 4, _COUNT_BITS[kind * 3 + (qr_type > 9) + (qr_type > 26)]

    def _best_mask(self, used: "QRBitMatrix") -> int:
        """Try all masks and return the best one"""
        from adafruit_miniqr.masks import best_mask  # noqa: PLC0415

        return best_mask(self, used)

    def _length(self, qr_type: int) -> int:
        """Number of bits that the data takes in this size"""
        length = 0
        for kind, _, bits, _ in self.data_list:
            length += bits
            if kind != RAW:
                header = self._header(kind, qr_type)
                length += header[1] + header[2]
        return length

    def _codewords(self) -> bytearray:
        """The data as it is drawn: with headers, padding and error correction (6.4 to 6.6)"""
        self._size()  # checks the type
        capacity, correction, blocks = self._capacity(self.type)
        length = self._length(self.type)
        if length > capacity:
            raise RuntimeError(f"Code length overflow: {length} > {capacity}")
        buffer = _BitBuffer((capacity + 7) // 8)
        for kind, count, bits, data in self.data_list:
            if kind != RAW:
                mode, mode_bits, count_bits = self._header(kind, self.type)
                buffer.put(mode, mode_bits)
                buffer.put(count, count_bits)
            _put_data(buffer, kind, bits, data)
        # The terminator and the rest of its last byte are zeros, like the whole buffer
        pad = 0xEC
        for i in range((length + self._terminator + 7) // 8, capacity // 8):
            buffer.buffer[i] = pad
            pad ^= 0xEC ^ 0x11
        return _add_error_correction(buffer.buffer, correction, blocks)

    def _draw_patterns(self, used: "QRBitMatrix") -> None:
        """Draw everything that doesn't depend on the data, and mark in ``used`` all modules that
        hold no data (6.7.2)"""
        last = self.module_count - 1
        for x, y in ((3, 3), (last - 3, 3), (3, last - 3)):
            self._draw_square(x, y, 4, 0b01011, used)
        if self.type > 1:  # alignment patterns; this gives the positions of Annex E
            count = self.type // 7 + 2
            step = (self.type * 8 + count * 3 + 5) // (count * 4 - 4) * 2
            centers = [6] + [last - 6 - step * i for i in range(count - 1)]
            for y in centers:
                for x in centers:
                    if not used[x, y]:  # not on a finder pattern
                        self._draw_square(x, y, 2, 0b101, used)
        for i in range(8, last - 7):  # timing patterns
            self._draw(i, 6, i % 2 == 0, used)
            self._draw(6, i, i % 2 == 0, used)
        if self.type > 6:  # version information (6.10)
            bits = _bch(self.type, 12, 0x1F25)
            for i in range(18):
                self._draw(last - 10 + i % 3, i // 3, bits >> i & 1, used)
                self._draw(i // 3, last - 10 + i % 3, bits >> i & 1, used)
        self._draw_format(0, used)

    def _draw_format(self, mask_pattern: int, used: "QRBitMatrix") -> None:
        """Draw the format information: error correction level and mask (6.9.1)"""
        last = self.module_count - 1
        bits = _bch(self.ECC << 3 | mask_pattern, 10, 0x537) ^ 0x5412
        for i in range(15):
            dark = bits >> i & 1
            if i < 8:
                self._draw(8, i + (i > 5), dark, used)
                self._draw(last - i, 8, dark, used)
            else:
                self._draw(8, last - 14 + i, dark, used)
                self._draw(15 - i - (i > 8), 8, dark, used)
        self._draw(8, last - 7, True, used)  # always dark

    def _draw(self, x: int, y: int, dark: int, used: "QRBitMatrix") -> None:
        """Draw one module that holds no data"""
        self.matrix[x, y] = dark
        used[x, y] = True

    def _draw_square(self, x: int, y: int, radius: int, rings: int, used: "QRBitMatrix") -> None:
        """Draw a finder or alignment pattern around (x, y). ``rings`` has a bit for each distance
        from the center: 1 is dark. What is outside of the symbol is left out."""
        for i in range(max(y - radius, 0), min(y + radius + 1, self.module_count)):
            for j in range(max(x - radius, 0), min(x + radius + 1, self.module_count)):
                self._draw(j, i, rings >> max(abs(i - y), abs(j - x)) & 1, used)

    def _draw_codewords(self, codewords: bytearray, used: "QRBitMatrix") -> None:
        """Draw the data into the free modules: in pairs of columns from right to left, by turns
        upwards and downwards (6.7.3)"""
        stride = self.matrix.stride
        buffer = self.matrix.buffer
        used = used.buffer
        up = range(len(buffer) - stride, -1, -stride)
        down = range(0, len(buffer), stride)
        index = 0
        bit = 0
        value = 0
        x = self.module_count - 1
        while x > 0:
            if x == self._TIMING:
                x -= 1
            pair = ((x >> 3, 0x80 >> (x & 7)), ((x - 1) >> 3, 0x80 >> ((x - 1) & 7)))
            for row in up:
                for column, module in pair:
                    i = row + column
                    if not used[i] & module:
                        if not bit:
                            if index == len(codewords):
                                return  # the rest are remainder bits, which are zeros
                            bit = 0x80
                            value = codewords[index]
                            index += 1
                        if value & bit:
                            buffer[i] |= module
                        bit >>= 1
            up, down = down, up
            x -= 2

    def _apply_mask(self, mask_pattern: int, used: "QRBitMatrix") -> None:
        """Invert the data modules that the mask selects. Doing it again takes it back (6.8.1)"""
        stride = self.matrix.stride
        buffer = self.matrix.buffer
        used = used.buffer
        pad = (1 << (stride * 8 - self.module_count)) - 1  # unused bits at the end of each row
        rows = [_mask_row(mask_pattern, y) for y in range(12)]  # then it repeats
        for y in range(self.module_count):
            row = rows[y % 12]
            i = y * stride
            for j in range(stride):
                buffer[i + j] ^= row[j % 3] & ~used[i + j]
            buffer[i + j] &= ~pad


class QRBitMatrix:
    """The modules of a QR code. ``matrix[x, y]`` is True if the module in column ``x`` and row
    ``y`` is dark. (0, 0) is at the top left.

    A QR code needs a margin of 4 light modules on all sides, and a Micro QR code one of 2. The
    margin is not part of the matrix.

    ``buffer`` has the same as packed bits. Each row starts with a new byte and has ``stride``
    bytes. The leftmost module is the highest bit."""

    def __init__(self, width: int, height: int):
        self.width = width
        self.height = height
        self.stride = (width + 7) // 8
        self.buffer = bytearray(self.stride * height)

    def __repr__(self) -> str:
        b = ""
        for y in range(self.height):
            for x in range(self.width):
                if self[x, y]:
                    b += "X"
                else:
                    b += "."
            b += "\n"
        return b

    def _index(self, key: Tuple[int, int]) -> int:
        x, y = key
        if not (0 <= x < self.width and 0 <= y < self.height):
            raise IndexError("Outside of the QR code")
        return y * self.stride + (x >> 3)

    def __getitem__(self, key: Tuple[int, int]) -> bool:
        return bool(self.buffer[self._index(key)] & (0x80 >> (key[0] & 7)))

    def __setitem__(self, key: Tuple[int, int], value: int) -> None:
        i = self._index(key)
        if value:
            self.buffer[i] |= 0x80 >> (key[0] & 7)
        else:
            self.buffer[i] &= ~(0x80 >> (key[0] & 7))


class _BitBuffer:
    """Storage class for a length of individual bits"""

    def __init__(self, size: int):
        self.buffer = bytearray(size)
        self.length = 0  # in bits

    def put(self, num: int, length: int) -> None:
        """Add the lowest ``length`` bits of a number, the highest of them first"""
        while length > 0:
            free = 8 - self.length % 8  # bits in the current byte
            count = min(free, length)
            length -= count
            self.buffer[self.length // 8] |= (num >> length & (1 << count) - 1) << free - count
            self.length += count


def _kind_of(data: bytes) -> int:
    """The shortest way to store the data"""
    kind = NUMERIC if data else BYTE
    for byte in data:
        if not 48 <= byte <= 57:
            if chr(byte) not in _ALPHANUMERIC_SET:
                return BYTE
            kind = ALPHANUMERIC
    return kind


def _put_data(buffer: _BitBuffer, kind: int, bits: int, data: bytes) -> None:
    """Add the data of a segment, without its header"""
    if kind == NUMERIC:  # 3 digits in 10 bits, 2 in 7, 1 in 4 (6.4.3)
        for i in range(0, len(data), 3):
            digits = data[i : i + 3]
            buffer.put(int(digits), len(digits) * 3 + 1)
    elif kind == ALPHANUMERIC:  # 2 characters in 11 bits, 1 in 6 (6.4.4)
        for i in range(0, len(data) - 1, 2):
            first = _ALPHANUMERIC_SET.find(chr(data[i]))
            buffer.put(first * 45 + _ALPHANUMERIC_SET.find(chr(data[i + 1])), 11)
        if len(data) % 2:
            buffer.put(_ALPHANUMERIC_SET.find(chr(data[-1])), 6)
    else:  # packed bits
        for i in range(bits // 8):
            buffer.put(data[i], 8)
        if bits % 8:
            buffer.put(data[-1] >> 8 - bits % 8, bits % 8)


def _add_error_correction(data: bytearray, correction: int, blocks: int) -> bytearray:
    """Split the data into blocks, calculate the Reed-Solomon codewords of each one, and
    interleave all (6.5.2 and 6.6)"""
    # Powers and logarithms of 2 in GF(256). They are only needed here, so they don't stay in RAM
    power = bytearray(510)
    log = bytearray(256)
    value = 1
    for i in range(255):
        power[i] = power[i + 255] = value
        log[value] = i
        value <<= 1
        if value > 255:
            value ^= 0x11D
    # The generator polynomial (x - 2**0) (x - 2**1) ..., as logarithms
    generator = bytearray(correction + 1)
    generator[0] = 1
    for i in range(correction):
        for j in range(i + 1, 0, -1):
            generator[j] ^= power[log[generator[j - 1]] + i]
    generator = bytes([log[value] for value in generator[1:]])

    size = len(data)
    short = size // blocks  # data codewords per block; the last blocks have one more
    result = bytearray(size + correction * blocks)
    start = 0
    for block in range(blocks):
        shift = blocks - size % blocks  # number of short blocks
        count = short + (block >= shift)
        rest = data[start : start + count] + bytearray(correction)
        start += count
        for i in range(count):
            result[i * blocks + block - (shift if i == short else 0)] = rest[i]
        for i in range(count):
            value = rest[i]
            if value:
                value = log[value]
                j = i
                for factor in generator:
                    j += 1
                    rest[j] ^= power[factor + value]
        for i in range(correction):
            result[size + i * blocks + block] = rest[count + i]
    return result


def _bch(value: int, length: int, divisor: int) -> int:
    """Add ``length`` bits of error correction to format or version information (Annex C and D)"""
    rest = value
    for _ in range(length):
        rest <<= 1
        if rest >> length:
            rest ^= divisor
    return value << length | rest


def _mask_row(mask_pattern: int, y: int) -> bytes:
    """The first 24 modules in row ``y`` of a mask. It repeats after 6 modules (6.8.1, Table 10)"""
    row = 0
    for x in range(6):
        if mask_pattern == 0:
            value = x + y
        elif mask_pattern == 1:
            value = y
        elif mask_pattern == 2:
            value = x % 3
        elif mask_pattern == 3:
            value = (x + y) % 3
        elif mask_pattern == 4:
            value = x // 3 + y // 2
        elif mask_pattern == 5:
            value = x * y % 6
        elif mask_pattern == 6:
            value = x * y % 2 + x * y % 3
        else:
            value = x + y + x * y % 3
        if mask_pattern not in {2, 3, 5}:
            value %= 2
        row = row << 1 | (value == 0)
    row *= 0b1000001000001000001
    return bytes((row >> 16, row >> 8 & 255, row & 255))
