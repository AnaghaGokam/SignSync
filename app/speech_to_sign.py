from __future__ import annotations

import re
import urllib.parse
from pathlib import Path
from typing import Iterable

DEFAULT_VOCABULARY = [
    'ACCOUNT','AMBULANCE','BANK','BOOK','BUS','BUY','CALL','CLASS','DOCTOR',
    'FAMILY','FEEL','FINE','FIRE','FOOD','FRIEND','GO','GOOD','GOODBYE',
    'HELLO','HELP','HOME','HOSPITAL','HOW','I','LOOK','MEDICINE','MONEY',
    'MUCH','MY','NAME','NEED','NO','NOT','PAIN','PLEASE','POLICE','RESTROOM',
    'SCHOOL','SLEEP','SORRY','THANK','TICKET','TIME','TRAIN','UNDERSTAND',
    'WANT','WATER','WHAT','WHERE','YES','YOU'
]


def _normalise_tokens(text: str) -> list[str]:
    return [token.upper() for token in re.findall(r"[A-Za-z]+", text)]


class SpeechToSignEngine:
    """Turn spoken/typed English into trained ISL vocabulary references.

    This deliberately uses real learning references rather than a synthetic avatar.
    Tokens that are not part of the trained vocabulary are preserved as unmatched
    so the UI can explain what could not be mapped.
    """

    def __init__(self, vocabulary: Iterable[str] | None = None):
        self.vocabulary = {str(word).upper() for word in (vocabulary or DEFAULT_VOCABULARY)}

    def translate(self, text: str) -> dict:
        tokens = _normalise_tokens(text)
        matched: list[str] = []
        unmatched: list[str] = []
        for token in tokens:
            if token in self.vocabulary:
                matched.append(token)
            elif token not in unmatched:
                unmatched.append(token)
        return {
            'text': text.strip(),
            'tokens': tokens,
            'matched': matched,
            'unmatched': unmatched,
        }

    @staticmethod
    def youtube_url(word: str) -> str:
        query = urllib.parse.quote_plus(f"{word} Indian Sign Language ISL")
        return f"https://www.youtube.com/results?search_query={query}"
