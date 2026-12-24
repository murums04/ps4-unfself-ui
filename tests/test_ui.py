import os
import time
from pathlib import Path

import pytest
from PySide6.QtCore import Qt, QMimeData, QPoint, QPointF, QSettings, QUrl
from PySide6.QtGui import QColor, QDesktopServices, QDragEnterEvent, QDropEvent, QKeySequence, QShortcut
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication

from tests.fixtures import write_fixture
from unfself_ui.window import MainWindow


@pytest.fixture(scope="session")
def application():
    return QApplication.instance() or QApplication([])


@pytest.fixture(autouse=True)
def private_settings(tmp_path, monkeypatch):
    # The window would otherwise use the settings of whoever runs the tests.
    monkeypatch.setattr("unfself_ui.window.user_settings",
                        lambda: QSettings(str(tmp_path / "settings.ini"), QSettings.Format.IniFormat))


@pytest.fixture
def window(application):
    view = MainWindow()
    view.show()
    application.processEvents()
    yield view
    if view.worker and view.worker.isRunning():
        view.worker.cancel()
        view.worker.wait(5000)
    view.close()
    application.processEvents()


def activate(application, window):
    window.show()
    window.activateWindow()
    application.processEvents()
    if not window.isActiveWindow():
        window.close()
        pytest.skip("This session does not give windows the keyboard focus")


def wait_for(application, condition, timeout=10):
    deadline = time.monotonic() + timeout
    while not condition() and time.monotonic() < deadline:
        application.processEvents()
        QTest.qWait(10)
    assert condition(), "The Qt workflow did not finish within the test deadline"


def test_file_queue_deduplicates_and_can_remove(window, tmp_path):
    source, _ = write_fixture(tmp_path)
    window.add_files([source, source, tmp_path])
    assert window.table.rowCount() == 1
    assert window.convert_button.isEnabled()
    window.table.selectRow(0)
    QTest.mouseClick(window.remove_button, Qt.MouseButton.LeftButton)
    assert window.table.rowCount() == 0
    assert not window.convert_button.isEnabled()


def test_real_mixed_batch_completes_without_blocking_ui(window, application, tmp_path):
    source, expected = write_fixture(tmp_path)
    bad = tmp_path / "invalid.bin"
    bad.write_bytes(b"not a valid file")
    window.add_files([source, bad])
    window.output_edit.setText(str(tmp_path))
    QTest.mouseClick(window.convert_button, Qt.MouseButton.LeftButton)
    assert not window.add_button.isEnabled()
    assert not window.output_edit.isEnabled()
    wait_for(application, lambda: window.worker is None)
    assert (tmp_path / "sample.elf").read_bytes() == expected
    assert window.table.item(0, 1).text() == "Converted"
    assert window.table.item(1, 1).text() == "Failed"
    assert "1 converted" in window.status_label.text()
    assert window.add_button.isEnabled()
    assert "invalid.bin" in window.details.toPlainText()


def test_missing_destination_disables_conversion(window, tmp_path):
    source, _ = write_fixture(tmp_path)
    window.add_files([source])
    window.output_edit.setText(str(tmp_path / "not-there"))
    assert not window.convert_button.isEnabled()
    assert window.output_hint.text() == "Folder not found."
    assert not window.output_hint.isHidden()
    (tmp_path / "not-there").mkdir()
    window.update_actions()
    assert window.convert_button.isEnabled()
    assert window.output_hint.isHidden()


def test_relative_destination_is_rejected(window, tmp_path, monkeypatch):
    source, _ = write_fixture(tmp_path)
    monkeypatch.chdir(tmp_path)
    window.add_files([source])
    window.output_edit.setText(".")
    assert not window.convert_button.isEnabled()
    assert "full folder path" in window.output_hint.text()


def test_adding_files_converts_only_new_ones(window, application, tmp_path):
    source, expected = write_fixture(tmp_path)
    output = tmp_path / "output"
    output.mkdir()
    window.add_files([source])
    window.output_edit.setText(str(output))
    window.start_conversion()
    wait_for(application, lambda: window.worker is None)
    added = tmp_path / "added.self"
    added.write_bytes(source.read_bytes())
    window.add_files([added])
    window.start_conversion()
    wait_for(application, lambda: window.worker is None)
    assert sorted(path.name for path in output.iterdir()) == ["added.elf", "sample.elf"]
    assert window.table.item(0, 1).text() == "Converted"
    assert window.status_label.text() == "1 converted"
    assert window.convert_button.text() == "Convert again"


