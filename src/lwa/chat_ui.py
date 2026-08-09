"""A small written-chat window backed by the configured LWA assistant."""

import threading

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QComboBox, QDialog, QFileDialog, QHBoxLayout, QLabel, QLineEdit,
    QListWidget, QPlainTextEdit, QPushButton, QVBoxLayout,
)

import api
import assistant
import chat_attachments as attachments
from i18n import t
from branding import BrandHeader

CHAT_REASONING_LEVELS = [
    ("Model's own default", ""), ("Off", "none"), ("Minimal", "minimal"),
    ("Low", "low"), ("Medium", "medium"), ("High", "high"),
    ("Very high", "xhigh"), ("Maximum", "max"),
]


class ChatWindow(QDialog):
    """Keep a local (or otherwise configured) assistant chat in one window."""

    _answered = pyqtSignal(object, str, str)  # prompt, answer, warning
    _failed = pyqtSignal(str)
    _stage = pyqtSignal(str)

    def __init__(self, conf, parent=None):
        super().__init__(parent)
        self.conf = conf
        self._busy = False
        self._thread = None
        self._attachments = []
        self._pending_prompt = ""
        self.setWindowTitle(t("LWA Chat"))
        self.resize(760, 520)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose, False)
        self.brand_header = BrandHeader(self)

        self.transcript = QPlainTextEdit(self)
        self.transcript.setReadOnly(True)
        self.transcript.setPlaceholderText(t("Your conversation will appear here."))

        self.status = QLabel(t("Ready."), self)
        self.status.setWordWrap(True)
        self.thinking = QComboBox(self)
        for label, value in CHAT_REASONING_LEVELS:
            self.thinking.addItem(t(label), value)
        self.thinking.blockSignals(True)
        self.thinking.setCurrentIndex(
            max(0, self.thinking.findData(self.conf["assistant_reasoning"] or ""))
        )
        self.thinking.blockSignals(False)
        self.thinking.currentIndexChanged.connect(self._thinking_changed)

        self.input = QLineEdit(self)
        self.input.setPlaceholderText(t("Write a message…"))
        self.input.returnPressed.connect(self.send)
        self.attach_button = QPushButton("+", self)
        self.attach_button.setObjectName("chat-attach")
        self.attach_button.setAccessibleName(t("Attach audio or image"))
        self.attach_button.setToolTip(t(
            "Attach an audio or image file for this Chat."
        ))
        self.attach_button.clicked.connect(self.choose_attachments)
        self.send_button = QPushButton(t("Send"), self)
        self.send_button.clicked.connect(self.send)
        self.new_button = QPushButton(t("New conversation"), self)
        self.new_button.clicked.connect(self.new_conversation)

        self.attachment_list = QListWidget(self)
        self.attachment_list.setObjectName("chat-attachments")
        self.attachment_list.setSelectionMode(
            QListWidget.SelectionMode.NoSelection
        )
        self.attachment_list.setMaximumHeight(72)
        self.attachment_list.setVisible(False)
        self.attachment_status = QLabel("", self)
        self.attachment_status.setWordWrap(True)

        row = QHBoxLayout()
        row.addWidget(self.attach_button)
        row.addWidget(self.input, 1)
        row.addWidget(self.send_button)
        actions = QHBoxLayout()
        actions.addWidget(self.new_button)
        actions.addStretch(1)

        thinking_row = QHBoxLayout()
        thinking_row.addWidget(QLabel(t("Thinking"), self))
        thinking_row.addWidget(self.thinking)
        thinking_row.addStretch(1)

        layout = QVBoxLayout(self)
        layout.addWidget(self.brand_header)
        layout.addWidget(self.transcript, 1)
        layout.addWidget(self.attachment_list)
        layout.addWidget(self.attachment_status)
        layout.addWidget(self.status)
        layout.addLayout(thinking_row)
        layout.addLayout(row)
        layout.addLayout(actions)

        self._answered.connect(self._show_answer)
        self._failed.connect(self._show_error)
        self._stage.connect(self.status.setText)
        self._load_history()

    def _load_history(self):
        """Show the local conversation already saved by voice or CLI chat."""
        self.transcript.clear()
        try:
            age = int(self.conf["assistant_session_minutes"]) * 60
            messages = assistant.read_messages(assistant.provider(self.conf), age)
        except (KeyError, TypeError, ValueError):
            messages = []
        for message in messages:
            role = message.get("role")
            text = str(message.get("content") or "").strip()
            if text and role in ("user", "assistant"):
                self._append(t("You") if role == "user" else t("Assistant"), text)

    def _append(self, speaker, text):
        current = self.transcript.toPlainText().strip()
        block = f"{speaker}:\n{text}"
        self.transcript.setPlainText("\n\n".join(x for x in (current, block) if x))
        bar = self.transcript.verticalScrollBar()
        bar.setValue(bar.maximum())

    def choose_attachments(self):
        """Add bounded local files to the next Chat request."""
        paths, _ = QFileDialog.getOpenFileNames(
            self,
            t("Attach to Chat"),
            self.conf["file_last_dir"] or "",
            t("Audio and image files")
            + " (*.mp3 *.wav *.m4a *.ogg *.opus *.flac *.aac *.wma "
              "*.png *.jpg *.jpeg *.webp "
              "*.bmp *.gif *.tif *.tiff);;"
            + t("All files") + " (*)",
        )
        errors = []
        known = {str(item.path) for item in self._attachments}
        for path in paths:
            try:
                item = attachments.classify(path)
            except attachments.AttachmentError as exc:
                errors.append(str(exc))
                continue
            if str(item.path) not in known:
                self._attachments.append(item)
                known.add(str(item.path))
        if paths:
            self._refresh_attachments()
        if errors:
            self.attachment_status.setText(" ".join(dict.fromkeys(errors)))

    def _refresh_attachments(self):
        self.attachment_list.clear()
        for item in self._attachments:
            self.attachment_list.addItem(f"{item.kind}: {item.label}")
        self.attachment_list.setVisible(bool(self._attachments))
        if self._attachments:
            self.attachment_status.setText(t(
                "{count} attachment(s) selected; they stay local and read-only.",
                count=len(self._attachments),
            ))
        else:
            self.attachment_status.clear()

    def _attachment_error(self):
        if not self._attachments:
            return ""
        for item in self._attachments:
            if item.kind not in (attachments.AttachmentKind.IMAGE,
                                 attachments.AttachmentKind.AUDIO):
                return t("Only image and audio files can be attached.")
        if not self.conf.local_llm_ready():
            return t("The local Chat model is not ready.")
        ready = getattr(self.conf, "local_llm_multimodal_ready", None)
        if callable(ready) and not ready():
            return t("The local multimodal model is not ready.")
        return ""

    def _start_attached_request(self):
        self._thread = threading.Thread(
            target=self._request_attached, daemon=True
        )
        self._thread.start()

    def _request_attached(self):
        try:
            parts = [{"type": "text", "text": self._pending_prompt}]
            parts.extend(attachments.media_part(item)
                         for item in self._attachments)
        except attachments.AttachmentError as exc:
            self._failed.emit(str(exc))
            return
        self._request(parts, True)

    def send(self):
        prompt = self.input.text().strip()
        if self._busy or (not prompt and not self._attachments):
            return
        if self._attachments:
            error = self._attachment_error()
            if error:
                self.status.setText(error)
                return
        prompt = prompt or t(
            "Analyze the attached media and answer my question."
        )
        labels = ", ".join(item.label for item in self._attachments)
        visible = prompt if not labels else f"{prompt}\n[{labels}]"
        self.input.clear()
        self._append(t("You"), visible)
        self._busy = True
        self.input.setEnabled(False)
        self.attach_button.setEnabled(False)
        self.send_button.setEnabled(False)
        self.status.setText(t("Thinking…"))
        self._pending_prompt = prompt
        if self._attachments:
            self._start_attached_request()
            return
        self._thread = threading.Thread(
            target=self._request, args=(prompt, False), daemon=True
        )
        self._thread.start()

    def _ask_once(self, prompt, ephemeral=False):
        """One synchronous request, kept small so it is directly testable."""
        if ephemeral:
            return assistant.ask_ephemeral(
                prompt, self.conf, on_stage=self._stage.emit
            )
        return assistant.ask(prompt, self.conf, on_stage=self._stage.emit)

    def _request(self, prompt, ephemeral=False):
        try:
            answer, warning = self._ask_once(prompt, ephemeral=ephemeral)
            self._answered.emit(prompt, answer, warning)
        except (assistant.AssistantError, api.ApiError) as exc:
            self._failed.emit(str(exc))
        except Exception as exc:  # keep a worker failure visible in the window
            self._failed.emit(t("Unexpected error: {error}", error=exc))

    def _finish(self):
        self._busy = False
        self.input.setEnabled(True)
        self.attach_button.setEnabled(True)
        self.send_button.setEnabled(True)
        self._pending_prompt = ""
        self._attachments = []
        self._refresh_attachments()
        self.input.setFocus()

    def _thinking_changed(self):
        self.conf["assistant_reasoning"] = self.thinking.currentData() or ""
        try:
            self.conf.save()
        except OSError:
            pass

    def _show_answer(self, _prompt, answer, warning):
        self._append(t("Assistant"), answer)
        self.status.setText(warning or t("Ready."))
        self._finish()

    def _show_error(self, error):
        self.status.setText(t("Failed: {error}", error=error))
        self._finish()

    def new_conversation(self):
        self._attachments = []
        self._refresh_attachments()
        assistant.clear_session()
        self.transcript.clear()
        self.status.setText(t("New conversation started."))
        self.input.setFocus()

    def refresh(self):
        """Refresh saved turns when the window is opened from the shortcut."""
        if not self._busy:
            self._load_history()
        self.show()
        self.raise_()
        self.activateWindow()
        self.input.setFocus()

    def closeEvent(self, event):
        # Keep the window object alive so the global shortcut reopens the same
        # conversation instead of creating a new hidden worker every time.
        self.hide()
        event.ignore()
