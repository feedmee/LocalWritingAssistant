"""Small reusable LWA identity widgets for the Qt surfaces."""

from PyQt6.QtCore import Qt
from PyQt6.QtGui import QIcon
from PyQt6.QtWidgets import QHBoxLayout, QLabel, QVBoxLayout, QWidget

from app_identity import IDENTITY, UPSTREAM_NAME, UPSTREAM_URL, logo_path


def dikte_attribution_label(parent=None):
    """Create the Dikte legal attribution for the Dikte Settings tab only."""
    label = QLabel(
        f'{UPSTREAM_NAME} \u00f6zelli\u011fi <a href="{UPSTREAM_URL}">Dikte</a> '
        "projesinden uyarlanm\u0131\u015ft\u0131r (GPL-3.0).",
        parent,
    )
    label.setObjectName("dikte-attribution")
    label.setTextFormat(Qt.TextFormat.RichText)
    label.setOpenExternalLinks(True)
    label.setStyleSheet("color: #68708a; font-size: 11px;")
    return label


class BrandHeader(QWidget):
    """A compact product header shared by Settings and Chat."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setObjectName("lwa-brand-header")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(4, 4, 4, 10)
        self.logo = QLabel(self)
        self.logo.setObjectName("lwa-logo")
        icon = QIcon(str(logo_path()))
        if not icon.isNull():
            self.logo.setPixmap(icon.pixmap(48, 48))
        self.logo.setFixedSize(52, 52)
        layout.addWidget(self.logo)

        text = QVBoxLayout()
        text.setSpacing(1)
        self.brand_title = QLabel(IDENTITY.product_name, self)
        self.brand_title.setObjectName("brand-title")
        self.brand_title.setStyleSheet("font-size: 21px; font-weight: 700;")
        text.addWidget(self.brand_title)
        # Compatibility attribute retained for callers. The common header
        # intentionally contains no Dikte or Local Writing Assistant subtitle.
        # Attribution is rendered only in Settings' Dikte tab.
        self.brand_subtitle = QLabel("", self)
        self.brand_subtitle.setObjectName("brand-subtitle")
        self.brand_subtitle.setVisible(False)
        layout.addLayout(text, 1)