def test_dropped_folder_adds_matching_files(window, tmp_path):
    source, _ = write_fixture(tmp_path)
    (tmp_path / "notes.txt").write_text("skip")
    (tmp_path / "sample.elf").write_bytes(b"earlier output")
    window.add_files([tmp_path])
    assert window.sources == [source.resolve()]
    empty = tmp_path / "empty"
    empty.mkdir()
    window.add_files([empty])
    assert window.status_label.text() == "1 skipped"


def test_new_output_folder_converts_whole_queue(window, application, tmp_path):
    source, _ = write_fixture(tmp_path)
    first, second = tmp_path / "first", tmp_path / "second"
    first.mkdir()
    second.mkdir()
    window.add_files([source])
    window.output_edit.setText(str(first))
    window.start_conversion()
    wait_for(application, lambda: window.worker is None)
    window.output_edit.setText(str(second))
    assert window.convert_button.text() == "Convert to ELF"
    window.start_conversion()
    wait_for(application, lambda: window.worker is None)
    assert [path.name for path in second.iterdir()] == ["sample.elf"]


def test_delete_keys_remove_selected_rows(window, tmp_path):
    # Headless X servers may not give the table keyboard focus, so trigger the shortcuts directly.
    removing = (QKeySequence(Qt.Key.Key_Backspace), QKeySequence(QKeySequence.StandardKey.Delete))
    shortcuts = [shortcut for shortcut in window.table.findChildren(QShortcut) if shortcut.key() in removing]
    assert len(shortcuts) == 2
    for shortcut in shortcuts:
        source, _ = write_fixture(tmp_path)
        window.add_files([source])
        window.table.selectRow(0)
        shortcut.activated.emit()
        assert window.table.rowCount() == 0


@pytest.mark.parametrize("output_name", ["output", pytest.param("output ", marks=pytest.mark.skipif(
    os.name == "nt", reason="Windows trims trailing spaces in directory names"))])
def test_home_output_path_converts_and_opens_the_same_folder(
        window, application, tmp_path, monkeypatch, output_name):
    source, expected = write_fixture(tmp_path)
    destination = tmp_path / output_name
    destination.mkdir()
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("USERPROFILE", str(tmp_path))
    opened = []
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda url: opened.append(url.toLocalFile()) or True)
    window.add_files([source])
    window.output_edit.setText(f"~/{output_name}")
    assert window.convert_button.isEnabled()
    window.start_conversion()
    wait_for(application, lambda: window.worker is None)
    assert (destination / "sample.elf").read_bytes() == expected
    window.open_output()
    assert [Path(path) for path in opened] == [destination.resolve()]


def test_unknown_home_disables_conversion(window, tmp_path):
    source, _ = write_fixture(tmp_path)
    window.add_files([source])
    window.output_edit.setText("~missing-test-user/output")
    assert not window.convert_button.isEnabled()
    assert not window.open_button.isEnabled()


@pytest.mark.skipif(os.name == "nt", reason="Windows disallows angle brackets in filenames")
def test_file_name_with_markup_is_shown_as_written(window, tmp_path):
    source, _ = write_fixture(tmp_path)
    source = source.rename(tmp_path / "<b>sample.self")
    window.add_files([source])
    window.file_started(0)
    window.file_finished(0, "Failed", "example failure")
    assert window.table.item(0, 0).text() == source.name
    assert f"Failed: {source.name}" in window.details.toPlainText()


@pytest.mark.parametrize("change", ["add", "remove", "clear"])
def test_changing_completed_queue_resets_batch_summary(window, application, tmp_path, change):
    source, _ = write_fixture(tmp_path)
    window.add_files([source])
    window.start_conversion()
    wait_for(application, lambda: window.worker is None)
    assert window.results == {0: "Converted"}
    assert window.progress.value() == 100
    if change == "add":
        added = tmp_path / "another.self"
        added.write_bytes(source.read_bytes())
        window.add_files([added])
    elif change == "remove":
        window.table.selectRow(0)
        window.remove_selected()
    else:
        window.clear_files()
    assert not window.results
    assert window.progress.value() == 0
    assert window.convert_button.text() == ("Convert remaining" if change == "add" else "Convert to ELF")
    assert window.status_label.text() == ""


