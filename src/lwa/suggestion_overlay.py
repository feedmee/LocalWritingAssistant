"""Non-modal preview for an in-memory Typing Assistant suggestion."""

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QCursor
from PyQt6.QtWidgets import (
    QApplication, QDialogButtonBox, QLabel, QPlainTextEdit, QVBoxLayout, QWidget,
)

from i18n import t


class SuggestionOverlay(QWidget):
    """A small right-side preview that never activates or owns the text field."""

    apply_requested = pyqtSignal()
    dismiss_requested = pyqtSignal()

    def __init__(self, corner="bottom-right", parent=None):
        super().__init__(parent)
        self.corner = corner
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
            | Qt.WindowType.WindowDoesNotAcceptFocus
        )
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.setMinimumWidth(360)
        self.setMaximumWidth(560)
        self.setWindowTitle(t("Typing Assistant"))

        layout = QVBoxLayout(self)
        self.title = QLabel(t("Typing Assistant"))
        self.title.setStyleSheet("font-weight: 600;")
        layout.addWidget(self.title)
        self.issues = QLabel("")
        self.issues.setWordWrap(True)
        layout.addWidget(self.issues)
        layout.addWidget(QLabel(t("Suggested text")))
        self.replacement = QPlainTextEdit()
        self.replacement.setReadOnly(True)
        self.replacement.setMinimumHeight(72)
        self.replacement.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        layout.addWidget(self.replacement)
        self.explanation = QLabel("")
        self.explanation.setWordWrap(True)
        layout.addWidget(self.explanation)

        self.buttons = QDialogButtonBox()
        self.apply_button = self.buttons.addButton(
            t("Apply"), QDialogButtonBox.ButtonRole.AcceptRole
        )
        self.dismiss_button = self.buttons.addButton(
            t("Dismiss"), QDialogButtonBox.ButtonRole.RejectRole
        )
        self.apply_button.clicked.connect(self.apply_requested)
        self.dismiss_button.clicked.connect(self.dismiss_requested)
        layout.addWidget(self.buttons)
        self.hide()

    def show_suggestion(self, suggestion):
        """Render only the proposed text and short metadata, never source logs."""
        issues = ", ".join(suggestion.issues) if suggestion.issues else t("Review")
        confidence = f"{round(float(suggestion.confidence) * 100)}%"
        self.issues.setText(t("Issues: {issues} · confidence {confidence}",
                              issues=issues, confidence=confidence))
        self.replacement.setPlainText(suggestion.replacement)
        self.explanation.setText(suggestion.explanation)
        self.apply_button.setEnabled(True)
        self.dismiss_button.setEnabled(True)
        self._reposition()
        self.show()
        self.raise_()

    def show_status(self, message):
        self.title.setText(t("Typing Assistant"))
        self.issues.setText(message)
        self.replacement.clear()
        self.explanation.clear()
        self.apply_button.setEnabled(False)
        self.dismiss_button.setEnabled(True)
        self._reposition()
        self.show()
        self.raise_()

    def dismiss(self):
        self.hide()

    def _reposition(self):
        screen = QApplication.screenAt(QCursor.pos()) or QApplication.primaryScreen()
        if screen is None:
            return
        area = screen.availableGeometry()
        margin = 28
        x = area.right() - self.sizeHint().width() - margin
        y = area.bottom() - self.sizeHint().height() - margin
        if "left" in self.corner:
            x = area.left() + margin
        if "top" in self.corner:
            y = area.top() + margin
        self.move(max(area.left(), int(x)), max(area.top(), int(y)))
