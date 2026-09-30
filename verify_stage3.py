from pathlib import Path

ROOT = Path(__file__).resolve().parent
required = [
    ROOT / "main.py",
    ROOT / "app" / "ui.py",
    ROOT / "app" / "translator.py",
    ROOT / "app" / "sentence_assembly.py",
    ROOT / "app" / "progress.py",
    ROOT / "app" / "learning.py",
    ROOT / "app" / "gamification.py",
    ROOT / "app" / "air_touch.py",
    ROOT / "app" / "config.py",
]
missing = [str(p.relative_to(ROOT)) for p in required if not p.exists()]
if missing:
    raise SystemExit("Missing Stage 3 files: " + ", ".join(missing))
print("Stage 3 package structure: OK")
print("Recognition-core files are intentionally excluded: camera.py, speech_engine.py, hand_tracker.py, hand_features.py, model and task file.")
