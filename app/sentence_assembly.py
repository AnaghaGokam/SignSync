import json
import os


class SentenceAssembler:
    """
    Uses the project's existing data/phrases.json template definitions.

    Every accepted sign is kept in a raw word buffer. When a configured
    sequence appears at the end of that buffer, the natural sentence is
    returned without forcing the user to repeat a sign.
    """

    def __init__(self, phrases_path=None, buffer_size=8):
        root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        self.phrases_path = phrases_path or os.path.join(root, "data", "phrases.json")
        self.buffer_size = buffer_size
        self.templates = []
        self.emergency = {}
        self.buffer = []
        self.reload()

    def reload(self):
        if not os.path.exists(self.phrases_path):
            raise FileNotFoundError(
                f"phrases.json not found: {self.phrases_path}"
            )
        with open(self.phrases_path, "r", encoding="utf-8") as f:
            data = json.load(f)
        self.templates = data.get("templates", [])
        self.emergency = {
            str(k).upper(): str(v)
            for k, v in data.get("emergency", {}).items()
        }
        self.buffer = []

    def reset(self):
        self.buffer.clear()

    def raw_text(self):
        return " ".join(self.buffer)

    def add_sign(self, sign):
        sign = str(sign).strip().upper()
        if not sign:
            return {
                "word": None,
                "sentence": None,
                "raw": self.raw_text(),
                "emergency": False,
            }

        # Emergency signs bypass normal sentence waiting.
        if sign in self.emergency:
            self.buffer = [sign]
            return {
                "word": sign,
                "sentence": self.emergency[sign],
                "raw": self.raw_text(),
                "emergency": True,
            }

        self.buffer.append(sign)
        if len(self.buffer) > self.buffer_size:
            del self.buffer[:-self.buffer_size]

        best = None
        best_len = 0
        for template in self.templates:
            sequence = [str(x).upper() for x in template.get("sequence", [])]
            if not sequence or len(sequence) > len(self.buffer):
                continue
            if self.buffer[-len(sequence):] == sequence and len(sequence) > best_len:
                best = template.get("sentence")
                best_len = len(sequence)

        return {
            "word": sign,
            "sentence": best,
            "raw": self.raw_text(),
            "emergency": False,
        }
