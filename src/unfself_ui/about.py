from PySide6.QtCore import QSize, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QIcon
from PySide6.QtWidgets import QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout

from . import __version__
from .assets import asset_path
from .native_theme import install_native_theme
from .theme import apply_theme
from .updates import REPOSITORY_URL, UpdateChecker


def text_label(text, name="", wrap=False):
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setObjectName(name)
    label.setWordWrap(wrap)
    return label


class AboutDialog(QDialog):
    def __init__(self, updates=None, parent=None):
        super().__init__(parent)
        install_native_theme()
        self.updates = updates if updates is not None else UpdateChecker(self)
        self.setWindowTitle("About PS4 Unfself UI")
        icon = QIcon(str(asset_path("icon.svg")))
        self.setWindowIcon(icon)
        apply_theme(self)
        self.setFixedWidth(480)
        page = QVBoxLayout(self)
        page.setContentsMargins(0, 0, 0, 0)
        page.setSpacing(0)
        body = QVBoxLayout()
        body.setContentsMargins(24, 24, 24, 24)
        body.setSpacing(24)
        page.addLayout(body)

        header = QHBoxLayout()
        header.setSpacing(16)
        logo = QLabel()
        logo.setPixmap(icon.pixmap(QSize(56, 56), self.devicePixelRatioF()))
        header.addWidget(logo)
        identity = QVBoxLayout()
        identity.setSpacing(2)
        identity.addStretch()
        identity.addWidget(text_label("murums PS4 Unfself UI", "Title"))
        identity.addWidget(text_label(f"Version {__version__}", "Hint"))
        identity.addStretch()
        header.addLayout(identity, 1)
        body.addLayout(header)

        updates_layout = QVBoxLayout()
        updates_layout.setSpacing(8)
        updates_layout.addWidget(text_label("Updates", "Heading"))
        self.update_status = text_label("", wrap=True)
        updates_layout.addWidget(self.update_status)
        actions = QHBoxLayout()
        actions.setSpacing(8)
        self.check_button = QPushButton("Check now")
        self.check_button.clicked.connect(self.updates.check)
        self.download_button = QPushButton("Download portable")
        self.download_button.setObjectName("Primary")
        self.download_button.clicked.connect(self.open_download)
        self.release_button = QPushButton("View release")
        self.release_button.clicked.connect(self.open_release)
        actions.addWidget(self.check_button)
        actions.addWidget(self.download_button)
        actions.addWidget(self.release_button)
        actions.addStretch()
        updates_layout.addLayout(actions)
        body.addLayout(updates_layout)

        credits = QVBoxLayout()
        credits.setSpacing(8)
        credits.addWidget(text_label("Credits and license", "Heading"))
        credits.addWidget(text_label("Based on ps4_unfself by SocraticBliss. Research by Znullptr, flatz and zecoxao.",
                                     wrap=True))
        credits.addWidget(text_label("License: GPL-3.0.", "Hint", True))
        links = QHBoxLayout()
        links.setSpacing(8)
        self.upstream_link = self.link_button("Original project", "https://github.com/SocraticBliss/ps4_unfself")
        self.license_link = self.link_button("Licenses", f"{REPOSITORY_URL}/blob/main/THIRD_PARTY_NOTICES.md")
        links.addWidget(self.upstream_link)
        links.addWidget(self.license_link)
        links.addStretch()
        credits.addLayout(links)
        body.addLayout(credits)

        footer = QFrame()
        footer.setObjectName("Footer")
        row = QHBoxLayout(footer)
        row.setContentsMargins(14, 12, 24, 12)
        row.setSpacing(8)
        self.source_link = self.link_button("Source code", REPOSITORY_URL, "github.svg")
        self.kofi_link = self.link_button("Ko-fi", "https://ko-fi.com/murums", "kofi.png")
        row.addWidget(self.source_link)
        row.addWidget(self.kofi_link)
        row.addStretch()
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        row.addWidget(close)
        page.addWidget(footer)
        # Only a button inside the dialog becomes its default; Enter would otherwise start an update check.
        close.setDefault(True)
        self.updates.changed.connect(self.refresh_updates)
        self.refresh_updates()

    def link_button(self, text, url, icon=""):
        button = QPushButton(text)
        if icon:
            # Qt leaves only a narrow gap between a button's icon and its label.
            button.setText(f" {text}")
            button.setIcon(QIcon(str(asset_path(icon))))
            button.setIconSize(QSize(18, 18))
            button.setObjectName("Quiet")
        button.setAutoDefault(False)
        button.setToolTip(url.removeprefix("https://"))
        button.setAccessibleName(text)
        button.clicked.connect(lambda: self.open_url(url))
        return button

    def show_status(self, text):
        self.update_status.setText(text)
        # Qt sizes a dialog once, which would cut off wrapped text.
        self.layout().activate()
        self.setFixedHeight(self.layout().totalHeightForWidth(self.width()))

    def refresh_updates(self):
        self.show_status(self.updates.message)
        # Disabling this button would move focus to the next visible link.
        self.check_button.setText("Checking…" if self.updates.busy else "Check now")
        release = self.updates.release
        self.download_button.setVisible(bool(release and release.download_url))
        self.release_button.setVisible(release is not None)

    def open_url(self, url):
        if not QDesktopServices.openUrl(QUrl(url)):
            self.show_status(f"Could not open your browser. Open {url}.")

    def open_download(self):
        if self.updates.release and self.updates.release.download_url:
            self.open_url(self.updates.release.download_url)

    def open_release(self):
        if self.updates.release:
            self.open_url(self.updates.release.release_url)
