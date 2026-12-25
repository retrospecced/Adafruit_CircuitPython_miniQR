# SPDX-FileCopyrightText: 2026 retrospecced
# SPDX-License-Identifier: MIT
"""Smaller codes, other character sets, and one message in several codes"""

import adafruit_miniqr
from adafruit_miniqr import segments


def show(title, *parts):
    qr = adafruit_miniqr.QRCode()
    for part in parts:
        qr.add_segment(part)
    qr.make()
    print(f"{title}: size {qr.type}, {qr.module_count}x{qr.module_count} modules")
    print(qr.matrix)


# Digits take only 3 1/3 bits, and capital letters 5 1/2. split() uses that for parts of a text
link = "https://adafru.it/12345678901234567890123"
plain = adafruit_miniqr.QRCode()
plain.add_data(link)
plain.make()
print(f"In one piece: size {plain.type}")
show("In two pieces", *segments.split(link))

# Tell the reader that the text is UTF-8
show("UTF-8", segments.eci(26), *segments.split("5 €"))

# Japanese text in 13 bits per character. On a computer: "日本語".encode("shift_jis")
show("Kanji", segments.kanji(b"\x93\xfa\x96\x7b\x8c\xea"))

# A label with a GS1 article number, a quantity and a batch number
show("GS1", segments.gs1(), *segments.split("01049123451234593012%10ABC123"))

# One message in two codes, which can be scanned in any order
message = [b"First half, ", b"second half."]
headers = segments.structured_append(message)
for number, header in enumerate(headers):
    show(f"Part {number + 1}", header, *segments.split(message[number]))
