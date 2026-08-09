import threading
import unittest
from unittest import mock

from PyQt6.QtWidgets import QApplication

import report_controller


_app = QApplication.instance() or QApplication([])


class ReportControllerTests(unittest.TestCase):
    def test_only_one_report_job_can_run_at_a_time(self):
        entered = threading.Event()
        release = threading.Event()

        def run(*_args, **_kwargs):
            entered.set()
            release.wait(2)
            return {"status": "ok", "outputs": []}

        controller = report_controller.ReportController()
        with mock.patch.object(report_controller.report_service, "run_reports", run):
            self.assertTrue(controller.start(report_controller.report_service.ReportRunOptions(
                files=("a.docx",), ai_mode="local", operation="analyze")))
            self.assertTrue(entered.wait(1))
            self.assertFalse(controller.start(report_controller.report_service.ReportRunOptions(
                files=("b.docx",), ai_mode="local", operation="analyze")))
            release.set()
            controller._thread.join(2)
        self.assertFalse(controller.running)

    def test_cancel_is_forwarded_to_the_running_job(self):
        observed = threading.Event()

        def run(*_args, **kwargs):
            while not kwargs["should_stop"]():
                observed.wait(0.01)
            observed.set()
            return {"status": "stopped", "outputs": []}

        controller = report_controller.ReportController()
        with mock.patch.object(report_controller.report_service, "run_reports", run):
            controller.start(report_controller.report_service.ReportRunOptions(
                files=("a.docx",), ai_mode="local", operation="analyze"))
            controller.cancel()
            controller._thread.join(2)
        self.assertTrue(observed.is_set())

    def test_runtime_log_and_last_result_survive_page_recreation(self):
        result = report_controller.report_service.ReportRunResult(
            status="ok", files=(report_controller.report_service.ReportFileResult(
                source="a.docx", status="ok", outputs=("a.html",)),))

        def run(_options, **kwargs):
            kwargs["on_progress"]("canlı satır")
            return result

        controller = report_controller.ReportController()
        with mock.patch.object(report_controller.report_service, "run_reports", run):
            controller.start(report_controller.report_service.ReportRunOptions(
                files=("a.docx",), ai_mode="local", operation="analyze"))
            controller._thread.join(2)

        self.assertEqual(controller.log_lines, ("canlı satır",))
        self.assertEqual(controller.last_result["outputs"], ["a.html"])
