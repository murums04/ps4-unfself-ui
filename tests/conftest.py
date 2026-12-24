import os
from pathlib import Path

# Real windows need a display and depend on which of them the system gives the keyboard focus.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")


def pytest_configure(config):
    # pytest creates --basetemp without parents; a fresh checkout has no .work folder.
    Path(config.rootpath, ".work").mkdir(exist_ok=True)
