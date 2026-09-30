from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime

@dataclass
class ConversationMessage:
    speaker: str
    text: str
    kind: str
    created_at: str
    translation: str = ""
    translation_language: str = ""

class ConversationSession:
    """In-memory two-person conversation model with optional translations."""
    def __init__(self):
        self.messages: list[ConversationMessage] = []

    def add(self, speaker: str, text: str, kind: str = 'text') -> ConversationMessage | None:
        text = (text or '').strip()
        if not text:
            return None
        message = ConversationMessage(
            speaker=speaker,
            text=text,
            kind=kind,
            created_at=datetime.now().strftime('%H:%M:%S'),
        )
        self.messages.append(message)
        return message

    def clear(self):
        self.messages.clear()

    def transcript(self) -> str:
        lines = []
        for m in self.messages:
            lines.append(f"[{m.created_at}] {m.speaker}: {m.text}")
            if m.translation:
                lines.append(f"  -> {m.translation_language}: {m.translation}")
        return '\n'.join(lines)
