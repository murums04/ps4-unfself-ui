# Building

You need Python 3.12. Every download has to be built on the system it is made for. The build runs the tests and writes the downloads to `packages/`.

## Windows

You need Inno Setup (tested with 7.1.0).

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements-build.txt
powershell -ExecutionPolicy Bypass -File scripts\build.ps1 -IsccPath "C:\Path\To\Inno Setup\ISCC.exe"
.venv\Scripts\python.exe scripts\verify_packages.py
.venv\Scripts\python.exe scripts\verify_release.py
```

## macOS and Linux

macOS needs the Xcode command line tools. Linux needs `dpkg-deb`, `desktop-file-validate` and `xvfb-run`, plus the Qt and X11 libraries listed in `.github/workflows/build.yml`.

```sh
python3 -m venv .venv
.venv/bin/python -m pip install -r requirements-build.txt
.venv/bin/python scripts/build_posix.py
.venv/bin/python scripts/verify_posix.py
```

## Development

```sh
.venv/bin/python -m pip install --no-deps -e .
.venv/bin/python -m unfself_ui
.venv/bin/python -m pytest -q
```

On Windows use `.venv\Scripts\python.exe`.

## Command line

```sh
ps4-unfself-ui --convert eboot.bin --output-dir output --report result.json
```

This converts without opening a window. The output folder has to exist and the report file must not exist yet.
