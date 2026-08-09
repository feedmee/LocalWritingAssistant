"""Safety and contract tests for the local Grammarly-style typing flow."""

import json
import unittest
from unittest import mock

import config as cfg
from tests.support import LwaTest

import writing_assistant
import suggestion_overlay
from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import QApplication

_app = QApplication.instance() or QApplication([])


class FakeClipboard:
    def __init__(self, value=b"old clipboard"):
        self.value = value
        self.writes = []

    def read(self):
        return self.value

    def write_bytes(self, value):
        self.value = value
        self.writes.append(value)

    def clear(self):
        self.write_bytes(b"")


class FakeKeyboard:
    def __init__(self, clipboard, selected=b"Merhaba dunya", *,
                 modifiers_down=False, release_on_wait=True):
        self.clipboard = clipboard
        self.selected = selected
        self.presses = []
        self.modifiers_down = modifiers_down
        self.release_on_wait = release_on_wait
        self.wait_calls = []
        self.chat_opened = 0

    def wait_until_modifiers_released(self, timeout):
        self.wait_calls.append(timeout)
        if self.release_on_wait:
            self.modifiers_down = False
        return not self.modifiers_down

    def press(self, shortcut):
        self.presses.append(shortcut)
        if shortcut == "ctrl+c":
            if self.modifiers_down:
                self.chat_opened += 1
                return
            self.clipboard.write_bytes(self.selected)


class FakeInspector:
    def __init__(self, *states):
        self.states = list(states)
        self._last = self.states[-1]

    def inspect(self):
        if self.states:
            self._last = self.states.pop(0)
        return self._last

    @property
    def last(self):
        return self._last


class ParserTests(unittest.TestCase):
    def test_parser_accepts_only_a_bounded_structured_replacement(self):
        source = "Bu cumlede yazim hatasi var."
        response = json.dumps({
            "replacement": "Bu cümlede yazım hatası var.",
            "issues": ["spelling", "diacritics"],
            "explanation": "Yazım ve Türkçe karakterler düzeltildi.",
            "confidence": 0.98,
        })

        suggestion = writing_assistant.parse_suggestion(source, response)

        self.assertIsNotNone(suggestion)
        self.assertEqual(suggestion.replacement, "Bu cümlede yazım hatası var.")
        self.assertEqual(suggestion.issues, ("spelling", "diacritics"))

    def test_parser_drops_same_text_and_unbounded_rewrite(self):
        source = "Kısa metin."
        same = json.dumps({"replacement": source})
        broad = json.dumps({"replacement": "x" * 5000})

        self.assertIsNone(writing_assistant.parse_suggestion(source, same))
        self.assertIsNone(writing_assistant.parse_suggestion(source, broad))


class LocalModelTests(LwaTest):
    def test_correction_uses_only_the_local_llama_provider(self):
        conf = self.config(cleanup_provider="local", local_llm_model="gemma.gguf")
        response = json.dumps({
            "replacement": "Bu cümlede hata var.",
            "issues": ["spelling"],
            "explanation": "Yazım düzeltildi.",
            "confidence": 0.9,
        })
        with mock.patch.object(writing_assistant.api, "serving",
                               return_value="http://127.0.0.1:39001/v1"), \
             mock.patch.object(writing_assistant.api, "cleanup",
                               return_value=response) as cleanup:
            suggestion = writing_assistant.local_suggestion(
                "Bu cumlede hata var.", conf
            )

        self.assertEqual(suggestion.replacement, "Bu cümlede hata var.")
        self.assertEqual(cleanup.call_args.kwargs["provider"], "local-llm")
        self.assertEqual(cleanup.call_args.kwargs["base_url"], "http://127.0.0.1:39001/v1")

    def test_remote_dictation_cleanup_does_not_change_typing_to_a_remote_request(self):
        conf = self.config(cleanup_provider="openrouter", local_llm_model="gemma.gguf")
        response = json.dumps({"replacement": "Merhaba.", "confidence": 0.9})
        with mock.patch.object(writing_assistant.api, "serving",
                               return_value="http://127.0.0.1:39001/v1"), \
             mock.patch.object(writing_assistant.api, "cleanup",
                               return_value=response) as cleanup:
            writing_assistant.local_suggestion("Merhaba!", conf)
        self.assertEqual(cleanup.call_args.kwargs["provider"], "local-llm")


