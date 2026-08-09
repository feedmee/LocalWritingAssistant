"""Windows platform contracts, with hardware and Win32 calls kept fake."""

import ctypes
import os
import sys
import unittest
import wave
import zipfile
from unittest import mock

import audio
import config as cfg
import ggml
import hotkey
import paste
import platform_support
import windows_startup
from tests.support import LwaTest

windows_only = unittest.skipUnless(sys.platform == "win32", "Windows runtime adapter")


@windows_only
class Paths(LwaTest):
    def test_the_ipc_identity_is_stable_and_not_a_username(self):
        first = platform_support.user_token()
        self.assertEqual(first, platform_support.user_token())
        self.assertEqual(len(first), 16)
        self.assertNotIn(os.environ.get("USERNAME", "unlikely"), first)

    def test_a_normal_windows_first_run_is_local_only(self):
        with mock.patch.dict(os.environ, {}, clear=True):
            conf = cfg.Config()
        self.assertEqual(conf["cleanup_provider"], "local")
        self.assertEqual(conf["local_llm_model"],
                         cfg.WINDOWS_DEFAULT_LOCAL_LLM_MODEL)
        self.assertEqual(conf["local_llm_repo"],
                         cfg.WINDOWS_DEFAULT_LOCAL_LLM_REPO)
        self.assertEqual(conf["assistant_provider"], "local")
        self.assertEqual(conf["assistant_shortcut"], "Ctrl+Alt+A")
        self.assertEqual(conf["chat_shortcut"], "Ctrl+Alt+C")
        self.assertEqual(conf["shortcut"], "Ctrl+Shift+D")
        self.assertTrue(conf["evdev_hotkey"])


@windows_only
class GlobalShortcut(unittest.TestCase):
    def test_ctrl_alt_d_maps_to_the_win32_combination(self):
        modifiers, key = hotkey.WindowsHotkey._parse(" Ctrl + Alt + d ")
        self.assertEqual(key, ord("D"))
        self.assertTrue(modifiers & hotkey.WindowsHotkey.MOD_CONTROL)
        self.assertTrue(modifiers & hotkey.WindowsHotkey.MOD_ALT)
        self.assertTrue(modifiers & hotkey.WindowsHotkey.MOD_NOREPEAT)

    def test_ctrl_alt_c_maps_to_the_written_chat_combination(self):
        modifiers, key = hotkey.WindowsHotkey._parse("Ctrl+Alt+C")
        self.assertEqual(key, ord("C"))
        self.assertTrue(modifiers & hotkey.WindowsHotkey.MOD_CONTROL)
        self.assertTrue(modifiers & hotkey.WindowsHotkey.MOD_ALT)

    def test_an_unknown_key_is_refused(self):
        self.assertEqual(hotkey.WindowsHotkey._parse("Ctrl+F13"), (None, None))


@windows_only
class WasapiRecorder(LwaTest):
    class Stream:
        def __init__(self, **kwargs):
            self.kwargs = kwargs
            self.started = self.stopped = self.closed = False

        def start(self):
            self.started = True

        def stop(self):
            self.stopped = True

        def close(self):
            self.closed = True

    def test_a_selected_microphone_becomes_a_16khz_mono_wav(self):
        made = []

        def stream(**kwargs):
            made.append(self.Stream(**kwargs))
            return made[-1]

        recorder = audio.WindowsRecorder()
        stopped, failures = [], []
        recorder.stopped.connect(lambda *args: stopped.append(args))
        recorder.failed.connect(failures.append)
        with mock.patch.object(audio.sd, "query_devices",
                               return_value={"default_samplerate": 16000}), \
                mock.patch.object(audio.sd, "RawInputStream", side_effect=stream):
            recorder.start(target="3")
            recorder._capture(b"\x01\x00" * 8000, 8000, None, None)
            recorder.stop()
        self.assertEqual(failures, [])
        self.assertEqual(made[0].kwargs["device"], 3)
        self.assertEqual(made[0].kwargs["channels"], 1)
        path, duration, _levels = stopped[0]
        self.addCleanup(os.unlink, path)
        with wave.open(path, "rb") as recorded:
            self.assertEqual(recorded.getframerate(), 16000)
            self.assertEqual(recorded.getnchannels(), 1)
        self.assertAlmostEqual(duration, 0.5, places=2)


