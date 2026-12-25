# SPDX-FileCopyrightText: 2026 retrospecced
#
# SPDX-License-Identifier: MIT
"""
`adafruit_miniqr.micro`
====================================================

Micro QR codes: 11x11 to 17x17 modules, for very small displays. They have a single finder pattern
and need a margin of only 2 light modules. Many phone cameras can't read them, but apps with a
barcode library often can.

.. code-block:: python

    from adafruit_miniqr.micro import MicroQRCode

    qr = MicroQRCode()
    qr.add_data("CIRCUITPYTHON")
    qr.make()
    print(qr.matrix)

* Author(s): retrospecced

"""

try:
    from typing import Optional, Tuple
except ImportError:
    pass

from adafruit_miniqr import RAW, L, M, Q, QRBitMatrix, QRCode, _bch

# Data bits and error correction codewords of the 8 symbol numbers: M1, M2-L, M2-M, M3-L, M3-M,
# M4-L, M4-M, M4-Q (ISO/IEC 18004:2006, Tables 7, 9 and 13)
_DATA_BITS = b"\x14\x28\x20\x54\x44\x80\x70\x50"
_CORRECTION = b"\x02\x05\x06\x06\x08\x08\x0a\x0e"

_MASK_NUMBERS = b"\x01\x04\x06\x07"  # the numbers that its 4 masks have in a QR code (Table 10)


class MicroQRCode(QRCode):
    """The generator class for Micro QR codes. Use it like ``adafruit_miniqr.QRCode``"""

    _MASKS = 4
    _TIMING = 0

    def __init__(self, *, qr_type: Optional[int] = None, error_correct: Optional[int] = None):
        """
        :param int qr_type: The size, 1 (M1, 11x11 modules) to 4 (M4, 17x17 modules)
        :param int error_correct: ``L``, ``M``, or, only in size 4, ``Q``. Without it you get level
          L, and for up to 5 digits size 1, which can detect errors but not correct them.
        """
        if error_correct not in {None, L, M, Q}:
            raise ValueError("error_correct must be L, M or Q")
        super().__init__(qr_type=qr_type)
        self.ECC = error_correct

    @property
    def _terminator(self) -> int:
        return self.type * 2 + 1

    def _size(self) -> int:
        if not 1 <= self.type <= 4:
            raise ValueError("qr_type must be 1 to 4")
        if self._symbol_number(self.type) < 0:
            raise ValueError("This size doesn't have this error correction level")
        return self.type * 2 + 9

    def _smallest_type(self) -> int:
        for qr_type in range(1, 5):
            if self._length(qr_type) <= self._capacity(qr_type)[0]:
                return qr_type
        raise RuntimeError("Too much data for a Micro QR code")

    def _symbol_number(self, qr_type: int) -> int:
        """The number for size and error correction level, or -1 if they don't go together"""
        if qr_type == 1:
            return 0 if self.ECC is None else -1
        if self.ECC == Q:
            return 7 if qr_type == 4 else -1
        return qr_type * 2 - 3 + (self.ECC == M)

    def _capacity(self, qr_type: int) -> Tuple[int, int, int]:
        number = self._symbol_number(qr_type)
        if number < 0:
            return -1, 0, 1  # no room, not even for an empty text
        return _DATA_BITS[number], _CORRECTION[number], 1

    def _header(self, kind: int, qr_type: int) -> Tuple[int, int, int]:
        return kind, qr_type - 1, qr_type + b"\x02\x01\x01\x00"[kind]

    def _length(self, qr_type: int) -> int:
        for segment in self.data_list:
            if segment[0] == RAW:
                raise ValueError("Not possible in a Micro QR code")
            if segment[0] >= 1 << qr_type - 1:  # size 1 has only digits, size 2 no bytes
                return 1 << 20
        return super()._length(qr_type)

    def _codewords(self) -> bytearray:
        codewords = super()._codewords()
        # In the sizes 1 and 3 the last data codeword has only 4 bits (6.4.10). The standard doesn't
        # say how they enter the error correction. Everyone takes them as the upper half of a byte,
        # as super() did. They are drawn without the lower half, so close the gap.
        if self.type % 2:
            last = _DATA_BITS[self._symbol_number(self.type)] // 8
            for i in range(last, len(codewords) - 1):
                codewords[i] = codewords[i] & 0xF0 | codewords[i + 1] >> 4
                codewords[i + 1] = codewords[i + 1] << 4 & 0xF0
        return codewords

    def _draw_patterns(self, used: QRBitMatrix) -> None:
        for i in range(8, self.module_count):
            self._draw(i, 0, i % 2 == 0, used)
            self._draw(0, i, i % 2 == 0, used)
        self._draw_square(3, 3, 4, 0b01011, used)
        self._draw_format(0, used)

    def _draw_format(self, mask_pattern: int, used: QRBitMatrix) -> None:
        """Draw the format information: symbol number and mask (6.9.2)"""
        bits = _bch(self._symbol_number(self.type) << 2 | mask_pattern, 10, 0x537) ^ 0x4445
        for i in range(8):
            self._draw(8, i + 1, bits >> i & 1, used)
            self._draw(i + 1, 8, bits >> 14 - i & 1, used)

    def _apply_mask(self, mask_pattern: int, used: QRBitMatrix) -> None:
        super()._apply_mask(_MASK_NUMBERS[mask_pattern], used)

    def _best_mask(self, used: QRBitMatrix) -> int:
        """The mask that gives the most dark modules at the right and lower edges (6.8.2.2)"""
        best = 0
        highest = -1
        last = self.module_count - 1
        for mask_pattern in range(self._MASKS):
            self._apply_mask(mask_pattern, used)
            right = sum([self.matrix[last, i] for i in range(1, last + 1)])
            lower = sum([self.matrix[i, last] for i in range(1, last + 1)])
            self._apply_mask(mask_pattern, used)  # take it back
            score = min(right, lower) * 16 + max(right, lower)
            if score > highest:
                highest = score
                best = mask_pattern
        return best
