"""Report progress output must never echo document or model text."""

import contextlib
import io
import pathlib
import tempfile
import unittest
from unittest import mock

from docx import Document

from report_corrector.agents import ai_backend, text_corrector_agent


class ReportProgressPrivacy(unittest.TestCase):
    def tearDown(self):
        ai_backend.configure(ai_mode="local")

    def test_local_batch_progress_does_not_echo_model_output(self):
        private_answer = "PRIVATE_MODEL_OUTPUT"
        items = [(0, object(), "body", "ordinary input paragraph")]
        output = io.StringIO()
        with mock.patch.object(ai_backend, "generate",
                               return_value=f"[1]\n{private_answer}"), \
                contextlib.redirect_stdout(output):
            text_corrector_agent._correct_batch_local(items)
        self.assertNotIn(private_answer, output.getvalue())

    def test_correction_progress_does_not_echo_original_or_corrected_text(self):
        private_input = "PRIVATE_REPORT_INPUT"
        private_answer = "PRIVATE_REPORT_CORRECTION"
        with tempfile.TemporaryDirectory() as folder:
            source = pathlib.Path(folder) / "source.docx"
            target = pathlib.Path(folder) / "result.docx"
            document = Document()
            document.add_paragraph(private_input)
            document.save(source)
            output = io.StringIO()
            ai_backend.configure(ai_mode="local")
            with mock.patch.object(text_corrector_agent, "_should_correct",
                                   return_value=True), \
                    mock.patch.object(text_corrector_agent,
                                      "_correct_batch_local",
                                      return_value={0: private_answer}), \
                    mock.patch.object(text_corrector_agent,
                                      "_apply_correction", return_value=True), \
                    contextlib.redirect_stdout(output):
                text_corrector_agent.correct_document(source, target)
        progress = output.getvalue()
        self.assertNotIn(private_input, progress)
        self.assertNotIn(private_answer, progress)
