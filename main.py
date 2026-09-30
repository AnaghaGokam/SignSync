import sys
import tkinter as tk
from pathlib import Path

ROOT = Path(__file__).resolve().parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from app.config import APP_NAME, MODEL_PATH, PHRASES_PATH
from app.ui import launch
from app.camera import SignRecognitionCamera
from app.speech_engine import SpeechEngine
from app.translator import TranslatorEngine
from hand_tracker import HandTracker


def build_components():
    """Build the existing recognition core without changing its files."""
    tracker = HandTracker(
        num_hands=2,
        min_detection_confidence=0.6,
        min_tracking_confidence=0.6,
    )

    try:
        # Current camera.py expects the already-created tracker.
        camera = SignRecognitionCamera(tracker=tracker, model_path=MODEL_PATH)
    except TypeError:
        # Compatibility with a camera.py that uses positional tracker input.
        camera = SignRecognitionCamera(tracker, model_path=MODEL_PATH)

    speech = SpeechEngine()
    translator = TranslatorEngine(
        camera_pipeline=camera,
        speech_engine=speech,
        phrases_path=PHRASES_PATH,
    )
    return tracker, camera, speech, translator


def safe_close(obj):
    for method_name in ("stop", "close"):
        method = getattr(obj, method_name, None)
        if callable(method):
            try:
                method()
            except Exception:
                pass
            return


def shutdown(root, tracker, camera, speech):
    safe_close(camera)
    safe_close(tracker)
    safe_close(speech)
    try:
        root.destroy()
    except Exception:
        pass


def show_startup_error(root, exc):
    root.deiconify()
    root.title(APP_NAME)
    root.geometry("780x390")
    tk.Label(
        root,
        text="ISL Communication Assistant",
        font=("Segoe UI", 22, "bold"),
        pady=24,
    ).pack()
    tk.Label(
        root,
        text=(
            "The interface started, but the live recognition pipeline could not be initialized.\n\n"
            f"Error: {type(exc).__name__}: {exc}\n\n"
            "Make sure your existing hand_tracker.py, app/camera.py,\n"
            "app/speech_engine.py, models/sign_model.joblib and hand_landmarker.task are present."
        ),
        justify="center",
        font=("Segoe UI", 11),
        padx=30,
        pady=10,
    ).pack()
    tk.Button(root, text="Close", command=root.destroy, padx=24, pady=8).pack(pady=16)


def main():
    root = tk.Tk()
    root.withdraw()

    tracker = camera = speech = translator = None
    try:
        tracker, camera, speech, translator = build_components()
    except Exception as exc:
        if speech is not None:
            safe_close(speech)
        if camera is not None:
            safe_close(camera)
        if tracker is not None:
            safe_close(tracker)
        show_startup_error(root, exc)
        root.mainloop()
        return

    root.deiconify()
    try:
        launch(root, translator=translator, speech_engine=speech)
        root.protocol("WM_DELETE_WINDOW", lambda: shutdown(root, tracker, camera, speech))
        root.mainloop()
    finally:
        # Also clean up if mainloop exits unexpectedly.
        safe_close(camera)
        safe_close(tracker)
        safe_close(speech)


if __name__ == "__main__":
    main()
