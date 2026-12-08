from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from enum import Enum
from pathlib import Path
from typing import Any

ProgressCallback = Callable[[str, str], Awaitable[None]]


class AttachmentKind(str, Enum):
    """Supported attachment categories across chat channels."""

    IMAGE = "image"
    FILE = "file"
    AUDIO = "audio"
    VIDEO = "video"


@dataclass(frozen=True)
class Attachment:
    """Local file attachment received from or sent to a chat platform."""

    kind: AttachmentKind
    path: Path
    filename: str
    mime_type: str = "application/octet-stream"


@dataclass(frozen=True)
class IncomingMessage:
    """Platform-agnostic incoming message with optional text and attachments."""

    platform: str
    chat_id: str
    user_id: str
    text: str = ""
    attachments: tuple[Attachment, ...] = ()
    raw: Any = None
