"""Release identity shared by the runtime and Windows packaging tools."""

import pathlib
import shutil
import subprocess
import tempfile
import unittest

import api
import hub


APP_ROOT = pathlib.Path(__file__).resolve().parents[1]
VERSION_READER = APP_ROOT / "scripts" / "read-version.ps1"
VERSION_INFO_WRITER = APP_ROOT / "scripts" / "write-version-info.ps1"
LICENSE_COLLECTOR = APP_ROOT / "scripts" / "collect_licenses.py"
RELEASE_MANIFEST_WRITER = APP_ROOT.parent.parent / "scripts" / "write-release-manifest.ps1"


class ReleaseIdentity(unittest.TestCase):
    def test_release_legal_collection_is_present_and_pinned(self):
        self.assertTrue(LICENSE_COLLECTOR.is_file())
        collector = LICENSE_COLLECTOR.read_text(encoding="utf-8")
        for package in ("PyQt6", "numpy", "sounddevice", "soxr", "psutil",
                        "python-docx", "lxml", "google-genai", "pyinstaller"):
            self.assertIn(f'"{package}"', collector)

    def test_release_manifest_writer_is_present_and_redacts_user_data(self):
        self.assertTrue(RELEASE_MANIFEST_WRITER.is_file())
        script = RELEASE_MANIFEST_WRITER.read_text(encoding="utf-8")
        self.assertIn("Get-FileHash", script)
        self.assertIn("installer_signed = $false", script)
        self.assertNotIn("clipboard", script.lower())
        self.assertNotIn("transcript", script.lower())

    def test_release_candidate_version_drives_runtime_user_agents(self):
        expected = "LWA/1.0.0-rc.1 (+https://github.com/feedmee/LocalWritingAssistant)"
        self.assertEqual(api.USER_AGENT, expected)
        self.assertEqual(hub.USER_AGENT, expected)

    @unittest.skipUnless(shutil.which("powershell.exe"), "Windows packaging test")
    def test_packaging_reads_the_same_release_candidate_version(self):
        completed = subprocess.run(
            ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
             "-File", str(VERSION_READER)],
            cwd=APP_ROOT,
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(completed.stdout.strip(), "1.0.0-rc.1")

    @unittest.skipUnless(shutil.which("powershell.exe"), "Windows packaging test")
    def test_packaging_rejects_an_invalid_version(self):
        with tempfile.TemporaryDirectory() as folder:
            invalid = pathlib.Path(folder) / "app_version.py"
            invalid.write_text('APP_VERSION = "latest"\n', encoding="utf-8")
            completed = subprocess.run(
                ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
                 "-File", str(VERSION_READER), "-VersionFile", str(invalid)],
                cwd=APP_ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
        self.assertNotEqual(completed.returncode, 0)
        self.assertNotIn("latest", completed.stdout)

    @unittest.skipUnless(shutil.which("powershell.exe"), "Windows packaging test")
    def test_windows_executable_metadata_uses_the_canonical_version(self):
        with tempfile.TemporaryDirectory() as folder:
            output = pathlib.Path(folder) / "version-info.txt"
            completed = subprocess.run(
                ["powershell.exe", "-NoProfile", "-ExecutionPolicy", "Bypass",
                 "-File", str(VERSION_INFO_WRITER),
                 "-OutputFile", str(output)],
                cwd=APP_ROOT,
                capture_output=True,
                text=True,
                check=False,
            )
            self.assertEqual(completed.returncode, 0, completed.stderr)
            metadata = output.read_text(encoding="utf-8")
        self.assertIn("filevers=(1, 0, 0, 0)", metadata)
        self.assertIn("ProductVersion', u'1.0.0-rc.1'", metadata)
