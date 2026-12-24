import re
import tomllib
from pathlib import Path

import pytest

from unfself_ui import __version__

ROOT = Path(__file__).resolve().parents[1]


def read(name):
    return (ROOT / name).read_text(encoding="utf-8")


def test_project_metadata_matches_the_app_version():
    assert tomllib.loads(read("pyproject.toml"))["project"]["version"] == __version__


@pytest.mark.parametrize("name, pattern", [
    ("packaging/installer.iss", r'#define AppVersion "(.+?)"'),
    ("packaging/posix.spec", r"'CFBundle(?:ShortVersionString|Version)': '(.+?)'"),
    ("packaging/version-info.txt", r"'(?:File|Product)Version', '(.+?)'"),
    ("README.md", r"/ps4-unfself-ui-(.+?)-(?:windows|macos|linux)-"),
])
def test_release_files_name_the_app_version(name, pattern):
    assert set(re.findall(pattern, read(name))) == {__version__}


def test_windows_file_version_matches_the_app_version():
    numbers = tuple(int(part) for part in __version__.split(".")) + (0,)
    found = re.findall(r"(?:file|prod)vers=\(([\d, ]+)\)", read("packaging/version-info.txt"))
    assert [tuple(int(part) for part in entry.split(",")) for entry in found] == [numbers, numbers]


def test_changelog_starts_with_the_app_version():
    assert re.search(r"^## (.+)$", read("CHANGELOG.md"), re.MULTILINE).group(1) == __version__
