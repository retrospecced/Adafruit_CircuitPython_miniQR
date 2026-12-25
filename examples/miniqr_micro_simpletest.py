# SPDX-FileCopyrightText: 2026 retrospecced
# SPDX-License-Identifier: MIT
"""
Micro QR codes for very small displays. The smallest one has 11x11 modules, or 15x15 with the
margin of 2 light modules, and holds 5 digits. Many phone cameras can't read Micro QR codes. Try
an app for barcodes.
"""

from adafruit_miniqr.micro import MicroQRCode

for text in ("12345", "ADAFRUIT", "circuitpython"):
    qr = MicroQRCode()
    qr.add_data(text)
    qr.make()
    print(f"{text}: size M{qr.type}, {qr.module_count}x{qr.module_count} modules")
    print(qr.matrix)
