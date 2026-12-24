# Third-party notices

## ps4_unfself

PS4 unfself by SocraticBliss (R). Big thanks to Znullptr and flatz; also zecoxao.

Source: https://github.com/SocraticBliss/ps4_unfself
Baseline: 794ed5460ea6d82def0ed661d05d8171fa09ce1b
License: GNU GPL version 3 (see LICENSE).

This project is a modified implementation by murums. It adds a GUI, validation, index-based segment mapping, streaming conversion, cancellation, safe output publication, tests and desktop packaging. It is not an official release by SocraticBliss.

## Runtime components

- Python 3.12: Python Software Foundation License and included third-party notices. See `licenses/Python.txt`. Source: https://www.python.org/downloads/source/
- OpenSSL 3.x, used by Qt for TLS on Linux: OpenSSL Project and contributors, Apache-2.0. See `licenses/OpenSSL.txt`. Source: https://github.com/openssl/openssl .
- PySide6 Essentials and Shiboken6 6.11.3: The Qt Company Ltd. and contributors. Distributed here under the open-source terms, with LGPL-3.0 and GPL-3.0 texts included. Source: https://github.com/pyside/pyside-setup/tree/v6.11.3
- Qt 6.11.3: The Qt Company Ltd. and contributors. Unmodified shared libraries under LGPL-3.0; included components also carry the notices collected under `licenses/Qt/`. Source: https://github.com/qt/qtbase/tree/v6.11.3 and https://github.com/qt/qtsvg/tree/v6.11.3
- PyInstaller: GPL-2.0-or-later with its bootloader distribution exception. See `licenses/PyInstaller.txt`. Source: https://github.com/pyinstaller/pyinstaller/tree/v6.22.3
- Inno Setup: Copyright (C) 1997-2026 Jordan Russell; portions Copyright (C) 2000-2026 Martijn Laan. Installer produced by https://jrsoftware.org/ . See `licenses/InnoSetup.txt`.
- Microsoft Visual C++ Runtime: Microsoft Corporation. Runtime DLLs are redistributed unmodified as supplied with the official Python and Qt wheels; these are system runtime components, not part of this project's GPL-licensed source.

Qt is dynamically linked in `_internal/PySide6` on Windows/Linux and in the macOS application bundle. Users may replace the shared Qt libraries with ABI-compatible modified builds; the application does not prevent replacement or reverse engineering for debugging those modifications. A modified macOS bundle needs a new local ad-hoc signature. Build instructions and dependency source locations accompany the application.

The `licenses/Qt/` collection holds upstream attribution records and the license texts they name. It covers more components than this application uses. Linux builds also collect copyrights, versions and source references of bundled system libraries under `licenses/Linux-runtime`.

The application source is supplied in the versioned source ZIP beside the binary downloads. Source locations for unmodified dependencies are listed above and in their collected notices.

## Brand assets

The unmodified white GitHub Invertocat (`assets/github.svg`) comes from the [GitHub Brand Toolkit](https://brand.github.com/foundations/logo). It marks the link to the source code. GitHub trademarks are not covered by the application's GPL.

The Ko-fi cup (`assets/kofi.png`) comes from the [Ko-fi Creator Kit](https://more.ko-fi.com/brand-assets) and links to https://ko-fi.com/murums . It belongs to Ko-fi and is not covered by the application's GPL.