class SelectionTests(unittest.TestCase):
    def state(self, *, allowed=True, secure=False, fingerprint="window-1", reason=""):
        return writing_assistant.TargetState(
            allowed=allowed, secure=secure, fingerprint=fingerprint, reason=reason
        )

    def transaction(self, clipboard, keyboard, inspector):
        return writing_assistant.SelectionTransaction(
            clipboard=clipboard, keyboard=keyboard, inspector=inspector,
            wait_seconds=0.01,
        )

    def test_secure_target_is_blocked_before_clipboard_or_keyboard_access(self):
        clipboard = FakeClipboard()
        keyboard = FakeKeyboard(clipboard)
        inspector = FakeInspector(self.state(allowed=False, secure=True,
                                              reason="secure field"))

        result = self.transaction(clipboard, keyboard, inspector).capture()

        self.assertEqual(result.status, writing_assistant.CaptureStatus.BLOCKED)
        self.assertEqual(clipboard.writes, [])
        self.assertEqual(keyboard.presses, [])

    def test_capture_restores_clipboard_after_reading_selection(self):
        clipboard = FakeClipboard()
        keyboard = FakeKeyboard(clipboard, selected="Düzeltilmesi gereken".encode())
        inspector = FakeInspector(self.state())

        result = self.transaction(clipboard, keyboard, inspector).capture()

        self.assertEqual(result.status, writing_assistant.CaptureStatus.SUCCESS)
        self.assertEqual(result.snapshot.text, "Düzeltilmesi gereken")
        self.assertEqual(clipboard.value, b"old clipboard")
        self.assertEqual(keyboard.presses, ["ctrl+c"])

    def test_capture_waits_for_hotkey_modifiers_before_copying_selection(self):
        clipboard = FakeClipboard()
        keyboard = FakeKeyboard(
            clipboard, selected="Düzeltilmesi gereken".encode(),
            modifiers_down=True,
        )
        inspector = FakeInspector(self.state(), self.state())

        result = self.transaction(clipboard, keyboard, inspector).capture()

        self.assertEqual(result.status, writing_assistant.CaptureStatus.SUCCESS)
        self.assertEqual(keyboard.chat_opened, 0)
        self.assertEqual(keyboard.wait_calls, [1.5])

    def test_capture_times_out_before_clipboard_or_keyboard_access(self):
        clipboard = FakeClipboard()
        keyboard = FakeKeyboard(
            clipboard, modifiers_down=True, release_on_wait=False,
        )
        inspector = FakeInspector(self.state())

        result = self.transaction(clipboard, keyboard, inspector).capture()

        self.assertEqual(result.status, writing_assistant.CaptureStatus.UNAVAILABLE)
        self.assertEqual(clipboard.writes, [])
        self.assertEqual(keyboard.presses, [])

    def test_capture_rejects_a_target_changed_while_modifiers_were_released(self):
        clipboard = FakeClipboard()
        keyboard = FakeKeyboard(clipboard, modifiers_down=True)
        inspector = FakeInspector(
            self.state(fingerprint="window-1"),
            self.state(fingerprint="window-2"),
        )

        result = self.transaction(clipboard, keyboard, inspector).capture()

        self.assertEqual(result.status, writing_assistant.CaptureStatus.UNAVAILABLE)
        self.assertEqual(clipboard.writes, [])
        self.assertEqual(keyboard.presses, [])

    def test_apply_times_out_before_rechecking_or_replacing_selection(self):
        clipboard = FakeClipboard()
        keyboard = FakeKeyboard(
            clipboard, selected=b"first", modifiers_down=True,
            release_on_wait=False,
        )
        inspector = FakeInspector(self.state())
        transaction = self.transaction(clipboard, keyboard, inspector)
        snapshot = writing_assistant.SelectionSnapshot(
            text="first", target_fingerprint="window-1",
            source_fingerprint=writing_assistant.text_fingerprint("first"),
        )

        result = transaction.apply(snapshot, "second")

        self.assertEqual(result.status, writing_assistant.ApplyStatus.UNAVAILABLE)
        self.assertEqual(clipboard.writes, [])
        self.assertEqual(keyboard.presses, [])

    def test_apply_rejects_a_target_changed_while_modifiers_were_released(self):
        clipboard = FakeClipboard()
        keyboard = FakeKeyboard(clipboard, selected=b"first", modifiers_down=True)
        inspector = FakeInspector(
            self.state(fingerprint="window-1"),
            self.state(fingerprint="window-2"),
        )
        transaction = self.transaction(clipboard, keyboard, inspector)
        snapshot = writing_assistant.SelectionSnapshot(
            text="first", target_fingerprint="window-1",
            source_fingerprint=writing_assistant.text_fingerprint("first"),
        )

        result = transaction.apply(snapshot, "second")

        self.assertEqual(result.status, writing_assistant.ApplyStatus.STALE)
        self.assertEqual(clipboard.writes, [])
        self.assertEqual(keyboard.presses, [])

    def test_apply_rejects_stale_selection_before_paste(self):
        clipboard = FakeClipboard()
        keyboard = FakeKeyboard(clipboard, selected=b"first")
        inspector = FakeInspector(self.state())
        transaction = self.transaction(clipboard, keyboard, inspector)
        snapshot = writing_assistant.SelectionSnapshot(
            text="first", target_fingerprint="window-1",
            source_fingerprint=writing_assistant.text_fingerprint("first"),
        )
        keyboard.selected = b"changed"

        result = transaction.apply(snapshot, "second")

        self.assertEqual(result.status, writing_assistant.ApplyStatus.STALE)
        self.assertNotIn("ctrl+v", keyboard.presses)

    def test_apply_rejects_replacement_that_changes_protected_tokens(self):
        source = "Bak: https://example.com ve 12/08."
        clipboard = FakeClipboard()
        keyboard = FakeKeyboard(clipboard, selected=source.encode())
        inspector = FakeInspector(self.state())
        transaction = self.transaction(clipboard, keyboard, inspector)
        snapshot = writing_assistant.SelectionSnapshot(
            text=source,
            target_fingerprint="window-1",
            source_fingerprint=writing_assistant.text_fingerprint(source),
        )

        result = transaction.apply(
            snapshot, "Bak: https://evil.example ve 13/09."
        )

        self.assertEqual(result.status, writing_assistant.ApplyStatus.BLOCKED)
        self.assertNotIn("ctrl+v", keyboard.presses)


