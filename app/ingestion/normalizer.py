from __future__ import annotations

from typing import Any


def extract_text_content(message_payload: dict[str, Any]) -> str:
    if "text" in message_payload and isinstance(message_payload["text"], str):
        return message_payload["text"]
    if "caption" in message_payload and isinstance(message_payload["caption"], str):
        return message_payload["caption"]
    if "document" in message_payload:
        name = message_payload["document"].get("file_name", "unknown")
        return f"[document: {name}]"
    if "photo" in message_payload:
        return "[photo]"
    if "voice" in message_payload:
        return "[voice message]"
    return ""
