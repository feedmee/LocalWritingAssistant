"""Local, approval-gated writing suggestions for ordinary Windows text fields.

Dictation cleanup remains in :mod:`worker`.  This module is the separate
Grammarly-style path: it captures only an explicitly selected text range,
asks the already-owned local llama.cpp server for a bounded structured
suggestion, and applies it only after a second user action.  The default
adapters deliberately fail closed on fields that cannot be identified safely.

No text handled here is written to history, logs, configuration, or a remote
endpoint.  The source and suggestion exist only for the lifetime of the
in-memory request/preview.
"""

from __future__ import annotations

import ctypes
import ctypes.wintypes
import hashlib
import json
import re
import time
import uuid
from dataclasses import dataclass, field

import api
import ggml
import paste
from i18n import t
from platform_support import WINDOWS
from PyQt6.QtCore import QObject, pyqtSignal


MAX_TEXT_CHARS = 4000
DEFAULT_CAPTURE_TIMEOUT = 0.75
LOCAL_SUGGESTION_TIMEOUT = 180


class _GuiThreadInfo(ctypes.Structure):
    """Subset of Win32 GUITHREADINFO needed to find the focused child."""

    _fields_ = (
        ("cbSize", ctypes.wintypes.DWORD),
        ("flags", ctypes.wintypes.DWORD),
        ("hwndActive", ctypes.wintypes.HWND),
        ("hwndFocus", ctypes.wintypes.HWND),
        ("hwndCapture", ctypes.wintypes.HWND),
        ("hwndMenuOwner", ctypes.wintypes.HWND),
        ("hwndMoveSize", ctypes.wintypes.HWND),
        ("hwndCaret", ctypes.wintypes.HWND),
        ("rcCaret", ctypes.wintypes.RECT),
    )


class CaptureStatus:
    SUCCESS = "success"
    BLOCKED = "blocked"
    EMPTY = "empty"
    TOO_LONG = "too-long"
    UNAVAILABLE = "unavailable"


class ApplyStatus:
    APPLIED = "applied"
    STALE = "stale"
    BLOCKED = "blocked"
    UNAVAILABLE = "unavailable"
    FAILED = "failed"


class LocalOnlyError(RuntimeError):
    """Raised when a typing request would leave the machine."""


class CorrectionResponseError(RuntimeError):
    """Raised when the local model does not return a safe suggestion object."""


@dataclass(frozen=True)
class TargetState:
    allowed: bool
    secure: bool
    fingerprint: str
    reason: str = ""


@dataclass(frozen=True)
class SelectionSnapshot:
    text: str = field(repr=False)
    target_fingerprint: str
    source_fingerprint: str


@dataclass(frozen=True)
class CaptureResult:
    status: str
    snapshot: SelectionSnapshot | None = None
    reason: str = ""


@dataclass(frozen=True)
class ApplyResult:
    status: str
    reason: str = ""


@dataclass(frozen=True)
class Suggestion:
    source: str = field(repr=False)
    replacement: str = field(repr=False)
    issues: tuple[str, ...] = ()
    explanation: str = ""
    confidence: float = 0.0


def text_fingerprint(text: str) -> str:
    """Hash text for stale-selection checks without retaining it in diagnostics."""
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def _strip_json_fence(text: str) -> str:
    value = str(text or "").strip()
    if value.startswith("```") and value.endswith("```"):
        value = value[3:-3].strip()
        if value.lower().startswith("json"):
            value = value[4:].lstrip()
    return value


_PROTECTED_TOKEN = re.compile(
    r"(?:https?://[^\s]+|[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}|`[^`\n]+`|\b\d[\d.,:/-]*\b)"
)


def _protected_tokens(text: str) -> tuple[str, ...]:
    return tuple(_PROTECTED_TOKEN.findall(text))


