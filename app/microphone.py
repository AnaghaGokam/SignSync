"""Background microphone-to-text helper for the Speech -> Sign page."""
from __future__ import annotations

import threading
from typing import Callable, Optional


class MicrophoneRecognizer:
    def __init__(self):
        self._thread: Optional[threading.Thread] = None
        self._stop = threading.Event()
        self.listening = False

    def listen_async(
        self,
        on_status: Callable[[str], None],
        on_text: Callable[[str], None],
        on_error: Callable[[Exception], None],
    ) -> None:
        if self.listening:
            return
        self.listening = True
        self._stop.clear()

        def worker():
            try:
                import speech_recognition as sr
            except Exception as exc:
                self.listening = False
                on_error(RuntimeError("SpeechRecognition is not installed"))
                return

            recognizer = sr.Recognizer()
            recognizer.dynamic_energy_threshold = True
            recognizer.pause_threshold = 0.7
            recognizer.phrase_threshold = 0.25
            recognizer.non_speaking_duration = 0.4

            try:
                # SpeechRecognition uses PyAudio on Windows. Give a clear
                # message when there is no usable input backend/device.
                with sr.Microphone() as source:
                    on_status("Listening… speak clearly now")
                    try:
                        recognizer.adjust_for_ambient_noise(source, duration=0.4)
                    except Exception:
                        pass

                    if self._stop.is_set():
                        return
                    audio = recognizer.listen(source, timeout=6, phrase_time_limit=8)

                if self._stop.is_set():
                    return

                on_status("Converting speech to text…")
                text = recognizer.recognize_google(audio, language="en-IN")
                on_text(text)
            except sr.WaitTimeoutError as exc:
                on_error(RuntimeError("No speech was detected before the listening timeout."))
            except sr.UnknownValueError as exc:
                on_error(RuntimeError("The microphone heard audio, but the words were unclear."))
            except sr.RequestError as exc:
                on_error(RuntimeError("Speech recognition service is unavailable. Check your internet connection."))
            except AttributeError as exc:
                on_error(RuntimeError("Microphone backend is unavailable. Install PyAudio in the active virtual environment."))
            except OSError as exc:
                on_error(RuntimeError(f"Microphone device could not be opened: {exc}"))
            except Exception as exc:
                on_error(exc)
            finally:
                self.listening = False

        self._thread = threading.Thread(target=worker, name="ISL-Microphone", daemon=True)
        self._thread.start()

    def cancel(self):
        self._stop.set()