class TargetInspectorTests(unittest.TestCase):
    def test_modern_webview_edit_surface_is_allowed(self):
        inspector = writing_assistant.WindowsTargetInspector()

        self.assertTrue(inspector.is_safe_target(
            "msedge", "Chrome_RenderWidgetHostHWND", 0
        ))

    def test_modern_webview_password_surface_is_blocked(self):
        inspector = writing_assistant.WindowsTargetInspector()

        self.assertFalse(inspector.is_safe_target(
            "chrome", "Chrome_RenderWidgetHostHWND", inspector.ES_PASSWORD
        ))

    def test_inspector_uses_the_focused_child_edit_control(self):
        inspector = writing_assistant.WindowsTargetInspector()

        class FakeUser32:
            def __init__(self):
                self.class_handle = None

            def GetForegroundWindow(self):
                return 100

            def GetWindowThreadProcessId(self, _handle, process_id):
                process_id._obj.value = 1234
                return 77

            def GetGUIThreadInfo(self, _thread_id, info):
                info._obj.hwndFocus = 200
                info._obj.hwndActive = 200
                return 1

            def GetClassNameW(self, handle, buffer, _size):
                self.class_handle = handle
                buffer.value = "RichEditD2DPT"
                return len(buffer.value)

            def GetWindowLongPtrW(self, _handle, _index):
                return 0

        user32 = FakeUser32()
        with mock.patch.object(writing_assistant.ctypes.windll, "user32",
                               user32, create=True), \
             mock.patch.object(inspector, "_process_name",
                               return_value="notepad.exe"):
            result = inspector.inspect()

        self.assertTrue(result.allowed)
        self.assertEqual(user32.class_handle, 200)


class ControllerTests(unittest.TestCase):
    def test_run_once_returns_capture_and_model_suggestion_without_applying(self):
        clipboard = FakeClipboard()
        keyboard = FakeKeyboard(clipboard, selected=b"Bu cumle.")
        inspector = FakeInspector(
            writing_assistant.TargetState(True, False, "window-1", "")
        )
        transaction = writing_assistant.SelectionTransaction(
            clipboard=clipboard, keyboard=keyboard, inspector=inspector,
            wait_seconds=0.01,
        )
        assistant = writing_assistant.TypingAssistant(
            self._config(), transaction=transaction,
        )
        suggestion = writing_assistant.Suggestion(
            source="Bu cumle.", replacement="Bu cümle.",
            issues=("spelling",), confidence=0.9,
        )
        with mock.patch.object(writing_assistant, "local_suggestion",
                               return_value=suggestion) as request:
            capture, result = assistant.run_once()

        self.assertEqual(capture.status, writing_assistant.CaptureStatus.SUCCESS)
        self.assertIs(result, suggestion)
        request.assert_called_once()
        self.assertNotIn("ctrl+v", keyboard.presses)

    @staticmethod
    def _config():
        return cfg.Config()


class OverlayTests(unittest.TestCase):
    def test_suggestion_preview_does_not_take_focus_and_exposes_actions(self):
        widget = suggestion_overlay.SuggestionOverlay()
        self.addCleanup(widget.deleteLater)
        widget.show_suggestion(writing_assistant.Suggestion(
            source="Bu cumle.", replacement="Bu cümle.",
            issues=("spelling",), explanation="Yazım düzeltildi.", confidence=0.9,
        ))

        flags = widget.windowFlags()
        self.assertTrue(flags & Qt.WindowType.WindowDoesNotAcceptFocus)
        self.assertIn("Bu cümle.", widget.replacement.toPlainText())
        self.assertTrue(widget.apply_button.isEnabled())


if __name__ == "__main__":
    unittest.main()