@windows_only
class Clipboard(unittest.TestCase):
    def test_unicode_text_goes_to_the_windows_clipboard_adapter(self):
        with mock.patch.object(paste, "_windows_copy") as copied:
            paste.copy("günaydın")
        copied.assert_called_once_with("günaydın")

    def test_paste_is_available_without_an_external_tool(self):
        self.assertTrue(paste.paste_ready())


@windows_only
class PasteInjection(unittest.TestCase):
    def test_modifier_release_gate_observes_physical_key_state(self):
        class User32:
            def __init__(self):
                self.calls = 0

            def GetAsyncKeyState(self, _key):
                self.calls += 1
                return 0x8000 if self.calls == 1 else 0

        user32 = User32()
        with mock.patch.object(paste.ctypes.windll, "user32", user32), \
                mock.patch.object(paste.time, "sleep"):
            released = paste.wait_for_modifier_release(
                timeout=0.1, poll_interval=0.001
            )

        self.assertTrue(released)
        self.assertGreater(user32.calls, 1)

    def test_sendinput_accepts_ctrl_c_for_typing_selection(self):
        send_input = mock.Mock(return_value=4)
        with mock.patch.object(paste.ctypes.windll.user32,
                               "SendInput", send_input):
            paste.press("ctrl+c", delay=0)
        self.assertEqual(send_input.call_args.args[0], 4)

    def test_sendinput_gets_the_complete_win32_input_layout(self):
        # On x64, INPUT is 40 bytes.  A keyboard-only union is 32 bytes and
        # makes SendInput reject the batch with ERROR_INVALID_PARAMETER.
        send_input = mock.Mock(return_value=6)
        with mock.patch.object(paste.ctypes.windll.user32,
                               "SendInput", send_input):
            paste.press("ctrl+shift+v", delay=0)
        count, batch, size = send_input.call_args.args
        self.assertEqual(count, 6)
        self.assertEqual(size, 40)
        self.assertEqual(size, ctypes.sizeof(batch._type_))

    def test_partial_sendinput_is_reported(self):
        send_input = mock.Mock(return_value=0)
        with mock.patch.object(paste.ctypes.windll.user32,
                               "SendInput", send_input), \
                self.assertRaises(paste.PasteError) as caught:
            paste.press("ctrl+v", delay=0)
        self.assertIn("inject", str(caught.exception).lower())


@windows_only
class Releases(LwaTest):
    def setUp(self):
        super().setUp()
        self.patch_attr(ggml, "WINDOWS", True)

    def test_whisper_prefers_cuda_and_keeps_cpu_as_fallback(self):
        self.assertEqual(
            ggml._wanted_assets(ggml.WHISPER),
            ("whisper-cublas-12.4.0-bin-x64.zip", "whisper-bin-x64.zip"),
        )

    def test_llama_prefers_the_vulkan_build(self):
        with mock.patch.object(ggml, "_has_vulkan", return_value=True):
            self.assertEqual(ggml._wanted_assets(ggml.LLAMA)[0],
                             "bin-win-vulkan-x64.zip")

    def test_a_zip_cannot_escape_its_install_directory(self):
        archive = self.path("bad.zip")
        with zipfile.ZipFile(archive, "w") as bundle:
            bundle.writestr("../../escaped.exe", b"bad")
        with self.assertRaises(ggml.LocalError):
            ggml._extract(archive, self.path("unpack"))
        self.assertFalse(self.path("escaped.exe").exists())


@windows_only
class Startup(unittest.TestCase):
    def test_the_startup_command_is_quoted_for_windows(self):
        with mock.patch.object(sys, "frozen", True, create=True), \
                mock.patch.object(sys, "executable", r"C:\Program Files\LWA\LWA.exe"):
            command = windows_startup.command()
        self.assertIn('"C:\\Program Files\\LWA\\LWA.exe"', command)
        self.assertTrue(command.endswith(" --gui"))


if __name__ == "__main__":
    unittest.main()