def parse_suggestion(source: str, response: str, maximum_characters: int = MAX_TEXT_CHARS):
    """Validate the model object and return a minimal in-memory suggestion.

    A plain prose answer is intentionally rejected.  A writing assistant must
    never replace an entire selection because the model forgot its contract.
    """
    if not isinstance(source, str) or not source.strip():
        return None
    if len(source) > maximum_characters:
        return None
    try:
        payload = json.loads(_strip_json_fence(response))
    except (TypeError, json.JSONDecodeError):
        return None
    if not isinstance(payload, dict):
        return None

    replacement = payload.get("replacement")
    if not isinstance(replacement, str):
        replacement = payload.get("corrected_text")
    if not isinstance(replacement, str):
        return None
    replacement = replacement.strip()
    if not replacement or replacement == source.strip():
        return None
    if len(replacement) > maximum_characters:
        return None
    # URLs, e-mail addresses, numbers and inline code are not prose to rewrite.
    if _protected_tokens(source) != _protected_tokens(replacement):
        return None

    raw_issues = payload.get("issues", ())
    if isinstance(raw_issues, str):
        raw_issues = (raw_issues,)
    if not isinstance(raw_issues, (list, tuple)):
        raw_issues = ()
    issues = tuple(str(item).strip()[:40] for item in raw_issues if str(item).strip())[:5]
    explanation = payload.get("explanation", "")
    if not isinstance(explanation, str):
        explanation = ""
    try:
        confidence = float(payload.get("confidence", 0.0))
    except (TypeError, ValueError):
        confidence = 0.0
    confidence = min(1.0, max(0.0, confidence))
    return Suggestion(
        source=source,
        replacement=replacement,
        issues=issues,
        explanation=explanation[:240],
        confidence=confidence,
    )


WRITING_PROMPT_TR = """Sen yerel bir Türkçe yazım ve dilbilgisi yardımcısısın.
Seçili metni Grammarly benzeri biçimde incele. Yalnızca yazım, noktalama,
dilbilgisi ve açık anlatım bozukluklarını düzelt; anlamı, tonu, uzunluğu,
özel adları, URL'leri, e-postaları, sayıları veya kodu değiştirme. Metin zaten
doğruysa replacement alanına metni aynen yaz.

Yalnızca şu JSON nesnesini döndür; markdown veya açıklama ekleme:
{"replacement":"...","issues":["spelling|punctuation|grammar|clarity"],
"explanation":"kısa açıklama","confidence":0.0}
"""

WRITING_PROMPT_EN = """You are a local writing and grammar assistant.
Review the selected text like Grammarly. Change only spelling, punctuation,
grammar, and obvious clarity errors. Preserve meaning, tone, length, names,
URLs, e-mails, numbers, and code. If it is already correct, return the source
unchanged in replacement.

Return only this JSON object, with no markdown or commentary:
{"replacement":"...","issues":["spelling|punctuation|grammar|clarity"],
"explanation":"brief explanation","confidence":0.0}
"""


def local_suggestion(text: str, conf, timeout: int = LOCAL_SUGGESTION_TIMEOUT,
                     aborter=None):
    """Ask the LWA-owned local llama.cpp server for one safe suggestion."""
    model = str(conf.get("local_llm_model") or "").strip()
    if not model:
        raise LocalOnlyError(t("No local writing model is configured."))
    base_url = api.serving(ggml.llm)
    prompt = WRITING_PROMPT_TR if str(conf.get("language") or "").startswith("tr") else WRITING_PROMPT_EN
    response = api.cleanup(
        text,
        "",
        model,
        prompt,
        reasoning="none",
        base_url=base_url,
        timeout=max(int(timeout), api.LOCAL_TIMEOUT),
        provider="local-llm",
        service=t("Local model"),
        aborter=aborter,
    )
    suggestion = parse_suggestion(text, response)
    if suggestion is None:
        raise CorrectionResponseError(t("The local model returned no safe suggestion."))
    return suggestion


class ClipboardPort:
    """Small adapter so clipboard ownership is easy to test and reason about."""

    def read(self):
        return paste.read_clipboard()

    def write_bytes(self, value):
        paste.copy_bytes(value)

    def clear(self):
        paste.copy("")


class KeyboardPort:
    def wait_until_modifiers_released(self, timeout):
        return paste.wait_for_modifier_release(timeout=timeout)

    def press(self, shortcut):
        paste.press(shortcut)


