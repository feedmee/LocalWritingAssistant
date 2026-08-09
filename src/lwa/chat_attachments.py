"""Local-only image and audio attachments for the unified Chat window.

The Chat UI keeps only an in-memory descriptor until the user sends a request.
Paths and file contents are never written to diagnostics or conversation
history by this module. Media bytes are bounded, encoded in memory, and sent
only to the local multimodal model endpoint.
"""

from __future__ import annotations

import base64
from dataclasses import dataclass, field
from pathlib import Path


class AttachmentKind:
    AUDIO = "audio"
    IMAGE = "image"


class AttachmentError(ValueError):
    """A safe, user-facing attachment rejection without echoing a path."""


# Native Gemma audio is intended for short clips (the model card documents a
# 30-second input limit); cap the in-memory request well below an accidental
# multi-gigabyte file while leaving ordinary voice notes comfortable.
MAX_AUDIO_BYTES = 50 * 1024 * 1024
MAX_IMAGE_BYTES = 20 * 1024 * 1024

AUDIO_EXTENSIONS = frozenset(
    ".mp3 .wav .m4a .ogg .opus .flac .aac .wma".split()
)
IMAGE_EXTENSIONS = frozenset(".png .jpg .jpeg .webp .bmp .gif .tif .tiff".split())

_IMAGE_MIME = {
    ".png": "image/png", ".jpg": "image/jpeg", ".jpeg": "image/jpeg",
    ".webp": "image/webp", ".bmp": "image/bmp", ".gif": "image/gif",
    ".tif": "image/tiff", ".tiff": "image/tiff",
}

_PROTECTED_PARTS = frozenset({
    ".git", ".svn", ".hg", ".env", ".ssh", ".aws", "secrets",
    "credentials", "credential", "models", "runtime", "history",
})
_PROTECTED_NAMES = frozenset({
    "id_rsa", "id_ed25519", "credentials.json", "token.json",
    "secrets.json", "known_hosts",
})


@dataclass(frozen=True)
class ChatAttachment:
    path: Path = field(repr=False)
    kind: str
    size: int

    @property
    def label(self):
        return self.path.name


def _safe_path(value) -> Path:
    try:
        path = Path(value).expanduser().resolve(strict=True)
    except (OSError, RuntimeError, TypeError, ValueError) as exc:
        raise AttachmentError("The selected attachment is unavailable.") from exc
    if not path.is_file():
        raise AttachmentError("Select a file, not a folder.")
    parts = {part.lower() for part in path.parts}
    name = path.name.lower()
    if (parts & _PROTECTED_PARTS or name in _PROTECTED_NAMES or
            name.startswith(".env")):
        raise AttachmentError("Protected files cannot be attached.")
    return path


def classify(value) -> ChatAttachment:
    path = _safe_path(value)
    try:
        size = path.stat().st_size
    except OSError as exc:
        raise AttachmentError("The selected attachment cannot be read.") from exc
    suffix = path.suffix.lower()
    if suffix in AUDIO_EXTENSIONS:
        limit, kind = MAX_AUDIO_BYTES, AttachmentKind.AUDIO
    elif suffix in IMAGE_EXTENSIONS:
        limit, kind = MAX_IMAGE_BYTES, AttachmentKind.IMAGE
    else:
        raise AttachmentError("This file type is not supported in Chat.")
    if size > limit:
        raise AttachmentError("The selected attachment is too large.")
    return ChatAttachment(path, kind, size)


def media_part(attachment: ChatAttachment) -> dict:
    """Return one OpenAI-compatible multimodal content part.

    The returned dict contains base64 media only in memory. Callers must not
    persist it; it is intentionally unsuitable for conversation history.
    """
    if not isinstance(attachment, ChatAttachment):
        raise AttachmentError("The selected attachment is unavailable.")
    if attachment.kind not in (AttachmentKind.AUDIO, AttachmentKind.IMAGE):
        raise AttachmentError("Only image and audio files can be attached.")
    try:
        data = attachment.path.read_bytes()
    except OSError as exc:
        raise AttachmentError("The selected attachment cannot be read.") from exc
    limit = (MAX_IMAGE_BYTES if attachment.kind == AttachmentKind.IMAGE
             else MAX_AUDIO_BYTES)
    if len(data) != attachment.size or len(data) > limit:
        raise AttachmentError("The selected attachment changed or is too large.")
    encoded = base64.b64encode(data).decode("ascii")
    suffix = attachment.path.suffix.lower()
    if attachment.kind == AttachmentKind.IMAGE:
        mime = _IMAGE_MIME.get(suffix, "application/octet-stream")
        return {"type": "image_url", "image_url": {
            "url": f"data:{mime};base64,{encoded}",
        }}
    return {"type": "input_audio", "input_audio": {
        "data": encoded,
        "format": suffix.lstrip("."),
    }}
