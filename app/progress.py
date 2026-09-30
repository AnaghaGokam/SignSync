import json
from pathlib import Path
from datetime import date, timedelta

DEFAULT = {
    "xp": 0, "level": 1, "streak": 0, "last_active": None,
    "signs_learned": [], "quiz_correct": 0, "quiz_total": 0,
    "sentences_completed": 0, "missions_completed": 0, "badges": []
}

class ProgressStore:
    def __init__(self, path):
        self.path = Path(path)
        self.data = dict(DEFAULT)
        self.load()

    def load(self):
        if self.path.exists():
            try:
                loaded = json.loads(self.path.read_text(encoding="utf-8"))
                if isinstance(loaded, dict): self.data.update(loaded)
            except Exception:
                pass
        self.data["signs_learned"] = list(dict.fromkeys(self.data.get("signs_learned", [])))
        self.data["badges"] = list(dict.fromkeys(self.data.get("badges", [])))
        self._recompute_level()

    def save(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(self.data, indent=2), encoding="utf-8")

    def _recompute_level(self):
        self.data["level"] = max(1, int(self.data.get("xp", 0)) // 100 + 1)

    def touch_day(self):
        today = date.today()
        current = today.isoformat()
        last = self.data.get("last_active")
        if last != current:
            if last:
                try:
                    prev = date.fromisoformat(last)
                    self.data["streak"] = int(self.data.get("streak", 0)) + (1 if today - prev <= timedelta(days=1) else 0)
                    if today - prev > timedelta(days=1): self.data["streak"] = 1
                except Exception:
                    self.data["streak"] = max(1, int(self.data.get("streak", 0)))
            else:
                self.data["streak"] = 1
            self.data["last_active"] = current

    def add_xp(self, amount):
        self.data["xp"] = max(0, int(self.data.get("xp", 0)) + int(amount))
        self._recompute_level(); self.touch_day(); self.save()

    def mark_sign(self, word):
        word = str(word).upper().strip()
        if word and word not in self.data["signs_learned"]:
            self.data["signs_learned"].append(word)
            self.add_xp(5)
        else:
            self.touch_day(); self.save()

    def record_quiz(self, correct):
        self.data["quiz_total"] = int(self.data.get("quiz_total", 0)) + 1
        if correct:
            self.data["quiz_correct"] = int(self.data.get("quiz_correct", 0)) + 1
            self.data["xp"] = int(self.data.get("xp", 0)) + 20
            self._recompute_level()
        self.touch_day(); self.save()

    def quiz_accuracy_text(self):
        total = int(self.data.get("quiz_total", 0))
        if not total: return "—"
        return f"{(int(self.data.get('quiz_correct',0)) / total) * 100:.0f}%"

    def record_sentence(self):
        self.data["sentences_completed"] = int(self.data.get("sentences_completed", 0)) + 1
        self.add_xp(35)

    def record_mission(self):
        self.data["missions_completed"] = int(self.data.get("missions_completed", 0)) + 1
        self.add_xp(50)

    def add_badge(self, name):
        if name not in self.data["badges"]:
            self.data["badges"].append(name); self.save()
