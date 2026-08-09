"""Application-owned background controller for report jobs."""

import threading

from PyQt6.QtCore import QObject, pyqtSignal

import report_service


class ReportController(QObject):
    started = pyqtSignal()
    progress = pyqtSignal(str)
    finished = pyqtSignal(dict)
    failed = pyqtSignal(str)

    def __init__(self, conf=None, parent=None):
        super().__init__(parent)
        self.conf = conf
        self._lock = threading.Lock()
        self._thread = None
        self._cancel = threading.Event()
        self._log_lines = []
        self.last_result = None

    @property
    def log_lines(self):
        return tuple(self._log_lines)

    @property
    def running(self):
        with self._lock:
            return bool(self._thread and self._thread.is_alive())

    def start(self, options, mode=None, crossref=False):
        if not isinstance(options, report_service.ReportRunOptions):
            options = report_service.ReportRunOptions(
                files=(str(options),), ai_mode="local",
                operation=mode or "both", crossref=crossref)
        with self._lock:
            if self._thread and self._thread.is_alive():
                return False
            self._cancel.clear()
            self._log_lines = []
            self.last_result = None
            self._thread = threading.Thread(
                target=self._run, args=(options,),
                name="lwa-report", daemon=True,
            )
            thread = self._thread
        self.started.emit()
        thread.start()
        return True

    def cancel(self):
        self._cancel.set()
        try:
            from report_corrector.agents import ai_backend
            ai_backend.request_stop()
        except ImportError:
            pass

    def shutdown(self, timeout=5):
        self.cancel()
        with self._lock:
            thread = self._thread
        if thread and thread is not threading.current_thread():
            thread.join(timeout)
        return not thread or not thread.is_alive()

    def _progress(self, message):
        self._log_lines.append(str(message))
        self.progress.emit(str(message))

    def _run(self, options):
        try:
            key = self.conf.report_gemini_key() if self.conf else ""
            result = report_service.run_reports(
                options, api_key=key,
                should_stop=self._cancel.is_set,
                on_progress=self._progress,
            )
            self.last_result = result.as_dict() if hasattr(result, "as_dict") else result
            self.finished.emit(self.last_result)
        except Exception as exc:
            self.failed.emit(str(exc).splitlines()[0])
