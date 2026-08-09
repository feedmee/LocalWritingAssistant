"""The written chat window is reachable without touching the microphone."""

import unittest
from unittest import mock

from PyQt6.QtWidgets import QApplication

import config as cfg
import chat_attachments
import lwa
from tests.support import LwaTest


_app = QApplication.instance() or QApplication([])


class WrittenChat(LwaTest):
    def setUp(self):
        super().setUp()
        self.write_config({"ui_language": "en"})

    def test_the_application_exposes_a_written_chat_window(self):
        self.assertIsNotNone(getattr(lwa, "ChatWindow", None))

    def test_chat_uses_the_lwa_product_title(self):
        window = lwa.ChatWindow(self.config(assistant_provider="local"))
        self.addCleanup(window.deleteLater)
        self.assertEqual("LWA Chat", window.windowTitle())

    def test_chat_header_does_not_show_the_dikte_attribution(self):
        window = lwa.ChatWindow(self.config(assistant_provider="local"))
        self.addCleanup(window.deleteLater)
        self.assertEqual(window.brand_header.brand_title.text(), "LWA")
        self.assertNotIn("Dikte", window.brand_header.brand_subtitle.text())

    def test_chat_window_exposes_a_plus_button_for_local_attachments(self):
        window = lwa.ChatWindow(self.config(assistant_provider="local"))
        self.addCleanup(window.deleteLater)
        self.assertEqual(window.attach_button.text(), "+")
        self.assertEqual(window.attach_button.objectName(), "chat-attach")
        self.assertEqual(window.attach_button.accessibleName(),
                         "Attach audio or image")
        self.assertTrue(window.attachment_list.isHidden())

    def test_a_chat_request_uses_the_configured_assistant(self):
        window = lwa.ChatWindow(self.config(assistant_provider="local"))
        self.addCleanup(window.deleteLater)
        with mock.patch.object(lwa.assistant, "ask",
                               return_value=("Merhaba", "")) as ask:
            answer, warning = window._ask_once("Selam")
        self.assertEqual((answer, warning), ("Merhaba", ""))
        ask.assert_called_once()
        self.assertEqual(ask.call_args.args[0], "Selam")

    def test_the_chat_window_exposes_and_persists_its_thinking_level(self):
        conf = self.config(assistant_provider="local", assistant_reasoning="none")
        window = lwa.ChatWindow(conf)
        self.addCleanup(window.deleteLater)
        self.assertEqual(window.thinking.currentData(), "none")
        window.thinking.setCurrentIndex(window.thinking.findData("high"))
        self.assertEqual(conf["assistant_reasoning"], "high")

    def test_attachment_chat_can_use_local_model_without_persisting_file_content(self):
        conf = self.config(assistant_provider="local")
        with mock.patch.object(lwa.assistant.api, "local_chat",
                               return_value="Yerel cevap"), \
             mock.patch.object(lwa.assistant, "write_session") as write:
            answer, warning = lwa.assistant.ask_ephemeral(
                "Attached source content", conf
            )

        self.assertEqual((answer, warning), ("Yerel cevap", ""))
        write.assert_not_called()

    def test_attachment_chat_refuses_a_remote_provider(self):
        conf = self.config(assistant_provider="openrouter")
        with self.assertRaises(lwa.assistant.AssistantError):
            lwa.assistant.ask_ephemeral("private source", conf)

    def test_image_attachment_is_not_blocked_by_a_user_toggle(self):
        conf = self.config(assistant_provider="local")
        conf.local_llm_ready = lambda: True
        conf.local_llm_multimodal_ready = lambda: True
        window = lwa.ChatWindow(conf)
        self.addCleanup(window.deleteLater)
        item = mock.Mock(kind=chat_attachments.AttachmentKind.IMAGE)
        window._attachments = [item]
        self.assertEqual(window._attachment_error(), "")
