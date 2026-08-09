import pathlib
import sys
import unittest
from unittest import mock

from app_identity import IDENTITY, UPSTREAM_NAME, UPSTREAM_URL, canonical_paths, logo_path
import config
import ipc
import windows_startup


class LwaIdentityTests(unittest.TestCase):
    def test_dikte_attribution_and_logo_are_part_of_the_product_contract(self):
        self.assertEqual("Dikte", UPSTREAM_NAME)
        self.assertEqual("https://github.com/yusufipk/dikte", UPSTREAM_URL)
        self.assertTrue(logo_path().is_file())

    def test_canonical_windows_identity_drives_public_paths(self):
        paths = canonical_paths(
            pathlib.Path(r"C:\Users\Example\AppData\Local"),
            pathlib.Path(r"C:\Users\Example\AppData\Roaming"),
        )

        self.assertEqual("LWA", IDENTITY.product_name)
        self.assertEqual("LWA.exe", IDENTITY.executable_name)
        self.assertEqual("lwa", IDENTITY.cli_name)
        self.assertEqual("LWA", IDENTITY.run_value_name)
        self.assertEqual("lwa-", IDENTITY.ipc_prefix)
        self.assertEqual(
            pathlib.Path(r"C:\Users\Example\AppData\Local\Programs\LWA"),
            paths.install_dir,
        )
        self.assertEqual(
            pathlib.Path(r"C:\Users\Example\AppData\Local\LWA"),
            paths.data_dir,
        )
        self.assertEqual(
            pathlib.Path(r"C:\Users\Example\AppData\Roaming\LWA"),
            paths.config_dir,
        )

    def test_runtime_modules_use_the_canonical_identity(self):
        self.assertEqual("LWA", config.CONFIG_DIR.name)
        self.assertEqual("LWA", config.DATA_DIR.name)
        self.assertTrue(ipc.SERVER_NAME.startswith("lwa-"))
        self.assertTrue(ipc.script_path().endswith("lwa.py"))
        self.assertEqual("LWA", windows_startup.VALUE_NAME)
        with mock.patch.object(sys, "frozen", False, create=True):
            self.assertIn("lwa.py", windows_startup.command())


if __name__ == "__main__":
    unittest.main()