def test_cancelling_a_queue_settles_every_row(window, application, tmp_path):
    source, _ = write_fixture(tmp_path, payloads=(b"x" * (16 * 1024 * 1024),))
    paths = []
    for index in range(10):
        path = tmp_path / f"copy-{index}.self"
        path.write_bytes(source.read_bytes())
        paths.append(path)
    window.add_files(paths)
    window.output_edit.setText(str(tmp_path))
    QTest.mouseClick(window.convert_button, Qt.MouseButton.LeftButton)
    QTest.mouseClick(window.cancel_button, Qt.MouseButton.LeftButton)
    wait_for(application, lambda: window.worker is None)
    states = [window.table.item(row, 1).text() for row in range(10)]
    assert "Cancelled" in states
    assert set(states) <= {"Converted", "Cancelled"}
    assert not list(tmp_path.glob(".unfself-*"))
    assert window.convert_button.isEnabled()


def test_closing_during_conversion_waits_for_worker(window, application, tmp_path):
    source, _ = write_fixture(tmp_path, payloads=(b"x" * (16 * 1024 * 1024),))
    window.add_files([source])
    window.output_edit.setText(str(tmp_path))
    QTest.mouseClick(window.convert_button, Qt.MouseButton.LeftButton)
    window.close()
    wait_for(application, lambda: window.worker is None and not window.isVisible())
    assert not list(tmp_path.glob(".unfself-*"))


def test_minimum_size_keeps_main_actions_visible(window, application):
    window.resize(window.minimumSize())
    application.processEvents()
    for widget in (window.convert_button, window.add_button, window.output_edit, window.table):
        assert widget.isVisible()
        assert window.rect().contains(widget.mapTo(window, widget.rect().bottomRight()))
    assert window.table.height() >= 90


def test_native_drop_event_adds_a_local_file(window, application, tmp_path):
    source, _ = write_fixture(tmp_path)
    data = QMimeData()
    data.setUrls([QUrl.fromLocalFile(str(source))])
    enter = QDragEnterEvent(QPoint(25, 25), Qt.DropAction.CopyAction, data,
                            Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    application.sendEvent(window.table.viewport(), enter)
    assert enter.isAccepted()
    drop = QDropEvent(QPointF(25, 25), Qt.DropAction.CopyAction, data,
                      Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    application.sendEvent(window.table.viewport(), drop)
    assert window.table.rowCount() == 1
    assert window.sources == [source.resolve()]


def test_keyboard_can_start_conversion(window, application, tmp_path):
    source, expected = write_fixture(tmp_path)
    window.add_files([source])
    window.convert_button.setFocus()
    QTest.keyClick(window.convert_button, Qt.Key.Key_Space)
    wait_for(application, lambda: window.worker is None)
    assert (tmp_path / "sample.elf").read_bytes() == expected


def test_about_links_open_their_pages_only_on_click(application, monkeypatch):
    from unfself_ui.about import AboutDialog
    opened = []
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda url: opened.append(url.toString()) or True)
    dialog = AboutDialog()
    dialog.show()
    application.processEvents()
    assert opened == []
    for button in (dialog.upstream_link, dialog.license_link, dialog.source_link, dialog.kofi_link):
        assert not button.autoDefault()
        assert button.accessibleName() and button.toolTip() and "https" not in button.toolTip()
        QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    dialog.close()
    repository = "https://github.com/murums04/ps4-unfself-ui"
    assert opened == ["https://github.com/SocraticBliss/ps4_unfself", f"{repository}/blob/main/THIRD_PARTY_NOTICES.md",
                      repository, "https://ko-fi.com/murums"]


def test_update_notice_opens_download_and_release_links(window, application, monkeypatch):
    from unfself_ui.about import AboutDialog
    from unfself_ui.updates import parse_release
    from tests.test_updates import release_data

    opened = []
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda url: opened.append(url.toString()) or True)
    release = parse_release(release_data(), "0.1.0", "win32", "AMD64")
    window.update_checker.release = release
    window.update_checker.set_status("available", "Version 0.2.0 is available.")
    assert window.update_notice.isVisible()
    dialog = AboutDialog(window.update_checker, window)
    dialog.show()
    application.processEvents()
    assert dialog.download_button.isVisible() and dialog.release_button.isVisible()
    for button in (dialog.download_button, dialog.release_button):
        assert dialog.rect().contains(button.mapTo(dialog, button.rect().bottomRight()))
        QTest.mouseClick(button, Qt.MouseButton.LeftButton)
    assert opened == [release.download_url, release.release_url]
    dialog.close()


