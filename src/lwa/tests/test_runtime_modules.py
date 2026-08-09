"""Runtime gates for the integrated feature switches."""

import unittest
from unittest import mock

import config as cfg
import lwa
import writing_assistant


class RuntimeModuleGates(unittest.TestCase):
    def test_chat_and_typing_start_commands_do_not_require_whisper(self):
        self.assertFalse(lwa.startup_requires_transcription("chat"))
        self.assertFalse(lwa.startup_requires_transcription("typing"))
        self.assertFalse(lwa.startup_requires_transcription("typing-apply"))
        self.assertFalse(lwa.startup_requires_transcription("typing-dismiss"))
        self.assertTrue(lwa.startup_requires_transcription("toggle"))

    @staticmethod
    def _shell(**settings):
        shell = object.__new__(lwa.LwaApplication)
        shell.conf = cfg.Config()
        shell.conf.data.update(settings)
        shell.state = lwa.IDLE
        shell.ask_state = lwa.IDLE
        shell.meeting_state = lwa.M_IDLE
        shell.overlay = mock.Mock()
        shell.ask_overlay = mock.Mock()
        shell.tray = mock.Mock()
        shell._begin_recording = mock.Mock()
        shell._set_state = mock.Mock()
        shell._set_ask_state = mock.Mock()
        shell.chat_window = None
        return shell

    def test_disabled_dictation_does_not_claim_the_microphone(self):
        shell = self._shell(dictation_enabled=False)
        self.assertFalse(shell.start())
        shell._begin_recording.assert_not_called()
        shell._set_state.assert_not_called()

    def test_disabled_chat_does_not_open_a_window_or_start_recording(self):
        shell = self._shell(chat_enabled=False)
        self.assertFalse(shell.start_ask())
        shell._begin_recording.assert_not_called()
        shell._set_ask_state.assert_not_called()
        shell.open_chat()
        self.assertIsNone(shell.chat_window)

    def test_status_exposes_current_switches_without_text_or_prompt_content(self):
        shell = self._shell()
        shell.evdev = mock.Mock(running=False)
        shell.meetings = mock.Mock(running_base="")
        shell.meeting_message = ""
        shell.conf.data["transcribe_provider"] = "openai"
        status = lwa.LwaApplication.status(shell)
        self.assertIn("modules", status)
        self.assertNotIn("smart_routing", status["modules"])
        self.assertNotIn("coding", status["modules"])
        self.assertNotIn("vision", status["modules"])
        self.assertNotIn("audio_analysis", status["modules"])
        self.assertNotIn("raw", status)
        self.assertEqual(status["report"], {"running": False, "queued": 0})

    def test_typing_shortcuts_are_dispatched_without_touching_dictation(self):
        shell = self._shell()
        shell.last_evdev = {}
        shell.last_toggle = mock.Mock()
        shell.last_toggle.isValid.return_value = False
        shell.request_typing = mock.Mock()
        shell.apply_typing = mock.Mock()
        shell.dismiss_typing = mock.Mock()
        shell.open_chat = mock.Mock()

        shell._on_evdev("typing")
        shell._on_evdev("typing-apply")
        shell._on_evdev("typing-dismiss")

        shell.request_typing.assert_called_once_with()
        shell.apply_typing.assert_called_once_with()
        shell.dismiss_typing.assert_called_once_with()
        shell.open_chat.assert_not_called()
        shell._begin_recording.assert_not_called()

    def test_typing_modifier_timeout_is_shown_as_actionable_status(self):
        shell = self._shell()
        shell.typing_overlay = mock.Mock()
        shell._refresh_tray = mock.Mock()
        capture = writing_assistant.CaptureResult(
            writing_assistant.CaptureStatus.UNAVAILABLE,
            reason="Release the shortcut keys and try again.",
        )

        shell._on_typing_outcome(capture, None)

        message = shell.typing_overlay.show_status.call_args.args[0]
        self.assertIn("Release", message)

    def test_apply_modifier_timeout_is_shown_as_actionable_status(self):
        shell = self._shell()
        shell.typing = mock.Mock()
        shell.typing.apply.return_value = writing_assistant.ApplyResult(
            writing_assistant.ApplyStatus.UNAVAILABLE,
            "Release the shortcut keys and try again.",
        )
        shell.typing_overlay = mock.Mock()
        shell._refresh_tray = mock.Mock()

        shell.apply_typing()

        message = shell.typing_overlay.show_status.call_args.args[0]
        self.assertIn("Release", message)


if __name__ == "__main__":
    unittest.main()
