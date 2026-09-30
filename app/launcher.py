"""Startup diagnostics used by the Stage 3 launcher."""
from pathlib import Path


def check_required_paths(root: Path):
    checks = {
        "model": root / "models" / "sign_model.joblib",
        "hand_landmarker": root / "hand_landmarker.task",
        "phrases": root / "data" / "phrases.json",
        "hand_features": root / "hand_features.py",
        "hand_tracker": root / "hand_tracker.py",
        "camera": root / "app" / "camera.py",
        "speech_engine": root / "app" / "speech_engine.py",
        "translator": root / "app" / "translator.py",
    }
    return {name: path.exists() for name, path in checks.items()}