def test_about_opens_with_close_as_the_default_button(application):
    from unfself_ui.about import AboutDialog
    from unfself_ui.updates import UpdateChecker

    updates = UpdateChecker()
    checks = []
    updates.check = lambda: checks.append(True)
    dialog = AboutDialog(updates)
    dialog.show()
    application.processEvents()
    assert dialog.focusWidget().text() == "Close"
    QTest.keyClick(dialog, Qt.Key.Key_Return)
    assert not dialog.isVisible() and checks == []


def test_about_closes_on_return_from_a_link(application):
    from unfself_ui.about import AboutDialog
    from unfself_ui.updates import UpdateChecker

    updates = UpdateChecker()
    checks = []
    updates.check = lambda: checks.append(True)
    dialog = AboutDialog(updates)
    activate(application, dialog)
    dialog.upstream_link.setFocus(Qt.FocusReason.TabFocusReason)
    QTest.keyClick(dialog.upstream_link, Qt.Key.Key_Return)
    assert not dialog.isVisible() and checks == []


def test_about_keeps_the_height_its_text_needs(application):
    from unfself_ui.about import AboutDialog

    dialog = AboutDialog()
    dialog.show()
    application.processEvents()
    needed = dialog.layout().totalHeightForWidth(dialog.width())
    dialog.resize(dialog.width(), needed - 40)
    application.processEvents()
    assert dialog.height() == needed
    dialog.close()


def test_about_reports_browser_failure(application, monkeypatch):
    from unfself_ui.about import AboutDialog

    monkeypatch.setattr(QDesktopServices, "openUrl", lambda url: False)
    dialog = AboutDialog()
    dialog.show()
    application.processEvents()
    height = dialog.height()
    QTest.mouseClick(dialog.source_link, Qt.MouseButton.LeftButton)
    assert "Could not open your browser" in dialog.update_status.text()
    application.processEvents()
    assert dialog.height() > height
    assert dialog.height() >= dialog.layout().totalHeightForWidth(dialog.width())
    QTest.mouseClick(dialog.kofi_link, Qt.MouseButton.LeftButton)
    assert "https://ko-fi.com/murums" in dialog.update_status.text()
    dialog.close()


def test_unsupported_file_is_marked_when_added(window, tmp_path):
    source, _ = write_fixture(tmp_path)
    plain = tmp_path / "plain.bin"
    plain.write_bytes(bytes(64))
    window.add_files([source, plain])
    assert [window.table.item(row, 1).text() for row in range(2)] == ["Ready", "Unsupported"]
    role = Qt.ItemDataRole.UserRole
    assert [window.table.item(row, 1).data(role) for row in range(2)] == [
        "", "Not a PS4 SELF. Choose a fake-signed file."]
    assert window.table.item(1, 1).toolTip() == "Not a PS4 SELF. Choose a fake-signed file."
    assert window.convert_button.isEnabled()


def test_failure_opens_details_with_readable_height(window, application, tmp_path):
    plain = tmp_path / "plain.bin"
    plain.write_bytes(bytes(64))
    window.add_files([plain])
    window.start_conversion()
    wait_for(application, lambda: window.worker is None)
    application.processEvents()
    assert window.details.isVisible()
    assert window.details_button.text() == "Hide details"
    assert window.table.height() > window.details.height() >= window.table.height() // 2


