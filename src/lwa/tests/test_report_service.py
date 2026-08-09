import pathlib
import tempfile
import unittest
from unittest import mock
import zipfile

import i18n
import report_service


class ReportFiles(unittest.TestCase):
    def test_validation_errors_follow_the_interface_language(self):
        i18n.set_language("en")
        try:
            with self.assertRaisesRegex(report_service.ReportError,
                                        "Select a valid DOCX file"):
                report_service.validate_docx("missing.txt")
            i18n.set_language("tr")
            with self.assertRaisesRegex(report_service.ReportError,
                                        "Geçerli bir DOCX dosyası"):
                report_service.validate_docx("missing.txt")
        finally:
            i18n.set_language("en")

    def test_multiple_files_continue_after_one_file_fails(self):
        options = report_service.ReportRunOptions(
            files=("one.docx", "bad.docx", "three.docx"),
            ai_mode="local", operation="analyze", crossref=False)

        def process(source, *_args, **_kwargs):
            if pathlib.Path(source).name == "bad.docx":
                raise report_service.ReportError("bozuk belge")
            return {"status": "ok", "outputs": [str(source) + ".html"]}

        with mock.patch.object(report_service, "_run_one", process):
            result = report_service.run_reports(options)

        self.assertEqual(result.status, "partial")
        self.assertEqual([item.status for item in result.files],
                         ["ok", "failed", "ok"])
        self.assertEqual(result.files[1].error, "bozuk belge")

    def test_stop_prevents_later_files_from_starting(self):
        options = report_service.ReportRunOptions(
            files=("one.docx", "two.docx"), ai_mode="local",
            operation="analyze", crossref=False)
        stopped = [False]
        calls = []

        def process(source, *_args, **_kwargs):
            calls.append(str(source))
            stopped[0] = True
            return {"status": "stopped", "outputs": []}

        with mock.patch.object(report_service, "_run_one", process):
            result = report_service.run_reports(options,
                                                should_stop=lambda: stopped[0])

        self.assertEqual(result.status, "stopped")
        self.assertEqual(calls, ["one.docx"])
        self.assertEqual(len(result.files), 1)

    def test_run_options_reject_an_empty_file_list(self):
        with self.assertRaises(report_service.ReportError):
            report_service.ReportRunOptions(
                files=(), ai_mode="auto", operation="both", crossref=False)

    def test_outputs_are_beside_source_and_share_one_available_version(self):
        with tempfile.TemporaryDirectory() as folder:
            source = pathlib.Path(folder) / "rapor.docx"
            source.write_bytes(b"source")
            (pathlib.Path(folder) / "rapor_duzeltilmis.docx").write_bytes(b"old")
            paths = report_service.output_paths(source, "both")
            self.assertEqual(paths.corrected.name, "rapor_duzeltilmis_v2.docx")
            self.assertEqual(paths.contradictions.name, "rapor_celiskiler_v2.txt")
            self.assertFalse(paths.corrected.exists())

    def test_docx_validation_accepts_a_small_office_package(self):
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder) / "ok.docx"
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("[Content_Types].xml", "<Types/>")
                archive.writestr("word/document.xml", "<document/>")
            report_service.validate_docx(path)

    def test_docx_validation_rejects_a_package_without_the_document(self):
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder) / "bad.docx"
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("[Content_Types].xml", "<Types/>")
            with self.assertRaises(report_service.ReportError):
                report_service.validate_docx(path)

    def test_docx_validation_rejects_zip_traversal(self):
        with tempfile.TemporaryDirectory() as folder:
            path = pathlib.Path(folder) / "bad.docx"
            with zipfile.ZipFile(path, "w") as archive:
                archive.writestr("[Content_Types].xml", "<Types/>")
                archive.writestr("word/document.xml", "<document/>")
                archive.writestr("../outside", "no")
            with self.assertRaises(report_service.ReportError):
                report_service.validate_docx(path)

    def test_completed_outputs_are_published_without_changing_the_source(self):
        with tempfile.TemporaryDirectory() as folder:
            source = pathlib.Path(folder) / "rapor.docx"
            with zipfile.ZipFile(source, "w") as archive:
                archive.writestr("[Content_Types].xml", "<Types/>")
                archive.writestr("word/document.xml", "<document/>")
            original = source.read_bytes()

            def correct(_source, destination, _mode, crossref=False):
                pathlib.Path(destination).write_bytes(b"corrected")
                return {"corrections": [{"id": 1}], "crossrefs": {}}

            def diff(_corrections, corrected, crossrefs=None):
                base = pathlib.Path(corrected).with_name("rapor_diff")
                base.with_suffix(".html").write_text("diff", encoding="utf-8")
                base.with_suffix(".txt").write_text("diff", encoding="utf-8")

            with mock.patch("report_corrector.agents.text_corrector_agent.run", correct), \
                    mock.patch("report_corrector.agents.diff_reporter.generate_diff_report", diff):
                result = report_service.run_report(source, "correct")

            self.assertEqual(result["status"], "ok")
            self.assertEqual(source.read_bytes(), original)
            self.assertEqual((pathlib.Path(folder) / "rapor_duzeltilmis.docx").read_bytes(),
                             b"corrected")
