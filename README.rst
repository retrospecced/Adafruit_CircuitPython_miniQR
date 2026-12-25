Introduction
============

.. image:: https://readthedocs.org/projects/adafruit-circuitpython-miniqr/badge/?version=latest
    :target: https://docs.circuitpython.org/projects/miniqr/en/latest/
    :alt: Documentation Status

.. image:: https://raw.githubusercontent.com/adafruit/Adafruit_CircuitPython_Bundle/main/badges/adafruit_discord.svg
    :target: https://adafru.it/discord
    :alt: Discord

.. image:: https://github.com/adafruit/Adafruit_CircuitPython_miniQR/workflows/Build%20CI/badge.svg
    :target: https://github.com/adafruit/Adafruit_CircuitPython_miniQR/actions/
    :alt: Build Status

.. image:: https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/astral-sh/ruff/main/assets/badge/v2.json
    :target: https://github.com/astral-sh/ruff
    :alt: Code Style: Ruff

A non-hardware dependant miniature QR generator library. All native Python!

Dependencies
=============
This driver depends on:

* `Adafruit CircuitPython <https://github.com/adafruit/circuitpython>`_

Please ensure all dependencies are available on the CircuitPython filesystem.
This is easily achieved by downloading
`the Adafruit library and driver bundle <https://github.com/adafruit/Adafruit_CircuitPython_Bundle>`_.

Installing from PyPI
====================

On supported GNU/Linux systems like the Raspberry Pi, you can install the driver locally `from
PyPI <https://pypi.org/project/adafruit-circuitpython-miniqr/>`_. To install for current user:

.. code-block:: shell

    pip3 install adafruit-circuitpython-miniqr

To install system-wide (this may be required in some cases):

.. code-block:: shell

    sudo pip3 install adafruit-circuitpython-miniqr

To install in a virtual environment in your current project:

.. code-block:: shell

    mkdir project-name && cd project-name
    python3 -m venv .venv
    source .venv/bin/activate
    pip3 install adafruit-circuitpython-miniqr

Usage Example
=============

.. code-block:: python

	import adafruit_miniqr

	qr = adafruit_miniqr.QRCode()
	qr.add_data(b'https://www.adafruit.com')
	qr.make()
	print(qr.matrix)

``qr.matrix[x, y]`` is ``True`` where the code is dark. (0, 0) is at the top left. Leave a light margin
of 4 modules on all sides when you display the code. Many phones can do with less, but the standard
demands it. Dark modules on a light background are read best.

What is loaded
==============

``import adafruit_miniqr`` only loads what the sizes 1 to 9 need. The rest is in files of its own.
You can delete those that you don't use, to save space.

============================  ================================================  =========================
File                          What it does                                      When it is loaded
============================  ================================================  =========================
``__init__``                  Sizes 1 to 9 with digits, letters and bytes       Always
``masks``                     Finds the best of the 8 masks                     By ``make()``, unless you
                                                                                give it a ``mask_pattern``
``large``                     Sizes 10 to 40                                    When the data needs them
``segments``                  Kanji, character sets (ECI), GS1, mixed data,     When you import it
                              one message in up to 16 codes
``micro``                     Micro QR codes                                    When you import it
============================  ================================================  =========================

Which size fits on a display
============================

=======================  ==================================  =======================================
Height of the display    Largest size, with its margin       Data at error correction level L
=======================  ==================================  =======================================
16 pixels                Micro QR code M1 (15 pixels)        5 digits
32 pixels                1 (29 pixels)                       17 bytes, 25 letters or 41 digits
64 pixels                9 (61 pixels)                       230 bytes, 335 letters or 552 digits
128 pixels               25 (125 pixels)                     1273 bytes, 1853 letters or 3057 digits
240 pixels or more       40 (185 pixels)                     2953 bytes, 4296 letters or 7089 digits
=======================  ==================================  =======================================

This is with one pixel for each module. A smaller code with larger modules is easier to scan. Letters
are capital letters, digits, spaces and ``$%*+-./:``. Everything else is stored as bytes.

Documentation
=============

API documentation for this library can be found on `Read the Docs <https://docs.circuitpython.org/projects/miniqr/en/latest/>`_.

For information on building library documentation, please check out `this guide <https://learn.adafruit.com/creating-and-sharing-a-circuitpython-library/sharing-our-docs-on-readthedocs#sphinx-5-1>`_.

Contributing
============

Contributions are welcome! Please read our `Code of Conduct
<https://github.com/adafruit/Adafruit_CircuitPython_miniQR/blob/main/CODE_OF_CONDUCT.md>`_
before contributing to help this project stay welcoming.
