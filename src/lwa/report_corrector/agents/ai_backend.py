"""AI boundary for the integrated Report Corrector.

Local work is sent through LWA's single llama.cpp coordinator.  Gemini is an
explicit Report Corrector-only provider and is never exposed to the rest of
the application.
"""

import collections
import threading
import time

import api


MODELS_BIG = [
    "gemini-3.6-flash",
    "gemini-3.5-flash",
    "gemini-3-flash-preview",
    "gemini-2.5-flash",
]
MODELS_SMALL = ["gemini-3.5-flash-lite"]
_RPM_MAX = 3
_MIN_INTERVAL = 20.0


class BackendError(RuntimeError):
    pass


_cfg = {"backend": "lwa", "quota_exhausted": False, "active_model": None}
_should_stop = lambda: False
_forced_stop = threading.Event()
_aborter = api.Aborter()
_req_times = collections.deque()
_rate_lock = threading.Lock()
_api_key = ""
_client_factory = None
_throttler = None
_sleeper = None


def _new_client(key):
    from google import genai
    return genai.Client(api_key=key)


def configure(should_stop=None, *, ai_mode="local", api_key="",
              client_factory=None, throttle=None, sleeper=None):
    """Select a provider for one run and reset cancellation state."""
    global _should_stop, _aborter, _api_key, _client_factory, _throttler, _sleeper
    if ai_mode not in ("online", "local", "auto"):
        raise BackendError("Bilinmeyen yapay zeka modu.")
    key = (api_key or "").strip()
    if ai_mode == "online" and not key:
        raise BackendError("Online Gemini için Rapor Düzeltici API anahtarı gerekli.")
    backend = "gemini" if ai_mode == "online" or (ai_mode == "auto" and key) else "lwa"
    _should_stop = should_stop or (lambda: False)
    _forced_stop.clear()
    _aborter = api.Aborter()
    _api_key = key
    _client_factory = client_factory or _new_client
    _throttler = throttle or _throttle
    _sleeper = sleeper or _interruptible_sleep
    _cfg.update(backend=backend, quota_exhausted=False, active_model=None)
    return backend


def clear_stop():
    _forced_stop.clear()


def request_stop():
    _forced_stop.set()
    _aborter.abort()


def is_stop_requested():
    return _forced_stop.is_set() or bool(_should_stop())


def active_backend():
    return _cfg["backend"]


def detect_backend(mode="3"):
    mapping = {"1": "online", "2": "local", "3": "auto"}
    try:
        configure(_should_stop, ai_mode=mapping.get(mode, mode), api_key=_api_key)
        return True
    except BackendError:
        return False


def models_for_task(task):
    return list(MODELS_SMALL + MODELS_BIG if task == "small" else MODELS_BIG)


def chunk_chars(kind):
    """Larger cloud chunks retain upstream throughput; local stays conservative."""
    if active_backend() == "gemini":
        return 200_000 if kind == "contradictions" else 35_000
    return 20_000


def _interruptible_sleep(seconds):
    _forced_stop.wait(timeout=seconds)


def _throttle(on_wait=None):
    with _rate_lock:
        while not is_stop_requested():
            now = time.monotonic()
            while _req_times and now - _req_times[0] > 60:
                _req_times.popleft()
            wait = 0.0
            reason = ""
            if _req_times and now - _req_times[-1] < _MIN_INTERVAL:
                wait = _MIN_INTERVAL - (now - _req_times[-1])
                reason = "min_interval"
            if len(_req_times) >= _RPM_MAX:
                rpm_wait = 60 - (now - _req_times[0]) + 0.05
                if rpm_wait > wait:
                    wait, reason = rpm_wait, "rpm"
            if wait <= 0:
                _req_times.append(now)
                return True
            if on_wait:
                on_wait(wait, reason)
            _interruptible_sleep(wait)
        return False


def _gemini_config(system_prompt, max_tokens):
    try:
        from google.genai import types
        return types.GenerateContentConfig(
            system_instruction=system_prompt,
            temperature=0.1,
            max_output_tokens=max_tokens,
        )
    except ImportError:
        # Allows a packaged dependency failure to surface at Client creation,
        # while injected boundary clients in unit tests remain usable.
        return {"system_instruction": system_prompt, "temperature": 0.1,
                "max_output_tokens": max_tokens}


def _gemini_generate(system_prompt, user_prompt, max_tokens, task, on_wait):
    client = _client_factory(_api_key)
    try:
        config = _gemini_config(system_prompt, max_tokens)
        for model in models_for_task(task):
            for attempt in range(2):
                if is_stop_requested():
                    return None
                try:
                    if not _throttler(on_wait):
                        return None
                    response = client.models.generate_content(
                        model=model, contents=user_prompt, config=config)
                    text = (getattr(response, "text", "") or "").strip()
                    if text:
                        _cfg["active_model"] = model
                        return text
                    break
                except Exception as exc:
                    message = str(exc)
                    upper = message.upper()
                    if "404" in message or "NOT FOUND" in upper:
                        break
                    if "429" in message or "QUOTA" in upper or "EXHAUSTED" in upper:
                        if attempt == 0:
                            _sleeper(_MIN_INTERVAL)
                            continue
                        break
                    if "503" in message or "UNAVAILABLE" in upper:
                        if attempt == 0:
                            _sleeper(5.0)
                            continue
                        break
                    break
        _cfg["quota_exhausted"] = True
        return None
    finally:
        close = getattr(client, "close", None)
        if close:
            close()


def generate(system_prompt, user_prompt, max_tokens=1200, task="big", on_wait=None):
    if is_stop_requested():
        return None
    if active_backend() == "gemini":
        return _gemini_generate(system_prompt, user_prompt, max_tokens, task, on_wait)
    try:
        return api.local_generate(
            system_prompt, user_prompt, max_tokens=max_tokens,
            aborter=_aborter, should_stop=is_stop_requested,
        )
    except api.Aborted:
        return None