class WindowsTargetInspector:
    """Allow only identifiable ordinary edit controls on the first Windows MVP."""

    ES_PASSWORD = 0x20
    GWL_STYLE = -16
    _SAFE_PROCESSES = {
        "notepad", "wordpad", "notepad++", "code", "cursor", "devenv",
        "windowsterminal", "warp", "codex", "gvim", "sumatrapdf", "winword",
        "excel", "powerpnt", "outlook", "onenote", "obsidian", "notion",
        "discord", "slack", "teams", "ms-teams", "chatgpt", "chrome", "msedge", "firefox",
        "brave", "opera", "vivaldi",
    }
    _SAFE_CLASSES = {
        "edit", "richedit20w", "richedit50w", "richedit", "richeditd2dpt",
        "chrome_renderwidgethosthwnd", "mozillawindowclass",
        "applicationframewindow", "windows.ui.core.corewindow",
        "textinputhost", "webviewhost", "webview2", "cefclient",
        "_wwg", "_wwb", "cascadia_hosting_window_class",
    }
    _SAFE_CLASS_PREFIXES = (
        "scintilla", "windowsforms10.edit", "chrome_", "webview",
        "electron", "qt", "qwidget", "mozilla",
    )
    _SECURE_PROCESSES = {
        "keepass", "keepassxc", "1password", "bitwarden", "lastpass",
        "credentialui", "consent",
    }

    @classmethod
    def is_safe_target(cls, process_key, class_key, style):
        """Check a redacted Win32 target identity without touching its text."""
        process_key = str(process_key or "").lower().removesuffix(".exe")
        class_key = str(class_key or "").lower()
        if style & cls.ES_PASSWORD:
            return False
        if process_key in cls._SECURE_PROCESSES:
            return False
        if any(token in class_key for token in ("password", "credential", "secret")):
            return False
        safe_process = (
            process_key in cls._SAFE_PROCESSES
            or any(process_key.startswith(prefix) for prefix in (
                "chrome", "msedge", "firefox", "brave", "electron",
            ))
        )
        safe_class = (
            class_key in cls._SAFE_CLASSES
            or any(class_key.startswith(prefix) for prefix in cls._SAFE_CLASS_PREFIXES)
        )
        return bool(safe_process and safe_class)

    def inspect(self):
        if not WINDOWS:
            return TargetState(False, False, "non-windows", "Windows text access is required.")
        try:
            user32 = ctypes.windll.user32
            kernel32 = ctypes.windll.kernel32
            foreground = user32.GetForegroundWindow()
            if not foreground:
                return TargetState(False, False, "", "No focused text control.")
            handle = self._focused_handle(user32, foreground)
            class_name = ctypes.create_unicode_buffer(256)
            user32.GetClassNameW(handle, class_name, len(class_name))
            style = user32.GetWindowLongPtrW(handle, self.GWL_STYLE)
            pid = ctypes.wintypes.DWORD()
            user32.GetWindowThreadProcessId(handle, ctypes.byref(pid))
            process = self._process_name(kernel32, pid.value)
            process_key = process.lower().removesuffix(".exe")
            class_key = class_name.value.lower()
            fingerprint = f"{int(handle):x}:{process_key}:{class_key}"
            if style & self.ES_PASSWORD or process_key in self._SECURE_PROCESSES:
                return TargetState(False, True, fingerprint, "Secure field.")
            if not self.is_safe_target(process_key, class_key, style):
                return TargetState(
                    False, False, fingerprint,
                    "Focused control is not verified as a safe text field.",
                )
            return TargetState(True, False, fingerprint, "")
        except (AttributeError, OSError, ValueError):
            return TargetState(False, False, "", "Focused control could not be verified.")

    @staticmethod
    def _focused_handle(user32, foreground):
        """Resolve the actual edit child instead of inspecting the app shell."""
        process_id = ctypes.wintypes.DWORD()
        thread_id = user32.GetWindowThreadProcessId(
            foreground, ctypes.byref(process_id)
        )
        info = _GuiThreadInfo()
        info.cbSize = ctypes.sizeof(info)
        if thread_id and user32.GetGUIThreadInfo(thread_id, ctypes.byref(info)):
            return info.hwndFocus or info.hwndActive or foreground
        return foreground

    @staticmethod
    def _process_name(kernel32, pid):
        PROCESS_QUERY_LIMITED_INFORMATION = 0x1000
        handle = kernel32.OpenProcess(PROCESS_QUERY_LIMITED_INFORMATION, False, pid)
        if not handle:
            return ""
        try:
            size = ctypes.wintypes.DWORD(260)
            buffer = ctypes.create_unicode_buffer(size.value)
            if not kernel32.QueryFullProcessImageNameW(handle, 0, buffer, ctypes.byref(size)):
                return ""
            return buffer.value.rsplit("\\", 1)[-1]
        finally:
            kernel32.CloseHandle(handle)


