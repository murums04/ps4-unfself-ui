import json
import os
import shutil
import subprocess
import sys
from pathlib import Path
from types import SimpleNamespace

import pytest
from PySide6.QtCore import Qt

from unfself_ui import converter, native_theme


def test_posix_publication_preserves_existing_files(tmp_path, monkeypatch):
    temporary = tmp_path / "partial.tmp"
    temporary.write_bytes(b"complete ELF")
    source = tmp_path / "source.self"
    source.write_bytes(b"original")
    existing = tmp_path / "source.elf"
    existing.write_bytes(b"keep existing")
    monkeypatch.setattr(converter, "os", SimpleNamespace(name="posix", link=os.link))
    result = converter.publish_output(temporary, source, tmp_path)
    assert result.name == "source (2).elf"
    assert result.read_bytes() == b"complete ELF"
    assert existing.read_bytes() == b"keep existing"
    assert source.read_bytes() == b"original"
    assert not temporary.exists()


def test_ui_smoke_check_runs_event_loop(tmp_path):
    report = tmp_path / "ui.json"
    environment = os.environ.copy()
    environment["PYTHONPATH"] = str(Path(__file__).resolve().parents[1] / "src")
    result = subprocess.run([sys.executable, "-m", "unfself_ui", "--check-ui", str(report)],
                            env=environment, capture_output=True, timeout=30)
    assert result.returncode == 0, result.stderr.decode(errors="replace")
    record = json.loads(report.read_text())
    assert record["visible"] and record["width"] >= 860 and record["height"] >= 500
    assert record["platform"] and record["icon"] and record["tls"]


def test_packages_keep_only_the_qt_files_the_app_loads():
    from scripts.runtime_files import is_needed

    assert is_needed("PySide6/Qt/plugins/platforms/libqxcb.so", "linux")
    assert is_needed("PySide6/Qt/lib/libQt6Gui.so.6", "linux")
    assert is_needed("PySide6\\plugins\\tls\\qschannelbackend.dll", "win32")
    assert not is_needed("PySide6\\plugins\\tls\\qopensslbackend.dll", "win32")
    assert not is_needed("PySide6\\opengl32sw.dll", "win32")
    assert not is_needed("PySide6/Qt/plugins/tls/libqopensslbackend.dylib", "darwin")
    assert is_needed("libcrypto.so.3", "linux")
    assert not is_needed("libcrypto-3.dll", "win32")
    assert not is_needed("libssl.3.dylib", "darwin")
    assert is_needed("libcryptopp.dylib", "darwin")
    assert not is_needed("PySide6/Qt/plugins/imageformats/libqjpeg.so", "linux")
    assert not is_needed("PySide6/Qt/translations/qtbase_de.qm", "linux")


def test_debian_payload_includes_launcher_icon_and_notices(tmp_path):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    from package_posix import stage_debian
    payload = tmp_path / "payload"
    payload.mkdir()
    (payload / "ps4-unfself-ui").write_bytes(b"synthetic executable")
    (payload / "LICENSE").write_text("license fixture")
    stage = tmp_path / "debian"
    stage_debian(payload, stage)
    assert (stage / "opt/ps4-unfself-ui/ps4-unfself-ui").read_bytes() == b"synthetic executable"
    assert (stage / "opt/ps4-unfself-ui/LICENSE").read_text() == "license fixture"
    assert "Architecture: amd64" in (stage / "DEBIAN/control").read_text()
    assert "Exec=/opt/ps4-unfself-ui/ps4-unfself-ui %F" in (stage / "usr/share/applications/ps4-unfself-ui.desktop").read_text()
    assert (stage / "usr/share/icons/hicolor/256x256/apps/ps4-unfself-ui.png").is_file()
    assert (stage / "usr/share/doc/ps4-unfself-ui/copyright").is_file()


