"""The feature switches shared by LWA's settings and runtime."""

import unittest

import assistant_modules


class AssistantModules(unittest.TestCase):
    def test_module_order_is_stable_for_the_settings_ui(self):
        self.assertEqual(
            assistant_modules.ids(),
            (
                "dictation",
                "typing",
                "chat",
                "transcription",
            ),
        )

    def test_defaults_keep_existing_workflows_on_and_new_capabilities_off(self):
        defaults = assistant_modules.default_settings()
        self.assertEqual(
            defaults,
            {
                "dictation_enabled": True,
                "typing_enabled": True,
                "chat_enabled": True,
                "transcription_enabled": True,
            },
        )

    def test_unknown_module_ids_fail_closed(self):
        with self.assertRaises(KeyError):
            assistant_modules.descriptor("not-a-feature")
        with self.assertRaises(KeyError):
            assistant_modules.is_enabled({}, "not-a-feature")

    def test_removed_coding_and_media_switches_are_not_runtime_modules(self):
        for module_id in ("coding", "vision", "audio_analysis", "smart_routing"):
            with self.assertRaises(KeyError):
                assistant_modules.descriptor(module_id)

    def test_typing_assistant_requires_the_local_model_even_when_dictation_uses_remote(self):
        conf = {**assistant_modules.default_settings(),
                "cleanup_provider": "openrouter"}
        available, reason = assistant_modules.availability(conf, "typing")
        self.assertFalse(available)
        self.assertIn("local", reason.lower())


if __name__ == "__main__":
    unittest.main()