class SelectionTransaction:
    """Capture and apply a selected range with clipboard ownership checks."""

    def __init__(self, clipboard=None, keyboard=None, inspector=None,
                 max_chars=MAX_TEXT_CHARS, wait_seconds=DEFAULT_CAPTURE_TIMEOUT,
                 clock=None, modifier_release_timeout=1.5):
        self.clipboard = clipboard or ClipboardPort()
        self.keyboard = keyboard or KeyboardPort()
        self.inspector = inspector or WindowsTargetInspector()
        self.max_chars = int(max_chars)
        self.wait_seconds = float(wait_seconds)
        self.clock = clock or time.monotonic
        self.modifier_release_timeout = float(modifier_release_timeout)

    def capture(self):
        target = self.inspector.inspect()
        if target.secure or not target.allowed:
            return CaptureResult(CaptureStatus.BLOCKED, reason=target.reason)
        if not self.keyboard.wait_until_modifiers_released(
                self.modifier_release_timeout):
            return CaptureResult(
                CaptureStatus.UNAVAILABLE,
                reason=t("Release the shortcut keys and try again."),
            )
        current = self.inspector.inspect()
        if current.secure or not current.allowed:
            return CaptureResult(CaptureStatus.BLOCKED, reason=current.reason)
        if current.fingerprint != target.fingerprint:
            return CaptureResult(
                CaptureStatus.UNAVAILABLE,
                reason=t("The focused text field changed; try again."),
            )
        selected, _backup = self._read_selection()
        if selected is None or not selected.strip():
            return CaptureResult(CaptureStatus.EMPTY)
        if len(selected) > self.max_chars:
            return CaptureResult(CaptureStatus.TOO_LONG)
        snapshot = SelectionSnapshot(
            text=selected,
            target_fingerprint=target.fingerprint,
            source_fingerprint=text_fingerprint(selected),
        )
        return CaptureResult(CaptureStatus.SUCCESS, snapshot=snapshot)

    def apply(self, snapshot: SelectionSnapshot, replacement: str):
        if not isinstance(snapshot, SelectionSnapshot) or not replacement.strip():
            return ApplyResult(ApplyStatus.FAILED, "Invalid suggestion.")
        if len(replacement) > self.max_chars:
            return ApplyResult(ApplyStatus.BLOCKED, "The suggestion is too long.")
        if _protected_tokens(snapshot.text) != _protected_tokens(replacement):
            return ApplyResult(ApplyStatus.BLOCKED, "Protected tokens cannot be changed.")
        target = self.inspector.inspect()
        if target.secure or not target.allowed:
            return ApplyResult(ApplyStatus.BLOCKED, target.reason)
        if target.fingerprint != snapshot.target_fingerprint:
            return ApplyResult(ApplyStatus.STALE, "The focused text field changed.")
        if not self.keyboard.wait_until_modifiers_released(
                self.modifier_release_timeout):
            return ApplyResult(
                ApplyStatus.UNAVAILABLE,
                t("Release the shortcut keys and try again."),
            )
        current = self.inspector.inspect()
        if current.secure or not current.allowed:
            return ApplyResult(ApplyStatus.BLOCKED, current.reason)
        if current.fingerprint != snapshot.target_fingerprint:
            return ApplyResult(ApplyStatus.STALE, "The focused text field changed.")
        selected, backup = self._read_selection()
        if selected is None or text_fingerprint(selected) != snapshot.source_fingerprint:
            return ApplyResult(ApplyStatus.STALE, "The selected text changed.")
        self.clipboard.write_bytes(replacement.encode("utf-8"))
        try:
            self.keyboard.press("ctrl+v")
        except Exception as exc:
            return ApplyResult(ApplyStatus.FAILED, str(exc))
        current = self.clipboard.read()
        if current == replacement.encode("utf-8"):
            self._restore(backup)
        return ApplyResult(ApplyStatus.APPLIED)

    def _read_selection(self):
        backup = self.clipboard.read()
        sentinel = f"__dikte_selection_{uuid.uuid4().hex}__".encode("ascii")
        self.clipboard.write_bytes(sentinel)
        selected = None
        try:
            self.keyboard.press("ctrl+c")
            deadline = self.clock() + self.wait_seconds
            while self.clock() < deadline:
                value = self.clipboard.read()
                if value not in (None, sentinel):
                    try:
                        selected = value.decode("utf-8")
                    except (AttributeError, UnicodeDecodeError):
                        selected = None
                    break
                time.sleep(0.01)
        finally:
            current = self.clipboard.read()
            if current == sentinel or (selected is not None and current == selected.encode("utf-8")):
                self._restore(backup)
        return selected, backup

    def _restore(self, backup):
        if backup is None:
            self.clipboard.clear()
        else:
            self.clipboard.write_bytes(backup)


