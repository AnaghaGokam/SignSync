from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DATA_DIR = ROOT / "data"
MODELS_DIR = ROOT / "models"
ASSETS_DIR = ROOT / "assets"
SIGN_REFS_DIR = ROOT / "sign_refs"

PHRASES_PATH = DATA_DIR / "phrases.json"
MODEL_PATH = MODELS_DIR / "sign_model.joblib"
PROGRESS_PATH = DATA_DIR / "progress.json"

APP_NAME = "ISL Communication Assistant"
APP_VERSION = "4.0 • Aurora"

COLORS = {
    "bg": "#080D1A",
    "panel": "#10182B",
    "panel2": "#141F37",
    "card": "#192846",
    "card_alt": "#1D2E50",
    "text": "#F4F7FF",
    "muted": "#92A0C0",
    "cyan": "#63E6FF",
    "violet": "#8B7CFF",
    "mint": "#62E6A8",
    "gold": "#FFC857",
    "pink": "#FF73A7",
    "danger": "#FF667A",
    "border": "#293B61",
}

UI_FONT = "Segoe UI"
