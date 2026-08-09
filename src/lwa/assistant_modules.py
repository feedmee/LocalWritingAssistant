"""The feature contract shared by LWA settings and runtime.

The descriptors deliberately contain no UI or model-launching code.  A module
can be shown in Settings before its implementation is available, while the
runtime still has one place to ask whether it is enabled and usable.  This is
also the boundary that keeps the future LocalWritingAssistant capabilities from
starting a second model host.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class ModuleDescriptor:
    id: str
    label: str
    setting: str
    default_enabled: bool
    description: str


@dataclass(frozen=True)
class ModuleStatus:
    enabled: bool
    available: bool
    reason: str


MODULES = (
    ModuleDescriptor(
        "dictation", "Dikte", "dictation_enabled", True,
        "Voice dictation through the integrated local Whisper pipeline.",
    ),
    ModuleDescriptor(
        "typing", "Typing Assistant", "typing_enabled", True,
        "Local Grammarly-style suggestions for ordinary Windows text fields.",
    ),
    ModuleDescriptor(
        "chat", "Chat", "chat_enabled", True,
        "Written and voice chat using the existing LWA chat window.",
    ),
    ModuleDescriptor(
        "transcription", "Transcription", "transcription_enabled", True,
        "Transcribe an audio or video file with the selected Whisper provider.",
    ),
)

_BY_ID = {module.id: module for module in MODULES}


def ids():
    """Return stable module ids in the order used by Settings."""
    return tuple(module.id for module in MODULES)


def descriptor(module_id):
    """Return a descriptor, raising for typos instead of silently disabling work."""
    try:
        return _BY_ID[module_id]
    except KeyError:
        raise KeyError(f"unknown assistant module: {module_id}") from None


def default_settings():
    """Return a fresh config fragment for all feature switches."""
    return {module.setting: module.default_enabled for module in MODULES}


def is_enabled(conf, module_id):
    """Read a module switch from a Config-like or mapping object."""
    module = descriptor(module_id)
    return bool(conf[module.setting])


def availability(conf, module_id):
    """Return ``(available, reason)`` without launching a model or network call."""
    module = descriptor(module_id)
    if module_id == "dictation":
        ready = getattr(conf, "transcribe_ready", lambda: True)()
        return bool(ready), "Configure a working Whisper provider under Models."
    if module_id == "transcription":
        ready = getattr(conf, "transcribe_ready", lambda: True)()
        return bool(ready), "Configure a working transcription provider under Models."
    if module_id == "typing":
        ready_fn = getattr(conf, "local_llm_ready", None)
        ready = bool(ready_fn()) if callable(ready_fn) else False
        return bool(ready), "Download the selected local Gemma model under Models."
    if module_id == "chat":
        provider = conf["assistant_provider"]
        if provider == "local":
            ready_fn = getattr(conf, "local_llm_ready", None)
            ready = bool(ready_fn()) if callable(ready_fn) else False
            return bool(ready), "Download the selected local Gemma model under Models."
        return True, "The selected provider is configured in LWA."
    return False, "No availability check is defined for this module."


def status(conf, module_id):
    """Return a UI-safe status; no text, prompt, clipboard, or telemetry is stored."""
    enabled = is_enabled(conf, module_id)
    available, reason = availability(conf, module_id)
    if not enabled:
        return ModuleStatus(False, available, "Disabled in Settings.")
    if not available:
        return ModuleStatus(True, False, reason)
    return ModuleStatus(True, True, reason)
