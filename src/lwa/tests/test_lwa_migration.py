import pathlib
import tempfile
import unittest

from migration import MigrationConflictError, migrate_legacy_data


class LwaMigrationTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = pathlib.Path(self.temp.name)
        self.local = self.root / "Local"
        self.roaming = self.root / "Roaming"
        self.legacy_data = self.local / "dikte"
        self.legacy_config = self.roaming / "dikte"
        (self.legacy_data / "models" / "llm").mkdir(parents=True)
        self.legacy_config.mkdir(parents=True)
        (self.legacy_data / "models" / "llm" / "model.gguf").write_bytes(b"model")
        (self.legacy_data / "history.jsonl").write_text("private history", encoding="utf-8")
        (self.legacy_data / "llama-server.log").write_text("transient", encoding="utf-8")
        (self.legacy_data / "llama-server.pid").write_text("123", encoding="ascii")
        (self.legacy_config / "config.json").write_text("{}", encoding="utf-8")

    def test_dry_run_reports_without_changing_legacy_data(self):
        report = migrate_legacy_data(self.local, self.roaming, execute=False)

        self.assertFalse(report.executed)
        self.assertEqual(2, len(report.moves))
        self.assertTrue(self.legacy_data.exists())
        self.assertTrue(self.legacy_config.exists())
        self.assertFalse((self.local / "LWA").exists())
        self.assertEqual(1, len(report.model_hashes))

    def test_execute_moves_private_data_and_removes_only_transient_files(self):
        report = migrate_legacy_data(self.local, self.roaming, execute=True)

        self.assertTrue(report.executed)
        self.assertFalse(self.legacy_data.exists())
        self.assertFalse(self.legacy_config.exists())
        self.assertEqual("private history", (self.local / "LWA" / "history.jsonl").read_text(encoding="utf-8"))
        self.assertTrue((self.local / "LWA" / "models" / "llm" / "model.gguf").exists())
        self.assertFalse((self.local / "LWA" / "llama-server.log").exists())
        self.assertFalse((self.local / "LWA" / "llama-server.pid").exists())
        self.assertTrue((self.roaming / "LWA" / "config.json").exists())
        self.assertEqual(2, len(report.removed_transient_files))

    def test_existing_destination_fails_without_partial_changes(self):
        (self.local / "LWA").mkdir(parents=True)

        with self.assertRaises(MigrationConflictError):
            migrate_legacy_data(self.local, self.roaming, execute=True)

        self.assertTrue(self.legacy_data.exists())
        self.assertTrue(self.legacy_config.exists())
        self.assertTrue((self.local / "LWA").exists())
        self.assertFalse((self.roaming / "LWA").exists())


if __name__ == "__main__":
    unittest.main()
