import json
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest
from PySide6.QtCore import QTimer, Qt
from PySide6.QtNetwork import QNetworkRequest
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from unfself_ui import __version__
from unfself_ui.updates import REPOSITORY_URL, UpdateChecker, parse_release


def release_data(version="0.2.0", target="windows-x64", extension="zip"):
    tag = f"v{version}"
    name = f"ps4-unfself-ui-{version}-{target}-portable.{extension}"
    return {
        "tag_name": tag, "draft": False, "prerelease": False,
        "html_url": f"{REPOSITORY_URL}/releases/tag/{tag}",
        "assets": [{"name": name, "state": "uploaded",
                    "browser_download_url": f"{REPOSITORY_URL}/releases/download/{tag}/{name}"}],
    }


@pytest.mark.parametrize("system,machine,target,extension", [
    ("win32", "AMD64", "windows-x64", "zip"),
    ("darwin", "arm64", "macos-arm64", "zip"),
    ("linux", "x86_64", "linux-x64", "tar.gz"),
])
def test_new_release_selects_matching_portable_download(system, machine, target, extension):
    data = release_data(target=target, extension=extension)
    release = parse_release(data, "0.1.0", system, machine)
    assert release.version == "0.2.0"
    assert release.download_url == data["assets"][0]["browser_download_url"]


@pytest.mark.parametrize("targets", [("macos-x64",), ("macos-arm64",), ("macos-x64", "macos-arm64")])
def test_intel_mac_uses_release_page(targets):
    data = release_data()
    data["assets"] = [release_data(target=target)["assets"][0] for target in targets]
    release = parse_release(data, "0.1.0", "darwin", "x86_64")
    assert not release.download_url
    assert release.release_url == data["html_url"]


@pytest.mark.parametrize("version", ["0.1.0", "0.0.9"])
def test_current_or_older_version_has_no_update(version):
    assert parse_release(release_data(version), "0.1.0", "win32", "AMD64") is None


def test_numeric_version_comparison():
    assert parse_release(release_data("0.10.0"), "0.9.0", "win32", "AMD64")


@pytest.mark.parametrize("flag", ["draft", "prerelease"])
def test_unstable_releases_are_ignored(flag):
    data = release_data()
    data[flag] = True
    assert parse_release(data, "0.1.0", "win32", "AMD64") is None


@pytest.mark.parametrize("tag", ["v0.2.0-beta", "../../setup.exe", "<b>0.2.0</b>", None])
def test_invalid_version_is_rejected(tag):
    data = release_data()
    data["tag_name"] = tag
    with pytest.raises(ValueError):
        parse_release(data, "0.1.0", "win32", "AMD64")


@pytest.mark.parametrize("url", ["file:///C:/evil.exe", "https://github.com.evil.example/release",
                                 "https://github.com/other/repo/releases/tag/v0.2.0"])
def test_unexpected_release_links_are_rejected(url):
    data = release_data()
    data["html_url"] = url
    with pytest.raises(ValueError):
        parse_release(data, "0.1.0", "win32", "AMD64")


def test_unsafe_asset_or_unmatched_platform_uses_release_page():
    data = release_data()
    data["assets"][0]["browser_download_url"] = "https://evil.example/update.exe"
    release = parse_release(data, "0.1.0", "win32", "AMD64")
    assert not release.download_url
    assert release.release_url == data["html_url"]
    assert not parse_release(release_data(), "0.1.0", "linux", "aarch64").download_url


@pytest.fixture(scope="module")
def application():
    return QApplication.instance() or QApplication([])


@pytest.fixture
def server():
    # One major version above the app, so the served release always counts as an update.
    update = release_data(f"{int(__version__.split('.')[0]) + 1}.0.0")
    response = {"status": 200, "body": json.dumps(update).encode(), "delay": 0, "requests": 0}

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self):
            response["requests"] += 1
            time.sleep(response["delay"])
            try:
                self.send_response(response["status"])
                if "location" in response:
                    self.send_header("Location", response["location"])
                self.end_headers()
                self.wfile.write(response["body"])
            except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                pass

        def log_message(self, *args):
            pass

    http = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=http.serve_forever, daemon=True)
    thread.start()
    yield f"http://127.0.0.1:{http.server_port}/latest", response
    http.shutdown()
    http.server_close()
    thread.join(timeout=2)


