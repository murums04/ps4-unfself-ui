from string import Template

from PySide6.QtCore import QEvent, QObject, Qt
from PySide6.QtWidgets import QAbstractButton, QAbstractItemView, QApplication

ACCENT = "#57ddc5"
ACCENT_TINT = "#16343a"
BORDER = "#33465c"
LINE = "#243244"
MUTED = "#98a9bd"
TEXT = "#e9eef5"
WARNING = "#e2c48d"

# Point sizes would render a quarter smaller on macOS.
STYLE = Template("""
QWidget { background: #0c121c; color: $text; font-family: 'Segoe UI', 'Helvetica Neue', 'Noto Sans', sans-serif; font-size: 14px; }
QMainWindow { background: #0c121c; }
QLabel { background: transparent; }
QLabel#Title { font-size: 20px; font-weight: 600; }
QLabel#Heading { font-weight: 600; }
QLabel#Hint { color: $muted; }
QLabel#Warning { color: $warning; font-size: 12px; }
QFrame#Footer { background: #111a27; }
QDialog > QFrame#Footer { border-top: 1px solid $line; }
QPushButton { background: #192638; border: 1px solid $border; border-radius: 6px; padding: 6px 14px; }
QPushButton:hover { background: #223349; border-color: #4a6078; }
QPushButton:pressed { background: #121d2b; }
QPushButton[keyboardFocus="true"] { border: 2px solid $accent; padding: 5px 13px; }
QPushButton:disabled { background: #131d2a; color: #5f7186; border-color: $line; }
QPushButton#Primary { background: $accent; color: #09231f; border-color: $accent; font-weight: 600; padding: 6px 22px; }
QPushButton#Primary:hover { background: #83ead8; border-color: #83ead8; }
QPushButton#Primary:pressed { background: #3fbfa9; border-color: #3fbfa9; }
QPushButton#Primary[keyboardFocus="true"] { border: 2px solid #ffffff; padding: 5px 21px; }
QPushButton#Primary:disabled { background: #1c3a3d; color: #6f918d; border-color: #1c3a3d; }
QPushButton#Quiet { background: transparent; border-color: transparent; padding: 6px 10px; }
QPushButton#Quiet:hover { background: #192638; }
QPushButton#Quiet:pressed { background: #121d2b; }
QPushButton#Quiet[keyboardFocus="true"] { border-color: $accent; padding: 5px 9px; }
QPushButton#Quiet:disabled { background: transparent; color: #5f7186; }
QPushButton#Notice { background: $accent_tint; color: $accent; border-color: #2c6a67; }
QPushButton#Notice:hover { background: #1d4549; border-color: $accent; }
QPushButton#Notice:pressed { background: #121d2b; }
QPushButton#Notice[keyboardFocus="true"] { border-color: $accent; }
QLineEdit { background: #0b131e; border: 1px solid $border; border-bottom-color: #5f7186; border-radius: 6px; padding: 6px 10px 6px 13px; selection-background-color: #237e79; }
QLineEdit:hover { border-color: #4a6078; border-bottom-color: #7088a0; }
QLineEdit:focus { border: 1px solid $border; border-bottom: 2px solid $accent; padding-bottom: 5px; }
QLineEdit[warning="true"] { border-bottom-color: $warning; }
QLineEdit:disabled { color: #77899c; border-color: $line; }
QTableWidget { background: #111a27; border: 1px solid $line; border-radius: 8px; padding: 1px; outline: 0; }
QTableWidget[keyboardFocus="true"] { border-color: $accent; }
QTableWidget[dragging="true"] { border: 2px solid $accent; padding: 0; }
QTableWidget[empty="true"] { background: transparent; border: 0; padding: 0; }
QTableWidget::item { padding: 0 8px 0 13px; border: 0; border-bottom: 1px solid #1b2737; }
QTableWidget::item:hover { background: #162130; }
QTableWidget::item:selected { background: #1b2a3c; color: $text; }
QHeaderView { background: transparent; border: 0; }
QHeaderView::section { background: transparent; color: $muted; border: 0; border-bottom: 1px solid $line; padding: 8px 8px 8px 16px; font-size: 12px; }
QHeaderView::section:first { padding-left: 14px; }
QProgressBar { background: $line; border: 0; border-radius: 0; min-height: 3px; max-height: 3px; }
QProgressBar::chunk { background: $accent; }
QPlainTextEdit { background: #0b131e; color: #adc0d4; border: 1px solid $line; border-radius: 8px; padding: 8px 10px; font-family: Consolas, Menlo, monospace; font-size: 12px; }
QToolTip { background: #1c2b3d; color: $text; border: 1px solid $border; padding: 5px 7px; }
QScrollBar:vertical { background: transparent; width: 12px; margin: 3px; }
QWidget#qt_scrollarea_vcontainer { background: transparent; }
QScrollBar::handle:vertical { background: #5f7186; min-height: 28px; border-radius: 3px; }
QScrollBar::handle:vertical:hover { background: #7088a0; }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QSplitter::handle { background: transparent; height: 8px; }
""").substitute(accent=ACCENT, accent_tint=ACCENT_TINT, border=BORDER, line=LINE, muted=MUTED, text=TEXT,
              warning=WARNING)

FOCUS_EVENTS = {QEvent.Type.FocusIn, QEvent.Type.FocusOut}
KEYBOARD_REASONS = {Qt.FocusReason.TabFocusReason, Qt.FocusReason.BacktabFocusReason,
                    Qt.FocusReason.ShortcutFocusReason}


def set_flag(widget, name, active):
    if bool(widget.property(name)) != active:
        widget.setProperty(name, active)
        widget.style().unpolish(widget)
        widget.style().polish(widget)
        widget.update()


class KeyboardFocus(QObject):
    typing = False

    def eventFilter(self, watched, event):
        kind = event.type()
        if kind in (QEvent.Type.KeyPress, QEvent.Type.MouseButtonPress):
            self.typing = kind == QEvent.Type.KeyPress
        elif kind in FOCUS_EVENTS and isinstance(watched, (QAbstractButton, QAbstractItemView)):
            # Qt also reports a tab move when a disabled button passes the focus on.
            set_flag(watched, "keyboardFocus", kind == QEvent.Type.FocusIn and self.typing
                     and event.reason() in KEYBOARD_REASONS)
        return False


def apply_theme(window):
    application = QApplication.instance()
    if application.findChild(KeyboardFocus, options=Qt.FindChildOption.FindDirectChildrenOnly) is None:
        application.installEventFilter(KeyboardFocus(application))
    window.setStyleSheet(STYLE)