def test_cancelled_batch_leaves_no_partial_progress(window, application, tmp_path, monkeypatch):
    from unfself_ui import jobs
    from unfself_ui.converter import ConversionCancelled

    def stalled_conversion(source, output_dir, cancel, progress):
        progress(1, 2)
        while not cancel():
            time.sleep(0.01)
        raise ConversionCancelled()

    monkeypatch.setattr(jobs, "convert_file", stalled_conversion)
    source, _ = write_fixture(tmp_path)
    window.add_files([source])
    window.start_conversion()
    wait_for(application, lambda: window.progress.value() == 50)
    window.cancel_conversion()
    wait_for(application, lambda: window.worker is None)
    assert window.results == {0: "Cancelled"}
    assert window.progress.value() == 0


def test_disabled_quiet_button_is_dimmed(window, application, tmp_path):
    assert not window.clear_button.isEnabled()
    disabled = window.clear_button.grab().toImage()
    source, _ = write_fixture(tmp_path)
    window.add_files([source])
    application.processEvents()
    assert window.clear_button.isEnabled()
    assert window.clear_button.grab().toImage() != disabled


def test_empty_queue_shows_drop_hint(window, application, tmp_path):
    def middle_colors():
        image = window.table.viewport().grab().toImage()
        middle = image.height() // 2
        return {image.pixel(x, y) for x in range(image.width()) for y in range(middle - 30, middle + 30)}

    assert len(middle_colors()) > 1
    source, _ = write_fixture(tmp_path)
    window.add_files([source])
    application.processEvents()
    assert len(middle_colors()) == 1


def test_default_size_fits_small_screens():
    from PySide6.QtCore import QRect

    from unfself_ui.window import fitted_size

    assert fitted_size(1020, 780, QRect(0, 0, 1920, 1032)) == (1020, 780)
    assert fitted_size(1020, 780, QRect(0, 0, 1280, 672)) == (1020, 612)


def test_window_can_shrink_to_full_hd_at_150_percent(window):
    assert window.minimumWidth() == 860
    assert window.minimumHeight() <= 612