def finish_check(application, checker):
    deadline = time.monotonic() + 3
    while checker.busy and time.monotonic() < deadline:
        QTest.qWait(10)
    assert not checker.busy


@pytest.mark.parametrize("status,state", [(200, "available"), (404, "unpublished"),
                                         (403, "error"), (429, "error"), (500, "error")])
def test_http_results_are_reported_without_blocking(application, server, status, state):
    endpoint, response = server
    response["status"] = status
    checker = UpdateChecker(endpoint=endpoint)
    checker.check()
    assert checker.busy
    finish_check(application, checker)
    assert checker.state == state
    checker.deleteLater()


@pytest.mark.parametrize("body", [b"not JSON", b"[]", b"{}", b"x" * (1024 * 1024 + 1)],
                         ids=["invalid-json", "array", "missing-fields", "oversized"])
def test_bad_responses_can_be_retried(application, server, body):
    endpoint, response = server
    update = response["body"]
    response["body"] = body
    checker = UpdateChecker(endpoint=endpoint)
    checker.check()
    finish_check(application, checker)
    assert checker.state == "error"
    response["body"] = update
    checker.check()
    finish_check(application, checker)
    assert checker.state == "available"
    checker.deleteLater()


def test_timeout_leaves_event_loop_responsive(application, server):
    endpoint, response = server
    response["delay"] = 0.4
    checker = UpdateChecker(endpoint=endpoint, timeout_ms=100)
    ticks = []
    timer = QTimer()
    timer.timeout.connect(lambda: ticks.append(True))
    timer.start(10)
    checker.check()
    finish_check(application, checker)
    timer.stop()
    assert ticks and checker.state == "error"
    assert "timed out" in checker.message
    checker.deleteLater()


@pytest.mark.parametrize("status", [200, 404, 500])
@pytest.mark.parametrize("activation", ["mouse", "keyboard"])
def test_about_check_keeps_focus_without_opening_links(application, server, monkeypatch, status, activation):
    from PySide6.QtGui import QDesktopServices
    from unfself_ui.about import AboutDialog

    endpoint, response = server
    response.update(status=status, delay=0.3)
    checker = UpdateChecker(endpoint=endpoint)
    opened = []
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda url: opened.append(url.toString()) or True)
    dialog = AboutDialog(checker)
    dialog.show()
    dialog.activateWindow()
    QTest.qWaitForWindowActive(dialog)
    dialog.check_button.setFocus()
    application.processEvents()
    assert dialog.focusWidget() is dialog.check_button
    try:
        if activation == "mouse":
            QTest.mouseClick(dialog.check_button, Qt.MouseButton.LeftButton)
        else:
            QTest.keyClick(dialog.check_button, Qt.Key.Key_Return)
        assert checker.busy
        focus = dialog.focusWidget()
        assert focus is dialog.check_button, f"Focus moved to {focus}"
        QTest.keyClick(focus, Qt.Key.Key_Space)
        QTest.keyClick(focus, Qt.Key.Key_Return)
        finish_check(application, checker)
        assert response["requests"] == 1
        assert dialog.isVisible() and dialog.focusWidget() is dialog.check_button
        assert not opened
    finally:
        finish_check(application, checker)
        dialog.close()
        checker.deleteLater()


def test_update_check_follows_no_redirect(application, server):
    endpoint, response = server
    response["status"] = 302
    response["location"] = endpoint + "-elsewhere"
    checker = UpdateChecker(endpoint=endpoint)
    checker.check()
    finish_check(application, checker)
    assert checker.state == "error"
    assert response["requests"] == 1
    checker.deleteLater()


def test_update_request_stays_on_http1(application, server, monkeypatch):
    endpoint, _ = server
    checker = UpdateChecker(endpoint=endpoint)
    allowed = []
    send_request = checker.manager.get

    def record(request):
        allowed.append(request.attribute(QNetworkRequest.Attribute.Http2AllowedAttribute))
        return send_request(request)

    monkeypatch.setattr(checker.manager, "get", record)
    checker.check()
    finish_check(application, checker)
    assert allowed == [False]
    checker.deleteLater()
