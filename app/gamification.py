from datetime import date

class ChallengeEngine:
    DAILY = [
        ("Vocabulary Sprint", "Learn 3 new signs in the Learning Lab.", 25),
        ("Phrase Builder", "Complete one natural sentence in Sign → Speech.", 40),
        ("Quick Quiz", "Answer one vocabulary quiz question.", 30),
        ("Practice Streak", "Recognize 5 accepted signs in a session.", 50),
    ]
    def __init__(self, progress):
        self.progress=progress
        self.current=self._day_index()
    def _day_index(self): return date.today().toordinal() % len(self.DAILY)
    def current_challenge(self): return self.DAILY[self.current]
    def complete_current(self):
        name, _desc, xp=self.current_challenge()
        self.progress.add_xp(xp); self.progress.add_badge(name)
        return name, xp