def test_file_dropped_on_output_field_joins_the_queue(window, application, tmp_path):
    source, _ = write_fixture(tmp_path)
    data = QMimeData()
    data.setUrls([QUrl.fromLocalFile(str(source))])
    window.output_edit.setText(str(tmp_path))
    enter = QDragEnterEvent(QPoint(25, 10), Qt.DropAction.CopyAction, data,
                            Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    application.sendEvent(window.output_edit, enter)
    assert enter.isAccepted()
    assert window.table.property("dragging") is True
    drop = QDropEvent(QPointF(25, 10), Qt.DropAction.CopyAction, data,
                      Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    application.sendEvent(window.output_edit, drop)
    assert window.sources == [source.resolve()]
    assert window.output_edit.text() == str(tmp_path)
    assert window.table.property("dragging") is False


def test_drag_leaving_the_window_removes_the_highlight(window, application, tmp_path):
    from PySide6.QtGui import QDragLeaveEvent

    source, _ = write_fixture(tmp_path)
    data = QMimeData()
    data.setUrls([QUrl.fromLocalFile(str(source))])
    enter = QDragEnterEvent(QPoint(25, 25), Qt.DropAction.CopyAction, data,
                            Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    application.sendEvent(window.table.viewport(), enter)
    assert enter.isAccepted()
    assert window.table.property("dragging") is True
    application.sendEvent(window.table.viewport(), QDragLeaveEvent())
    assert window.table.property("dragging") is False
    assert window.table.rowCount() == 0


@pytest.mark.parametrize("name", ["convert_button", "details_button"])
def test_pressed_button_gives_visible_feedback(window, application, name):
    button = getattr(window, name)
    button.setEnabled(True)
    released = button.grab().toImage()
    button.setDown(True)
    application.processEvents()
    assert button.grab().toImage() != released


def test_status_carries_a_colored_dot(window, application, tmp_path):
    source, _ = write_fixture(tmp_path)
    window.add_files([source])
    application.processEvents()
    cell = window.table.visualItemRect(window.table.item(0, 1))
    image = window.table.viewport().grab().toImage()
    assert image.pixel(cell.left() + 20, cell.center().y()) != image.pixel(cell.right() - 4, cell.center().y())
    assert window.table.item(0, 1).text() == "Ready"


def test_empty_queue_shows_no_column_titles(window, tmp_path):
    assert window.table.horizontalHeader().isHidden()
    source, _ = write_fixture(tmp_path)
    window.add_files([source])
    assert not window.table.horizontalHeader().isHidden()
    window.clear_files()
    assert window.table.horizontalHeader().isHidden()


def test_click_on_empty_queue_opens_the_file_dialog(window, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QFileDialog

    source, _ = write_fixture(tmp_path)
    asked = []
    monkeypatch.setattr(QFileDialog, "getOpenFileNames",
                        lambda *args: (asked.append(args[1]) or [str(source)], ""))
    QTest.mouseClick(window.table.viewport(), Qt.MouseButton.LeftButton)
    assert asked == ["Add fake-signed PS4 files"]
    assert window.sources == [source.resolve()]
    QTest.mouseClick(window.table.viewport(), Qt.MouseButton.LeftButton)
    assert len(asked) == 1


def test_equally_named_files_show_their_folders(window, application, tmp_path):
    folders = [tmp_path / "CUSA00001", tmp_path / "CUSA00002"]
    for folder in folders:
        folder.mkdir()
    first, second = (write_fixture(folder, "eboot.bin")[0] for folder in folders)
    window.add_files([first, second])
    application.processEvents()
    role = Qt.ItemDataRole.UserRole
    assert [window.table.item(row, 0).text() for row in range(2)] == ["eboot.bin", "eboot.bin"]
    assert [window.table.item(row, 0).data(role) for row in range(2)] == [
        str(first.resolve().parent), str(second.resolve().parent)]
    with_folder = window.table.viewport().grab().toImage()
    window.table.item(0, 0).setData(role, "")
    application.processEvents()
    assert window.table.viewport().grab().toImage() != with_folder


def test_focus_ring_follows_the_keyboard_only(window, application):
    activate(application, window)
    window.add_button.setFocus(Qt.FocusReason.MouseFocusReason)
    application.processEvents()
    clicked = window.add_button.grab().toImage()
    assert not window.add_button.property("keyboardFocus")
    window.browse_button.setFocus(Qt.FocusReason.MouseFocusReason)
    QTest.keyClick(window.browse_button, Qt.Key.Key_Shift)
    window.add_button.setFocus(Qt.FocusReason.TabFocusReason)
    application.processEvents()
    assert window.add_button.property("keyboardFocus") is True
    assert window.add_button.grab().toImage() != clicked
    window.browse_button.setFocus(Qt.FocusReason.TabFocusReason)
    application.processEvents()
    assert window.add_button.property("keyboardFocus") is False
    assert window.add_button.grab().toImage() == clicked


def test_keyboard_focus_shows_on_the_filled_convert_button(window, application, tmp_path):
    activate(application, window)
    source, _ = write_fixture(tmp_path)
    window.add_files([source])
    application.processEvents()
    plain = window.convert_button.grab().toImage()
    QTest.keyClick(window, Qt.Key.Key_Shift)
    window.convert_button.setFocus(Qt.FocusReason.TabFocusReason)
    application.processEvents()
    focused = window.convert_button.grab().toImage()
    assert focused.size() == plain.size()
    assert focused.pixel(focused.width() // 2, 1) != plain.pixel(plain.width() // 2, 1)


def test_unusable_output_folder_is_marked_as_a_warning(window, tmp_path):
    source, _ = write_fixture(tmp_path)
    window.add_files([source])
    assert window.output_hint.isHidden()
    window.output_edit.setText("output")
    assert window.output_edit.property("warning") is True
    assert not window.output_hint.isHidden()
    window.output_edit.setText(str(tmp_path / "missing"))
    assert window.output_edit.property("warning") is True
    window.output_edit.setText(str(tmp_path))
    assert window.output_edit.property("warning") is False
    assert window.output_hint.isHidden()
    window.output_edit.setText("")
    assert window.output_hint.isHidden()


def test_result_stands_below_the_status(window, application, tmp_path):
    source, _ = write_fixture(tmp_path)
    window.add_files([source])
    window.start_conversion()
    wait_for(application, lambda: window.worker is None)
    item = window.table.item(0, 1)
    assert item.text() == "Converted"
    assert item.data(Qt.ItemDataRole.UserRole) == "sample.elf"
    with_result = window.table.viewport().grab().toImage()
    item.setData(Qt.ItemDataRole.UserRole, "")
    application.processEvents()
    assert window.table.viewport().grab().toImage() != with_result


def test_running_file_shows_its_progress(window, tmp_path):
    source, _ = write_fixture(tmp_path)
    window.add_files([source])
    window.file_started(0)
    window.update_progress(0, 43)
    assert window.table.item(0, 1).text() == "Converting"
    assert window.table.item(0, 1).data(Qt.ItemDataRole.UserRole) == "43%"
    assert window.status_label.text() == "Converting 1 of 1"


def test_pointer_marks_the_whole_row(window, application, tmp_path):
    source, _ = write_fixture(tmp_path)
    window.add_files([source])
    application.processEvents()
    plain = window.table.viewport().grab().toImage()
    window.table.entered.emit(window.table.model().index(0, 1))
    application.processEvents()
    hovered = window.table.viewport().grab().toImage()
    assert hovered.pixel(4, 4) != plain.pixel(4, 4)
    window.table.viewportEntered.emit()
    application.processEvents()
    assert window.table.viewport().grab().toImage() == plain


def test_selected_row_carries_an_accent_bar(window, application, tmp_path):
    source, _ = write_fixture(tmp_path)
    window.add_files([source])
    window.table.selectRow(0)
    application.processEvents()
    cell = window.table.visualItemRect(window.table.item(0, 0))
    image = window.table.viewport().grab().toImage()
    assert image.pixelColor(cell.left() + 3, cell.center().y()) == QColor("#57ddc5")


def test_details_button_waits_for_details(window):
    assert not window.details_button.isEnabled()
    window.details.appendPlainText("Converted: sample.self")
    assert window.details_button.isEnabled()
    window.clear_files()
    assert not window.details_button.isEnabled()


def test_list_frame_follows_its_content(window, tmp_path):
    assert window.table.frameWidth() == 0
    source, _ = write_fixture(tmp_path)
    window.add_files([source])
    assert window.table.frameWidth() == 2
    window.clear_files()
    assert window.table.frameWidth() == 0


def test_scroll_bar_sits_on_the_list_surface(window, application, tmp_path):
    window.add_files([write_fixture(tmp_path, f"sample-{number}.self")[0] for number in range(12)])
    window.resize(window.minimumSize())
    application.processEvents()
    assert window.table.verticalScrollBar().isVisible()
    image = window.table.grab().toImage()
    assert image.pixelColor(image.width() - 4, image.height() // 2) == QColor("#111a27")


def test_output_folder_set_by_hand_is_remembered(application, tmp_path, monkeypatch):
    from PySide6.QtWidgets import QFileDialog

    typed, chosen = tmp_path / "typed", tmp_path / "chosen"
    typed.mkdir()
    chosen.mkdir()
    first = MainWindow()
    first.show()
    QTest.keyClicks(first.output_edit, str(typed))
    first.close()
    second = MainWindow()
    assert second.output_edit.text() == str(typed)
    monkeypatch.setattr(QFileDialog, "getExistingDirectory", lambda *args: str(chosen))
    second.choose_output()
    second.close()
    third = MainWindow()
    assert third.output_edit.text() == str(chosen)
    third.close()
    chosen.rmdir()
    fourth = MainWindow()
    assert fourth.output_edit.text() == ""
    fourth.close()


def test_suggested_output_folder_is_not_remembered(window, tmp_path):
    source, _ = write_fixture(tmp_path)
    window.add_files([source])
    assert window.output_edit.text() == str(tmp_path)
    later = MainWindow()
    assert later.output_edit.text() == ""
    later.close()


def test_uninstaller_removes_the_saved_settings():
    from unfself_ui.window import SETTINGS

    script = (Path(__file__).parents[1] / "packaging" / "installer.iss").read_text(encoding="utf-8")
    assert f'Subkey: "Software\\{SETTINGS[0]}\\{SETTINGS[1]}"; Flags: dontcreatekey uninsdeletekey\n' in script


def test_open_shortcut_asks_for_files(window, monkeypatch):
    from PySide6.QtWidgets import QFileDialog

    asked = []
    monkeypatch.setattr(QFileDialog, "getOpenFileNames", lambda *args: (asked.append(args[1]) or [], ""))
    shortcut = next(shortcut for shortcut in window.findChildren(QShortcut)
                    if shortcut.key() == QKeySequence(QKeySequence.StandardKey.Open))
    assert window.add_button.toolTip() == shortcut.key().toString(QKeySequence.SequenceFormat.NativeText)
    assert window.remove_button.toolTip() == QKeySequence(QKeySequence.StandardKey.Delete).toString(
        QKeySequence.SequenceFormat.NativeText)
    shortcut.activated.emit()
    assert asked == ["Add fake-signed PS4 files"]
    window.worker = object()
    shortcut.activated.emit()
    assert len(asked) == 1
    window.worker = None


def test_double_click_and_return_open_the_output_folder(window, application, tmp_path, monkeypatch):
    opened = []
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda url: opened.append(url.toLocalFile()) or True)
    source, _ = write_fixture(tmp_path)
    output = tmp_path / "output"
    output.mkdir()
    window.add_files([source])
    window.output_edit.setText(str(output))
    window.table.itemDoubleClicked.emit(window.table.item(0, 0))
    assert opened == []
    window.start_conversion()
    wait_for(application, lambda: window.worker is None)
    window.table.itemDoubleClicked.emit(window.table.item(0, 0))
    window.table.setCurrentCell(0, 0)
    for shortcut in window.table.findChildren(QShortcut):
        if shortcut.key() in (QKeySequence(Qt.Key.Key_Return), QKeySequence(Qt.Key.Key_Enter)):
            shortcut.activated.emit()
    assert [Path(path) for path in opened] == [output] * 3


def test_missing_result_folder_is_reported_and_not_opened(window, application, tmp_path, monkeypatch):
    opened = []
    monkeypatch.setattr(QDesktopServices, "openUrl", lambda url: opened.append(url.toLocalFile()) or True)
    source, _ = write_fixture(tmp_path)
    output = tmp_path / "output"
    output.mkdir()
    window.add_files([source])
    window.output_edit.setText(str(output))
    window.start_conversion()
    wait_for(application, lambda: window.worker is None)
    output.rename(tmp_path / "moved")
    output.write_text("not a folder")
    window.open_result(0)
    assert opened == [] and window.status_label.text() == "Could not open the folder."


@pytest.mark.skipif(os.name == "nt", reason="Windows disallows angle brackets in filenames")
def test_tooltip_shows_markup_in_a_name_as_text(window, tmp_path):
    from PySide6.QtGui import QTextDocument

    source, _ = write_fixture(tmp_path, "<b>bold & more.self")
    window.add_files([source])
    shown = QTextDocument()
    shown.setHtml(window.table.item(0, 0).toolTip())
    assert shown.toPlainText() == str(source)


def test_main_button_keeps_its_label_while_converting(window, application, tmp_path):
    first, _ = write_fixture(tmp_path, "first.self")
    second, _ = write_fixture(tmp_path, "second.self")
    window.add_files([first, second])
    window.start_conversion()
    window.completed.add(first)
    window.update_actions()
    assert window.convert_button.text() == "Convert to ELF"
    wait_for(application, lambda: window.worker is None)
    assert window.convert_button.text() == "Convert again"


def test_focus_leaves_and_returns_without_a_ring_after_a_mouse_start(window, application, tmp_path):
    activate(application, window)
    source, _ = write_fixture(tmp_path)
    window.add_files([source])
    application.processEvents()
    QTest.mouseClick(window.convert_button, Qt.MouseButton.LeftButton)
    parked = application.focusWidget()
    assert parked is not window.convert_button
    assert not parked.property("keyboardFocus")
    wait_for(application, lambda: window.worker is None)
    assert window.convert_button.hasFocus()
    assert not window.convert_button.property("keyboardFocus")


def test_focus_returns_with_a_ring_after_a_keyboard_start(window, application, tmp_path):
    activate(application, window)
    source, _ = write_fixture(tmp_path)
    window.add_files([source])
    window.convert_button.setFocus(Qt.FocusReason.MouseFocusReason)
    application.processEvents()
    QTest.keyClick(window.convert_button, Qt.Key.Key_Space)
    wait_for(application, lambda: window.worker is None)
    assert window.convert_button.hasFocus()
    assert window.convert_button.property("keyboardFocus") is True
