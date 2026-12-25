# SPDX-FileCopyrightText: 2026 retrospecced
#
# SPDX-License-Identifier: MIT
"""
`adafruit_miniqr.segments`
====================================================

Special kinds of data for ``adafruit_miniqr``. Each function makes one or more segments, which you
add with ``QRCode.add_segment``:

.. code-block:: python

    import adafruit_miniqr
    from adafruit_miniqr import segments

    qr = adafruit_miniqr.QRCode()
    qr.add_segment(segments.eci(26))  # the text is UTF-8
    qr.add_data("Grüße")
    qr.make()

In one QR code, ``structured_append`` comes first, then ``eci``, then ``gs1`` or ``fnc1``, then the
data. Of all this, only ``split`` and ``kanji`` work with Micro QR codes.

* Author(s): retrospecced

"""

try:
    from typing import List, Tuple, Union

    Segment = Tuple[int, int, int, bytes]
except ImportError:
    pass

from adafruit_miniqr import _ALPHANUMERIC_SET, ALPHANUMERIC, BYTE, KANJI, NUMERIC, RAW, _BitBuffer


def split(data: Union[bytes, str], qr_type: int = 1, *, micro: bool = False) -> "List[Segment]":
    """Split data into segments of different kinds, so that it takes as little room as possible
    (ISO/IEC 18004:2006, Annex J). ``QRCode.add_data`` uses one kind for all that you give it. Mixed
    data, such as capital letters and a long number, can get smaller this way.

    :param data: The data. Text is stored as UTF-8.
    :param int qr_type: The size that you expect, because the headers differ in length. For a QR
      code it only matters if it is 1 to 9, 10 to 26 or 27 to 40.
    :param bool micro: True for a Micro QR code, with the size 1 to 4
    """
    if isinstance(data, str):
        data = data.encode("utf-8")
    # The mode indicator and the character count for NUMERIC, ALPHANUMERIC and BYTE (Table 3)
    if micro:
        headers = (qr_type * 2 + 1, qr_type * 2, qr_type * 2)
    else:
        headers = ((14, 13, 12), (16, 15, 20), (18, 17, 20))[(qr_type > 9) + (qr_type > 26)]
    # All lengths are in sixths of a bit: a digit takes 10/3 bits and a letter 11/2
    headers = [bits * 6 for bits in headers]
    # The shortest length so far, if the last character is stored as NUMERIC, ALPHANUMERIC or BYTE
    lengths = headers
    # For each character and kind, the kind of the character before it: 2 bits each
    before = bytearray(len(data))
    unusable = 1 << 28
    for i in range(len(data)):
        costs = (
            20 if 48 <= data[i] <= 57 else unusable,
            33 if chr(data[i]) in _ALPHANUMERIC_SET else unusable,
            48,
        )
        # The best way to end the segment before this character. A segment has whole bits
        ends = [(length + 5) // 6 * 6 for length in lengths]
        shortest = min(ends)
        origin = ends.index(shortest)
        new = []
        for kind in (NUMERIC, ALPHANUMERIC, BYTE):
            length = lengths[kind]
            if i and shortest + headers[kind] < length:
                length = shortest + headers[kind]
                before[i] |= origin << kind * 2
            else:
                before[i] |= kind << kind * 2
            new.append(min(length + costs[kind], unusable))
        lengths = new
    # Go back from the best end
    lengths = [(length + 5) // 6 for length in lengths]
    kind = lengths.index(min(lengths))
    segments = []
    end = len(data)
    for i in range(end - 1, -1, -1):
        previous = before[i] >> kind * 2 & 3
        if previous != kind or not i:
            segments.insert(0, _segment(kind, data[i:end]))
            end = i
        kind = previous
    return segments


def _segment(kind: int, data: bytes) -> "Segment":
    size = len(data)
    bits = ((size * 10 + 2) // 3, (size * 11 + 1) // 2, size * 8)[kind]
    return kind, size, bits, data


def kanji(data: bytes) -> "Segment":
    """Japanese characters, in 13 bits each (6.4.6).

    :param bytes data: The characters in Shift JIS, 2 bytes each. CircuitPython can't convert text
      to it. On a computer, ``"日本".encode("shift_jis")`` does.
    """
    count = len(data) // 2
    buffer = _BitBuffer((count * 13 + 7) // 8)
    for i in range(0, len(data), 2):
        value = data[i] << 8 | data[i + 1] if i + 1 < len(data) else 0
        low = value & 0xFF
        known = 0x8140 <= value <= 0x9FFC or 0xE040 <= value <= 0xEBBF
        if not (known and 0x40 <= low <= 0xFC and low != 0x7F):
            raise ValueError("Not a Shift JIS character of 2 bytes")
        value -= 0x8140 if value < 0xE000 else 0xC140
        buffer.put((value >> 8) * 0xC0 + (value & 0xFF), 13)
    return KANJI, count, count * 13, bytes(buffer.buffer)


def eci(number: int) -> "Segment":
    """Name the character set of the data that follows (6.4.2): 26 is UTF-8, 3 is ISO 8859-1,
    which is the default. Most readers recognize UTF-8 without it, and some don't know it.

    :param int number: The number of the Extended Channel Interpretation, 0 to 999999
    """
    if not 0 <= number <= 999999:
        raise ValueError("ECI must be 0 to 999999")
    if number < 128:
        return _raw((7, 4), (number, 8))
    if number < 16384:
        return _raw((7, 4), (2, 2), (number, 14))
    return _raw((7, 4), (6, 3), (number, 21))


def gs1() -> "Segment":
    """Mark the data that follows as GS1 data with Application Identifiers (FNC1 in first
    position, 6.4.8.1). A field of variable length ends with ``%`` in a segment of capital letters
    and digits, and with the byte 0x1D in a segment of bytes. In the former, a real percent sign is
    written as ``%%``."""
    return _raw((5, 4))


def fnc1(indicator: Union[int, str]) -> "Segment":
    """Mark the data that follows as the format of an industry (FNC1 in second position, 6.4.8.2).

    :param indicator: The Application Indicator from AIM: a number from 0 to 99, or a letter
    """
    if isinstance(indicator, str):
        if len(indicator) != 1 or not ("a" <= indicator <= "z" or "A" <= indicator <= "Z"):
            raise ValueError("indicator must be 0 to 99 or a letter")
        indicator = ord(indicator) + 100
    elif not 0 <= indicator <= 99:
        raise ValueError("indicator must be 0 to 99 or a letter")
    return _raw((9, 4), (indicator, 8))


def structured_append(parts: List[bytes]) -> "List[Segment]":
    """The headers for one message in 2 to 16 QR codes, which can be scanned in any order (7).

    .. code-block:: python

        for header, part in zip(segments.structured_append(parts), parts):
            qr = adafruit_miniqr.QRCode()
            qr.add_segment(header)
            qr.add_data(part)

    :param parts: The data of each QR code, as bytes
    """
    if not 2 <= len(parts) <= 16:
        raise ValueError("A message can have 2 to 16 parts")
    parity = 0
    for part in parts:
        for byte in part:
            parity ^= byte
    last = len(parts) - 1
    return [_raw((3, 4), (i, 4), (last, 4), (parity, 8)) for i in range(last + 1)]


def _raw(*fields: Tuple[int, int]) -> "Segment":
    """A segment without a character count, from pairs of a number and its length in bits"""
    bits = sum([field[1] for field in fields])
    buffer = _BitBuffer((bits + 7) // 8)
    for number, length in fields:
        buffer.put(number, length)
    return RAW, 0, bits, bytes(buffer.buffer)