class TypingAssistant(QObject):
    """Own one request at a time and keep approval outside the model thread."""

    outcome = pyqtSignal(object, object)  # CaptureResult, Suggestion | None
    failed = pyqtSignal(str)
    stage = pyqtSignal(str)

    def __init__(self, conf, transaction=None, parent=None):
        super().__init__(parent)
        self.conf = conf
        self.transaction = transaction or SelectionTransaction()
        self._lock = __import__("threading").Lock()
        self._thread = None
        self._aborter = None
        self._snapshot = None
        self._suggestion = None

    @property
    def busy(self):
        with self._lock:
            return self._thread is not None and self._thread.is_alive()

    @property
    def suggestion(self):
        with self._lock:
            return self._snapshot, self._suggestion

    def run_once(self):
        """Synchronous core used by tests and the worker thread."""
        capture = self.transaction.capture()
        if capture.status != CaptureStatus.SUCCESS or capture.snapshot is None:
            return capture, None
        suggestion = local_suggestion(
            capture.snapshot.text,
            self.conf,
            aborter=self._aborter,
        )
        return capture, suggestion

    def request(self):
        if self.busy:
            return False
        self.cancel()
        self._aborter = api.Aborter()

        def work():
            try:
                self.stage.emit(t("Reading selected text…"))
                capture, suggestion = self.run_once()
                with self._lock:
                    self._snapshot = capture.snapshot
                    self._suggestion = suggestion
                self.outcome.emit(capture, suggestion)
            except api.Aborted:
                return
            except Exception as exc:
                self.failed.emit(short_status(exc))
            finally:
                with self._lock:
                    self._thread = None
                    self._aborter = None

        thread = __import__("threading").Thread(target=work, daemon=True)
        with self._lock:
            self._thread = thread
        thread.start()
        return True

    def apply(self):
        with self._lock:
            snapshot, suggestion = self._snapshot, self._suggestion
        if snapshot is None or suggestion is None:
            return ApplyResult(ApplyStatus.FAILED, "No suggestion is waiting.")
        result = self.transaction.apply(snapshot, suggestion.replacement)
        if result.status == ApplyStatus.APPLIED:
            with self._lock:
                self._snapshot = None
                self._suggestion = None
        return result

    def dismiss(self):
        with self._lock:
            self._snapshot = None
            self._suggestion = None

    def cancel(self):
        aborter = self._aborter
        if aborter is not None:
            aborter.abort()


def short_status(error):
    """Return a UI-safe one-line error without echoing selected text."""
    return str(error).splitlines()[0][:240]
