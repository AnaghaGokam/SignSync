import json
from pathlib import Path
from urllib.parse import quote_plus

class SignCatalog:
    def __init__(self, phrases_path):
        self.words=[]; self.templates=[]; self._load(phrases_path)
    def _load(self, path):
        try: data=json.loads(Path(path).read_text(encoding='utf-8'))
        except Exception: data={}
        words=set()
        for item in data.get('templates',[]):
            for token in item.get('sequence',[]): words.add(str(token).upper())
        for token in data.get('emergency',{}).keys(): words.add(str(token).upper())
        self.templates=data.get('templates',[]); self.words=sorted(words)
    @staticmethod
    def youtube_search(word):
        return 'https://www.youtube.com/results?search_query=' + quote_plus(f'Indian Sign Language {word} sign')
    def contains(self, word): return str(word).upper() in set(self.words)
