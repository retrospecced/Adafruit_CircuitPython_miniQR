# SPDX-FileCopyrightText: 2026 retrospecced
#
# SPDX-License-Identifier: MIT
"""
`adafruit_miniqr.masks`
====================================================

Finds the best mask for ``adafruit_miniqr``. It is loaded by itself when ``QRCode.make`` is called
without a ``mask_pattern``.

* Author(s): retrospecced

"""

# The matrix is searched in strips. A strip has 16 new columns, 4 columns to the left of them and
# 10 to the right, because a pattern can reach that far. These 30 bits are the most that is still a
# small integer in CircuitPython, which needs no RAM and exists on all boards. A strip has the
# leftmost column in its highest bit. Shifts only go to the right, so that it never gets larger.
_NEW = 0x3FFFC00  # the 16 new columns
_NEXT = 0x1FFFE00  # the columns to the right of these


def best_mask(qrcode, used) -> int:
    """Try all masks on a finished QR code without a mask, and return the best one
    (ISO/IEC 18004:2006, 6.8.2.1)"""
    best = 0
    lowest = 1 << 29
    for mask_pattern in range(8):
        qrcode._draw_format(mask_pattern, used)
        qrcode._apply_mask(mask_pattern, used)
        score = penalty(qrcode.matrix, lowest)
        qrcode._apply_mask(mask_pattern, used)  # take it back
        if score < lowest:
            lowest = score
            best = mask_pattern
    return best


def penalty(matrix, limit: int = 1 << 29) -> int:
    """The penalty points of a QR code: the lower, the easier it is to scan. Stops early when
    ``limit`` is reached."""
    size = matrix.width
    dark_modules = 0
    score = 0
    for left in range(0, size, 16):
        # The columns of this strip that are inside of the symbol
        inside = 0x3FFFFFFF if left else _NEW | 0x3FF
        if size - left < 26:
            inside &= -1 << 26 - (size - left)
        rows = _strip(matrix, left // 8)
        dark_modules += sum([_count(dark & _NEW) for dark in rows])
        score += _rows(rows, inside)
        if score >= limit:
            return score
        score += _columns(rows, inside & _NEW)
        if score >= limit:
            return score
    # Each full 5% away from 50% dark modules
    total = size * size
    return score + abs(dark_modules * 20 - total * 10) // total * 10


def _count(bits: int) -> int:
    """Number of ones in up to 30 bits. ``bin(bits).count("1")`` takes 10 times as long."""
    bits -= bits >> 1 & 0x15555555  # pairs of bits
    bits = (bits & 0x33333333) + (bits >> 2 & 0x33333333)  # groups of 4
    bits = bits + (bits >> 4) & 0x0F0F0F0F  # and of 8
    bits += bits >> 8
    return bits + (bits >> 16) & 63


def _strip(matrix, column: int) -> list:
    """The strip whose new columns start at byte ``column``, for all rows"""
    # One empty byte before the first row and enough of them after the last one
    stride = matrix.stride
    rows = []
    for start in range(0, len(matrix.buffer), stride):
        row = b"\0" + matrix.buffer[start : start + stride] + b"\0\0\0\0"
        rows.append(
            (row[column] & 15) << 26
            | row[column + 1] << 18
            | row[column + 2] << 10
            | row[column + 3] << 2
            | row[column + 4] >> 6
        )
    return rows


def _rows(rows: list, inside: int) -> int:
    """Points for what is seen along the rows, and for blocks"""
    score = 0
    last_dark = last_light = 0
    for dark in rows:
        light = dark ^ inside
        # Five or more modules of the same color: 3 points, and 1 for each further one.
        # ``runs`` has a 1 at the last module of each group of five.
        dark_2 = dark & dark >> 1
        light_2 = light & light >> 1
        light_4 = light_2 & light_2 >> 2
        runs = dark_2 & dark_2 >> 2 & dark >> 4 | light_4 & light >> 4
        if runs:
            score += _count(runs & _NEW) + 2 * _count(runs >> 1 & ~runs & _NEXT)
        # 2x2 modules of the same color: 3 points
        blocks = (dark_2 & last_dark | light_2 & last_light) & _NEW
        if blocks:
            score += 3 * _count(blocks)
        last_dark = dark_2
        last_light = light_2
        # The pattern of a finder, with four light modules before or after it, which can also be
        # in the margin: 40 points
        finder = (
            dark >> 10 & light >> 9 & dark >> 8 & dark >> 7 & dark >> 6 & light >> 5 & dark >> 4
        )
        if finder:
            light = dark ^ 0x3FFFFFFF
            light &= light >> 1
            light &= light >> 2
            finder &= (light | light >> 11) & 0xFFFF
        if finder:
            score += 40 * _count(finder)
    return score


def _columns(rows: list, inside: int) -> int:
    """The same along the columns, without the blocks"""
    score = 0
    size = len(rows)
    rows = [dark & inside for dark in rows]
    lights = [dark ^ inside for dark in rows]
    last_runs = last_dark = last_light = 0
    for y in range(3, size):
        runs = rows[y] & last_dark | lights[y] & last_light
        if runs or last_runs:
            score += _count(runs) + 2 * _count(last_runs & ~runs)
        last_runs = runs
        # The last four modules
        last_dark = rows[y] & rows[y - 1] & rows[y - 2] & rows[y - 3]
        last_light = lights[y] & lights[y - 1] & lights[y - 2] & lights[y - 3]
    score += 2 * _count(last_runs)
    for y in range(size - 6):
        finder = rows[y] & lights[y + 1] & rows[y + 2] & rows[y + 3] & rows[y + 4]
        finder &= lights[y + 5] & rows[y + 6]
        if finder:
            before = after = finder
            for i in range(1, 5):
                if y >= i:
                    before &= lights[y - i]
                if y + 6 + i < size:
                    after &= lights[y + 6 + i]
            score += 40 * _count(before | after)
    return score
