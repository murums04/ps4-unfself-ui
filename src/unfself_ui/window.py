from html import escape
from pathlib import Path

from PySide6.QtCore import QEvent, QRectF, QSettings, Qt, QUrl, Signal
from PySide6.QtGui import (
    QColor, QDesktopServices, QFont, QFontMetricsF, QIcon, QKeySequence,
    QPainter, QPainterPath, QPen, QShortcut,
)
from PySide6.QtWidgets import (
    QAbstractItemView, QApplication, QFileDialog, QFrame, QHBoxLayout, QHeaderView,
    QLineEdit, QMainWindow, QPlainTextEdit, QProgressBar,
    QPushButton, QSplitter, QStyle, QStyledItemDelegate, QStyleOptionViewItem,
    QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from . import __version__
from .about import AboutDialog, text_label
from .assets import asset_path
from .converter import input_problem
from .jobs import ConversionWorker
from .native_theme import install_native_theme
from .theme import ACCENT, ACCENT_TINT, MUTED, TEXT, WARNING, apply_theme, set_flag
from .updates import UpdateChecker

# Without .elf, so a folder drop does not queue earlier outputs.
FOLDER_SUFFIXES = {".self", ".bin", ".sprx"}


def expand_folders(paths, suffixes):
    for path in map(Path, paths):
        try:
            if path.is_dir():
                matches = sorted(child for child in path.iterdir()
                                 if child.suffix.lower() in suffixes and child.is_file())
                if matches:
                    yield from matches
                    continue
        except OSError:
            pass
        yield path


def fitted_size(width, height, available):
    return min(width, available.width() - 40), min(height, available.height() - 60)


SETTINGS = ("murums", "PS4 Unfself UI")


def user_settings():
    return QSettings(*SETTINGS)


def plain_tip(text):
    # Qt formats a tooltip that looks like HTML, and file names may hold such text.
    return f'<p style="white-space: pre">{escape(text)}</p>' if "<" in text or "&" in text else text


OUTPUT_ROLE = Qt.ItemDataRole.UserRole + 1


class QueueTable(QTableWidget):
    browse_requested = Signal()

    def __init__(self, labels, invitation):
        super().__init__(0, len(labels))
        self.invitation = invitation
        self.hovered = -1
        self.setHorizontalHeaderLabels(labels)
        self.setMouseTracking(True)
        self.entered.connect(lambda index: self.hover(index.row()))
        self.viewportEntered.connect(lambda: self.hover(-1))
        self.model().rowsInserted.connect(self.refresh_empty_state)
        self.model().rowsRemoved.connect(self.refresh_empty_state)
        self.refresh_empty_state()

    def refresh_empty_state(self):
        empty = self.rowCount() == 0
        self.horizontalHeader().setVisible(not empty)
        set_flag(self, "empty", empty)
        # A frame measures its border again only on a style change.
        QApplication.sendEvent(self, QEvent(QEvent.Type.StyleChange))
        if empty:
            self.viewport().setCursor(Qt.CursorShape.PointingHandCursor)
        else:
            self.viewport().unsetCursor()

    def hover(self, row):
        # Qt marks only the cell under the pointer.
        if row != self.hovered:
            self.hovered = row
            self.viewport().update()

    def leaveEvent(self, event):
        super().leaveEvent(event)
        self.hover(-1)

    def highlight(self, active):
        set_flag(self, "dragging", active)
        self.viewport().update()

    def resizeEvent(self, event):
        super().resizeEvent(event)
        last = self.columnCount() - 1
        fixed = sum(self.columnWidth(column) for column in range(1, last))
        self.setColumnWidth(last, max(220, (self.viewport().width() - fixed) * 2 // 5))

    def mouseReleaseEvent(self, event):
        super().mouseReleaseEvent(event)
        if self.rowCount() == 0 and event.button() == Qt.MouseButton.LeftButton:
            self.browse_requested.emit()

    def paintEvent(self, event):
        super().paintEvent(event)
        if self.rowCount():
            return
        dragging = bool(self.property("dragging"))
        painter = QPainter(self.viewport())
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        zone = QRectF(self.viewport().rect()).adjusted(0.5, 0.5, -0.5, -0.5)
        painter.setPen(QPen(QColor(ACCENT if dragging else "#4a6078"), 1, Qt.PenStyle.DashLine))
        painter.setBrush(QColor(ACCENT_TINT if dragging else "#0e1622"))
        painter.drawRoundedRect(zone, 8, 8)
        roomy = zone.height() >= 150
        top = zone.center().y() - (38 if roomy else 12)
        if roomy:
            middle = zone.center().x()
            arrow = QPainterPath()
            arrow.moveTo(middle, top)
            arrow.lineTo(middle, top + 18)
            arrow.moveTo(middle - 7, top + 11)
            arrow.lineTo(middle, top + 18)
            arrow.lineTo(middle + 7, top + 11)
            arrow.moveTo(middle - 12, top + 18)
            arrow.lineTo(middle - 12, top + 26)
            arrow.lineTo(middle + 12, top + 26)
            arrow.lineTo(middle + 12, top + 18)
            painter.setPen(QPen(QColor(ACCENT if dragging else MUTED), 1.75, Qt.PenStyle.SolidLine,
                                Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawPath(arrow)
            top += 42
        title = QFont(self.font())
        title.setWeight(QFont.Weight.DemiBold)
        painter.setFont(title)
        painter.setPen(QColor(TEXT))
        painter.drawText(QRectF(zone.left(), top, zone.width(), 24), Qt.AlignmentFlag.AlignCenter, self.invitation)


class RowDelegate(QStyledItemDelegate):
    detail_elide = Qt.TextElideMode.ElideRight

    def paint(self, painter, option, index):
        cell = QStyleOptionViewItem(option)
        self.initStyleOption(cell, index)
        text, cell.text = cell.text, ""
        if index.row() == cell.widget.hovered:
            cell.state |= QStyle.StateFlag.State_MouseOver
        else:
            cell.state &= ~QStyle.StateFlag.State_MouseOver
        cell.widget.style().drawControl(QStyle.ControlElement.CE_ItemViewItem, cell, painter, cell.widget)
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.draw(painter, cell, index, text, index.data(Qt.ItemDataRole.UserRole))
        painter.restore()

    def draw(self, painter, cell, index, text, detail):
        self.write(painter, cell, QRectF(cell.rect).adjusted(16, 0, -8, 0), text, "", TEXT,
                   Qt.TextElideMode.ElideRight)

    def write(self, painter, cell, area, text, detail, color, elide):
        middle = area.center().y()
        painter.setFont(cell.font)
        painter.setPen(QColor(color))
        text = QFontMetricsF(cell.font).elidedText(text, elide, area.width())
        line = QRectF(area.left(), middle - 20, area.width(), 20) if detail else area
        painter.drawText(line, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, text)
        if detail:
            small = QFont(cell.font)
            small.setPixelSize(12)
            painter.setFont(small)
            painter.setPen(QColor(MUTED))
            detail = QFontMetricsF(small).elidedText(detail, self.detail_elide, area.width())
            painter.drawText(QRectF(area.left(), middle, area.width(), 18),
                             Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, detail)
        return line


class NameDelegate(RowDelegate):
    # The nearest folders tell equally named files apart.
    detail_elide = Qt.TextElideMode.ElideLeft

    def draw(self, painter, cell, index, name, detail):
        area = QRectF(cell.rect).adjusted(14, 0, -8, 0)
        if cell.state & QStyle.StateFlag.State_Selected:
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(ACCENT))
            painter.drawRoundedRect(QRectF(cell.rect.left() + 2, area.center().y() - 9, 3, 18), 1.5, 1.5)
        self.write(painter, cell, area, name, detail, TEXT, Qt.TextElideMode.ElideMiddle)


class StatusDelegate(RowDelegate):
    def draw(self, painter, cell, index, state, detail):
        color = index.data(Qt.ItemDataRole.ForegroundRole).color()
        area = QRectF(cell.rect).adjusted(32, 0, -12, 0)
        line = self.write(painter, cell, area, state, detail, color, Qt.TextElideMode.ElideRight)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(color)
        painter.drawEllipse(QRectF(cell.rect.left() + 16, line.center().y() - 3.5, 8, 8))


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        install_native_theme()
        self.update_checker = UpdateChecker(self)
        self.settings = user_settings()
        self.sources: list[Path] = []
        self.worker = None
        self.parked_focus = None
        self.close_after_cancel = False
        self.results = {}
        self.completed: set[Path] = set()
        self.batch_rows: list[int] = []
        self.setAcceptDrops(True)
        self.setWindowTitle(f"murums PS4 Unfself UI {__version__}")
        self.setWindowIcon(QIcon(str(asset_path("icon.svg"))))
        self.resize(*fitted_size(1020, 780, self.screen().availableGeometry()))
        self.setMinimumWidth(860)
        apply_theme(self)
        self.build_interface()
        self.restore_output()
        self.update_checker.changed.connect(self.refresh_update_notice)
        self.update_actions()

    def build_interface(self):
        central = QWidget()
        self.setCentralWidget(central)
        page = QVBoxLayout(central)
        page.setContentsMargins(0, 0, 0, 0)
        page.setSpacing(0)
        body = QVBoxLayout()
        body.setContentsMargins(24, 16, 24, 20)
        body.setSpacing(20)
        page.addLayout(body, 1)

        toolbar = QHBoxLayout()
        toolbar.setSpacing(8)
        self.add_button = QPushButton("Add files…")
        self.add_button.setAccessibleName("Add input files")
        self.add_button.clicked.connect(self.choose_files)
        add_shortcut = QShortcut(QKeySequence(QKeySequence.StandardKey.Open), self)
        add_shortcut.activated.connect(self.choose_files)
        self.add_button.setToolTip(add_shortcut.key().toString(QKeySequence.SequenceFormat.NativeText))
        self.remove_button = QPushButton("Remove selected")
        self.remove_button.setObjectName("Quiet")
        self.remove_button.clicked.connect(self.remove_selected)
        remove_key = QKeySequence(QKeySequence.StandardKey.Delete)
        self.remove_button.setToolTip(remove_key.toString(QKeySequence.SequenceFormat.NativeText))
        self.clear_button = QPushButton("Clear")
        self.clear_button.setObjectName("Quiet")
        self.clear_button.clicked.connect(self.clear_files)
        self.update_notice = QPushButton("Update available")
        self.update_notice.setObjectName("Notice")
        self.update_notice.clicked.connect(self.show_about)
        self.update_notice.hide()
        about = QPushButton("About")
        about.setObjectName("Quiet")
        about.clicked.connect(self.show_about)
        toolbar.addWidget(self.add_button)
        toolbar.addWidget(self.remove_button)
        toolbar.addWidget(self.clear_button)
        toolbar.addStretch(1)
        toolbar.addWidget(self.update_notice)
        toolbar.addWidget(about)

        queue = QVBoxLayout()
        queue.setSpacing(12)
        queue.addLayout(toolbar)
        self.table = QueueTable(["File", "Status"], "Drop SELF files or folders here")
        self.table.setAccessibleName("Files to convert")
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.setShowGrid(False)
        self.table.setWordWrap(False)
        self.table.setItemDelegate(RowDelegate(self.table))
        self.table.setItemDelegateForColumn(0, NameDelegate(self.table))
        self.table.setItemDelegateForColumn(1, StatusDelegate(self.table))
        self.table.browse_requested.connect(self.choose_files)
        self.table.verticalHeader().hide()
        self.table.verticalHeader().setDefaultSectionSize(48)
        self.table.horizontalHeader().setHighlightSections(False)
        self.table.horizontalHeader().setDefaultAlignment(
            Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.Stretch)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.Fixed)
        self.table.setColumnWidth(1, 220)
        self.table.setMinimumHeight(132)
        self.table.itemSelectionChanged.connect(self.update_actions)
        self.table.itemDoubleClicked.connect(lambda item: self.open_result(item.row()))
        # The delete key of a Mac is Backspace.
        keys = [(QKeySequence.StandardKey.Delete, self.remove_selected), (Qt.Key.Key_Backspace, self.remove_selected),
                (Qt.Key.Key_Return, self.open_current_result), (Qt.Key.Key_Enter, self.open_current_result)]
        for key, action in keys:
            shortcut = QShortcut(QKeySequence(key), self.table)
            shortcut.setContext(Qt.ShortcutContext.WidgetShortcut)
            shortcut.activated.connect(action)
        self.details = QPlainTextEdit()
        self.details.setReadOnly(True)
        self.details.setAccessibleName("Conversion details")
        self.details.setMaximumBlockCount(3000)
        self.details.setMinimumHeight(72)
        self.details.hide()
        self.splitter = QSplitter(Qt.Orientation.Vertical)
        self.splitter.addWidget(self.table)
        self.splitter.addWidget(self.details)
        self.splitter.setChildrenCollapsible(False)
        self.splitter.setStretchFactor(0, 3)
        self.splitter.setStretchFactor(1, 2)
        self.details_sized = False
        queue.addWidget(self.splitter, 1)
        body.addLayout(queue, 1)

        output = QVBoxLayout()
        output.setSpacing(8)
        output_label = text_label("Output folder", "Heading")
        output.addWidget(output_label)
        output_row = QHBoxLayout()
        output_row.setSpacing(8)
        self.output_edit = QLineEdit()
        self.output_edit.setAccessibleName("Output folder")
        # The field would otherwise take a dropped file as file:// text.
        self.output_edit.setAcceptDrops(False)
        output_label.setBuddy(self.output_edit)
        self.output_edit.textChanged.connect(self.output_changed)
        self.output_edit.textEdited.connect(lambda text: self.settings.setValue("output", text))
        output_row.addWidget(self.output_edit, 1)
        self.browse_button = QPushButton("Browse…")
        self.browse_button.clicked.connect(self.choose_output)
        output_row.addWidget(self.browse_button)
        self.open_button = QPushButton("Open folder")
        self.open_button.setAccessibleName("Open output folder")
        self.open_button.clicked.connect(self.open_output)
        output_row.addWidget(self.open_button)
        output.addLayout(output_row)
        self.output_hint = text_label("Enter a full folder path.", "Warning")
        output.addWidget(self.output_hint)
        body.addLayout(output)

        self.progress = QProgressBar()
        self.progress.setRange(0, 100)
        self.progress.setValue(0)
        self.progress.setTextVisible(False)
        self.progress.setAccessibleName("Overall conversion progress")
        page.addWidget(self.progress)
        footer = QFrame()
        footer.setObjectName("Footer")
        actions = QHBoxLayout(footer)
        actions.setContentsMargins(24, 12, 24, 12)
        actions.setSpacing(8)
        self.status_label = text_label("")
        self.details_button = QPushButton("Show details")
        self.details_button.setObjectName("Quiet")
        self.details_button.clicked.connect(self.toggle_details)
        self.details.textChanged.connect(self.refresh_details_button)
        self.refresh_details_button()
        self.cancel_button = QPushButton("Cancel")
        self.cancel_button.clicked.connect(self.cancel_conversion)
        self.cancel_button.hide()
        self.convert_button = QPushButton("Convert to ELF")
        self.convert_button.setObjectName("Primary")
        self.convert_button.clicked.connect(self.start_conversion)
        actions.addWidget(self.status_label, 1)
        actions.addWidget(self.details_button)
        actions.addWidget(self.cancel_button)
        actions.addWidget(self.convert_button)
        page.addWidget(footer)
        order = [self.add_button, self.remove_button, self.clear_button, self.update_notice, about,
                 self.table, self.output_edit, self.browse_button, self.open_button,
                 self.details_button, self.cancel_button, self.convert_button]
        for before, after in zip(order, order[1:]):
            QWidget.setTabOrder(before, after)

    def restore_output(self):
        # Only a folder the user chose is remembered.
        remembered = str(self.settings.value("output", ""))
        try:
            if remembered and Path(remembered).expanduser().is_dir():
                self.output_edit.setText(remembered)
        except (OSError, ValueError, RuntimeError):
            pass

    def choose_files(self):
        if self.worker is not None:
            return
        paths, _ = QFileDialog.getOpenFileNames(self, "Add fake-signed PS4 files", "",
            "PS4 executables (*.self *.bin *.sprx *.elf);;All files (*)")
        self.add_files([Path(path) for path in paths])

    def add_files(self, paths):
        if self.worker is not None:
            return
        previous_count = len(self.sources)
        skipped = 0
        for path in expand_folders(paths, FOLDER_SUFFIXES):
            try:
                path = Path(path).resolve(strict=True)
                if not path.is_file() or path in self.sources:
                    skipped += 1
                    continue
            except (OSError, ValueError):
                skipped += 1
                continue
            self.sources.append(path)
            row = self.table.rowCount()
            self.table.insertRow(row)
            for column, text in enumerate((path.name, "")):
                self.table.setItem(row, column, QTableWidgetItem(text))
            self.table.item(row, 0).setToolTip(plain_tip(str(path)))
            self.table.item(row, 0).setData(Qt.ItemDataRole.UserRole, str(path.parent))
            problem = input_problem(path)
            self.set_row(row, "Unsupported" if problem else "Ready", problem)
        if self.sources and not self.output_edit.text():
            self.output_edit.setText(str(self.sources[0].parent))
        if len(self.sources) != previous_count:
            self.results.clear()
            self.progress.setValue(0)
        self.status_label.setText(f"{skipped} skipped" if skipped else "")
        self.update_actions()

    def remove_selected(self):
        if self.worker is not None:
            return
        rows = sorted({index.row() for index in self.table.selectedIndexes()}, reverse=True)
        for row in rows:
            self.sources.pop(row)
            self.table.removeRow(row)
        self.completed &= set(self.sources)
        if rows:
            self.results.clear()
            self.progress.setValue(0)
        self.status_label.clear()
        self.update_actions()

    def clear_files(self):
        if self.worker is not None:
            return
        self.sources.clear()
        self.results.clear()
        self.completed.clear()
        self.table.setRowCount(0)
        self.details.clear()
        self.progress.setValue(0)
        self.status_label.clear()
        self.update_actions()

    def choose_output(self):
        path = QFileDialog.getExistingDirectory(self, "Choose output folder", self.output_edit.text())
        if path:
            self.output_edit.setText(path)
            self.settings.setValue("output", path)

    def output_changed(self):
        # Results in another folder do not count as done for the new one.
        self.completed.clear()
        self.update_actions()

    def update_actions(self):
        busy = self.worker is not None
        text = self.output_edit.text()
        try:
            folder = Path(text).expanduser()
            absolute = folder.is_absolute()
            valid_output = bool(text) and absolute and folder.is_dir()
        except (OSError, ValueError, RuntimeError):
            absolute = valid_output = False
        self.output_hint.setText("Folder not found." if absolute else "Enter a full folder path.")
        set_flag(self.output_edit, "warning", bool(text) and not valid_output)
        self.output_hint.setVisible(bool(text) and not valid_output)
        self.add_button.setEnabled(not busy)
        self.output_edit.setEnabled(not busy)
        self.browse_button.setEnabled(not busy)
        self.remove_button.setEnabled(not busy and bool(self.table.selectedIndexes()))
        self.clear_button.setEnabled(not busy and bool(self.sources))
        self.convert_button.setEnabled(not busy and bool(self.sources) and valid_output)
        self.open_button.setEnabled(valid_output)
        self.cancel_button.setVisible(busy)
        if busy:
            return
        done = sum(path in self.completed for path in self.sources)
        if self.sources and done == len(self.sources):
            self.convert_button.setText("Convert again")
        else:
            self.convert_button.setText("Convert remaining" if done else "Convert to ELF")

    def start_conversion(self):
        if self.worker is not None or not self.convert_button.isEnabled():
            return
        self.results = {}
        self.details.clear()
        self.progress.setValue(0)
        # A fully converted queue runs again as a whole.
        self.batch_rows = [row for row, path in enumerate(self.sources) if path not in self.completed]
        if not self.batch_rows:
            self.completed.clear()
            self.batch_rows = list(range(len(self.sources)))
        for row in self.batch_rows:
            self.set_row(row, "Waiting")
        batch = [self.sources[row] for row in self.batch_rows]
        self.worker = ConversionWorker(batch, Path(self.output_edit.text()).expanduser(), self)
        self.worker.file_started.connect(self.file_started)
        self.worker.progress_changed.connect(self.update_progress)
        self.worker.file_finished.connect(self.file_finished)
        self.worker.finished.connect(self.batch_finished)
        self.cancel_button.setEnabled(True)
        self.status_label.setText("Converting…")
        returning = self.convert_button.hasFocus()
        self.update_actions()
        # Qt moves the focus off the disabled button, so it is brought back after the batch.
        self.parked_focus = QApplication.focusWidget() if returning else None
        self.worker.start()

    def batch_row(self, index):
        # Worker signals count within the running batch.
        return self.batch_rows[index] if self.batch_rows else index

    def batch_size(self):
        return max(len(self.batch_rows) or len(self.sources), 1)

    def file_started(self, index):
        row = self.batch_row(index)
        self.set_row(row, "Converting")
        self.status_label.setText(f"Converting {index + 1} of {self.batch_size()}")

    def update_progress(self, index, percent):
        self.progress.setValue(int((index * 100 + percent) / self.batch_size()))
        item = self.table.item(self.batch_row(index), 1)
        if item.data(Qt.ItemDataRole.UserRole) != f"{percent}%":
            item.setData(Qt.ItemDataRole.UserRole, f"{percent}%")

    def set_row(self, row, state, result=""):
        colors = {"Converted": ACCENT, "Failed": "#ffb4b4", "Unsupported": "#ffb4b4",
                  "Cancelled": WARNING, "Converting": "#70cfee"}
        item = self.table.item(row, 1)
        item.setText(state)
        item.setForeground(QColor(colors.get(state, MUTED)))
        item.setData(Qt.ItemDataRole.UserRole, result)
        item.setData(Qt.ItemDataRole.AccessibleTextRole, f"{state}: {result}" if result else state)
        item.setData(OUTPUT_ROLE, None)
        item.setToolTip(plain_tip(result))

    def file_finished(self, index, state, detail):
        row = self.batch_row(index)
        self.results[row] = state
        if state == "Converted":
            self.completed.add(self.sources[row])
        self.set_row(row, state, Path(detail).name if state == "Converted" else detail)
        self.table.item(row, 1).setToolTip(plain_tip(detail))
        if state == "Converted":
            self.table.item(row, 1).setData(OUTPUT_ROLE, str(Path(detail).parent))
        self.details.appendPlainText(f"{state}: {self.sources[row].name}\n{detail}\n")
        if state != "Cancelled":
            self.progress.setValue(int((index + 1) * 100 / self.batch_size()))
        if state == "Failed":
            self.show_details(True)

    def batch_finished(self):
        worker = self.worker
        self.worker = None
        worker.deleteLater()
        self.batch_rows = []
        states = list(self.results.values())
        counts = [f"{states.count(state)} {state.lower()}" for state in ("Converted", "Failed", "Cancelled")
                  if states.count(state)]
        self.status_label.setText(", ".join(counts) or "Nothing converted.")
        if "Cancelled" in states:
            # A cancelled file would leave its partial progress in the bar.
            self.progress.setValue(int((len(states) - states.count("Cancelled")) * 100 / len(states)))
        self.update_actions()
        if self.parked_focus is not None and QApplication.focusWidget() is self.parked_focus:
            self.convert_button.setFocus(Qt.FocusReason.TabFocusReason)
        self.parked_focus = None
        if self.close_after_cancel:
            self.close()

    def cancel_conversion(self):
        if self.worker is not None:
            self.worker.cancel()
            self.cancel_button.setEnabled(False)
            self.status_label.setText("Cancelling…")

    def toggle_details(self):
        self.show_details(not self.details.isVisible())

    def show_details(self, visible):
        self.details.setVisible(visible)
        self.details_button.setText("Hide details" if visible else "Show details")
        self.refresh_details_button()
        if visible and not self.details_sized:
            # The splitter would give a newly shown pane only its minimum height.
            height = self.splitter.height()
            self.splitter.setSizes([height * 3 // 5, height * 2 // 5])
            self.details_sized = True

    def refresh_details_button(self):
        self.details_button.setEnabled(self.details.isVisible() or not self.details.document().isEmpty())

    def open_output(self):
        self.open_folder(str(Path(self.output_edit.text()).expanduser().resolve()))

    def open_current_result(self):
        self.open_result(self.table.currentRow())

    def open_result(self, row):
        folder = self.table.item(row, 1).data(OUTPUT_ROLE) if row >= 0 else None
        if folder:
            self.open_folder(folder)

    def open_folder(self, path):
        # The system would run a file that took the place of the folder.
        if not Path(path).is_dir() or not QDesktopServices.openUrl(QUrl.fromLocalFile(path)):
            self.status_label.setText("Could not open the folder.")

    def show_about(self):
        dialog = AboutDialog(self.update_checker, self)
        dialog.exec()
        dialog.deleteLater()

    def refresh_update_notice(self):
        self.update_notice.setVisible(self.update_checker.release is not None)

    def dragEnterEvent(self, event):
        if self.worker is None and event.mimeData().hasUrls():
            event.acceptProposedAction()
            self.table.highlight(True)

    def dragLeaveEvent(self, event):
        self.table.highlight(False)

    def dropEvent(self, event):
        self.table.highlight(False)
        if self.worker is None:
            self.add_files([Path(url.toLocalFile()) for url in event.mimeData().urls() if url.isLocalFile()])
            event.acceptProposedAction()

    def changeEvent(self, event):
        # Another app may have created or removed the output folder.
        if event.type() == QEvent.Type.ActivationChange and self.isActiveWindow():
            self.update_actions()
        super().changeEvent(event)

    def closeEvent(self, event):
        if self.worker is not None:
            self.close_after_cancel = True
            self.cancel_conversion()
            event.ignore()
        else:
            event.accept()