@pytest.mark.parametrize("owned_path", ["original", "resolved", "unknown"])
def test_linux_runtime_license_lookup_resolves_library_symlinks(monkeypatch, owned_path):
    from scripts.collect_linux_licenses import find_library_package

    library = Path("/lib/x86_64-linux-gnu/libX11-xcb.so.1")
    resolved = Path("/usr/lib/x86_64-linux-gnu/libX11-xcb.so.1.0.0")
    owner_path = {"original": str(library), "resolved": str(resolved), "unknown": None}[owned_path]
    monkeypatch.setattr(Path, "resolve", lambda self: resolved)

    def query(command, **kwargs):
        assert command[:2] == ["dpkg-query", "-S"]
        found = command[2] == owner_path
        return SimpleNamespace(returncode=0 if found else 1,
                               stdout=f"libx11-xcb1:amd64: {owner_path}\n" if found else "")

    monkeypatch.setattr(subprocess, "run", query)
    if owned_path == "unknown":
        with pytest.raises(RuntimeError, match="No installed package owns"):
            find_library_package(library)
    else:
        assert find_library_package(library) == "libx11-xcb1:amd64"


@pytest.mark.parametrize("owner_listed", [True, False])
def test_linux_runtime_license_lookup_skips_diversions(monkeypatch, owner_listed):
    from scripts.collect_linux_licenses import find_library_package

    library = Path("/lib/x86_64-linux-gnu/libreadline.so.8")
    resolved = Path("/usr/lib/x86_64-linux-gnu/libreadline.so.8.2")
    monkeypatch.setattr(Path, "resolve", lambda self: resolved)
    diversion = (f"diversion by libreadline8t64 from: {library}\n"
                 f"diversion by libreadline8t64 to: {library}.usr-is-merged\n")

    def query(command, **kwargs):
        if command[2] == str(resolved):
            return SimpleNamespace(returncode=0, stdout=f"libreadline8t64:amd64: {resolved}\n")
        return SimpleNamespace(returncode=0,
                               stdout=diversion + (f"libreadline8t64:amd64: {library}\n" if owner_listed else ""))

    monkeypatch.setattr(subprocess, "run", query)
    assert find_library_package(library) == "libreadline8t64:amd64"


@pytest.mark.parametrize("platform, asked", [("darwin", [Qt.ColorScheme.Dark]), ("linux", [])])
def test_only_macos_is_asked_for_a_dark_title_bar(monkeypatch, platform, asked):
    requests = []
    application = SimpleNamespace(styleHints=lambda: SimpleNamespace(setColorScheme=requests.append),
                                  platformName=lambda: "offscreen")
    monkeypatch.setattr(native_theme, "sys", SimpleNamespace(platform=platform))
    monkeypatch.setattr(native_theme, "QApplication", SimpleNamespace(instance=lambda: application))
    native_theme.install_native_theme()
    assert requests == asked


def test_source_archive_holds_exactly_the_tracked_files():
    from scripts.package_release import ROOT, source_files

    if not (ROOT / ".git").exists() or not shutil.which("git"):
        pytest.skip("Needs a Git checkout.")
    tracked = subprocess.run(["git", "ls-files", "-z"], cwd=ROOT, capture_output=True, check=True).stdout.decode()
    assert {path.relative_to(ROOT).as_posix() for path in source_files()} == set(tracked.split("\0")) - {""}


@pytest.mark.parametrize("failures", [0, 2, 3])
def test_hdiutil_is_repeated_while_the_runner_is_busy(monkeypatch, failures):
    from scripts.package_release import hdiutil

    calls = []

    def run(command):
        calls.append(command)
        return subprocess.CompletedProcess(command, int(len(calls) <= failures))

    monkeypatch.setattr(subprocess, "run", run)
    monkeypatch.setattr("scripts.package_release.time.sleep", lambda seconds: None)
    if failures == 3:
        with pytest.raises(subprocess.CalledProcessError):
            hdiutil("attach", "app.dmg")
    else:
        hdiutil("attach", "app.dmg")
    assert calls == [["hdiutil", "attach", "app.dmg"]] * min(failures + 1, 3)
