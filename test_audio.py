"""Quick Windows audio pre-flight for the ISL Communication Assistant."""
from __future__ import annotations

print("ISL Audio Pre-flight")
print("=" * 40)

try:
    import pyttsx3
    print("[OK] pyttsx3 installed")
except Exception as exc:
    print(f"[FAIL] pyttsx3: {exc}")

try:
    import speech_recognition as sr
    print("[OK] SpeechRecognition installed")
    try:
        names = sr.Microphone.list_microphone_names()
        if names:
            print(f"[OK] Microphones detected: {len(names)}")
            for i, name in enumerate(names[:10]):
                print(f"  {i}: {name}")
        else:
            print("[WARN] No microphone devices reported")
    except Exception as exc:
        print(f"[FAIL] Microphone backend: {type(exc).__name__}: {exc}")
        print("       Install PyAudio in the active isl_env if needed.")
except Exception as exc:
    print(f"[FAIL] SpeechRecognition: {exc}")

print("\nIf packages are missing, run inside (isl_env):")
print("python -m pip install -U pyttsx3 SpeechRecognition PyAudio")
