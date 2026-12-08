from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class IncomingMessage:
    """Platform-agnostic incoming text message."""

    platform: str
    chat_id: str
    user_id: str
    text: str
    raw: Any = None
