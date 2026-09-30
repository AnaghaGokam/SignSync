"""Robust Windows TTS queue for the ISL Communication Assistant.

The primary path keeps one Windows SAPI SpeechSynthesizer process alive and
feeds it utterances through stdin. This avoids the common pyttsx3/SAPI issue
where the first utterance works and later utterances stop.

A pyttsx3 fallback is included for systems where PowerShell/.NET Speech is not
available.
"""
from __future__ import annotations

import queue
import shutil
import subprocess
import threading
from typing import Optional


_SENTINEL = object()


class SpeechEngine:
    def __init__(self, rate: int = 165, volume: float = 1.0):
        self.rate = int(rate)
        self.volume = max(0.0, min(1.0, float(volume)))
        self._queue: queue.Queue[object] = queue.Queue()
        self._stop = threading.Event()
        self._ready = threading.Event()
        self._error: Optional[Exception] = None
        self._lock = threading.Lock()
        self._ps = None
        self._thread = threading.Thread(
            target=self._worker,
            name="ISL-TTS",
            daemon=True,
        )
        self._thread.start()

    @property
    def ready(self) -> bool:
        return self._ready.is_set() and self._error is None

    @property
    def error(self) -> Optional[Exception]:
        return self._error

    def speak(self, text: str) -> bool:
        text = str(text or "").strip()
        if not text or self._stop.is_set():
            return False
        try:
            self._queue.put_nowait(text)
            return True
        except Exception:
            return False

    def stop(self) -> None:
        if self._stop.is_set():
            return
        self._stop.set()
        try:
            self._queue.put_nowait(_SENTINEL)
        except Exception:
            pass
        self._close_powershell()
        if self._thread.is_alive():
            self._thread.join(timeout=3.0)

    def _worker(self) -> None:
        # Prefer a persistent Windows SAPI process. It is much more reliable
        # for sequential speech than repeatedly invoking pyttsx3.runAndWait().
        try:
            self._start_persistent_sapi()
            self._ready.set()
            self._run_sapi_queue()
            return
        except Exception as exc:
            self._error = exc
            self._close_powershell()

        # Fallback: one dedicated pyttsx3 engine, still serialized on this
        # single worker thread.
        try:
            self._run_pyttsx3_queue()
        except Exception as exc:
            self._error = exc
            self._ready.set()

    def _start_persistent_sapi(self) -> None:
        ps = shutil.which("powershell.exe") or shutil.which("powershell")
        if not ps:
            raise RuntimeError("Windows PowerShell was not found")

        rate = max(-10, min(10, int(round((self.rate - 175) / 12.0))))
        volume = int(round(self.volume * 100))

        # Keep ONE SpeechSynthesizer alive. Every input line is spoken in order.
        script = (
            "Add-Type -AssemblyName System.Speech; "
            "$s=New-Object System.Speech.Synthesis.SpeechSynthesizer; "
            f"$s.Rate={rate}; $s.Volume={volume}; "
            "while($true){$line=[Console]::ReadLine(); "
            "if($null -eq $line){break}; "
            "if($line -eq '__ISL_STOP__'){break}; "
            "if($line.Length -gt 0){$s.Speak($line)}}; "
            "$s.Dispose()"
        )

        self._ps = subprocess.Popen(
            [ps, "-NoProfile", "-NonInteractive", "-Command", script],
            stdin=subprocess.PIPE,
            stdout=subprocess.DEVNULL,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            bufsize=1,
        )

        if self._ps.stdin is None:
            raise RuntimeError("Unable to open Windows speech input pipe")

        # Give PowerShell a moment to initialize SAPI and surface immediate
        # startup failures instead of treating a dead process as ready.
        try:
            self._ps.wait(timeout=0.15)
        except subprocess.TimeoutExpired:
            return

        err = ""
        if self._ps.stderr is not None:
            try:
                err = self._ps.stderr.read().strip()
            except Exception:
                pass
        raise RuntimeError(err or "Windows SAPI speech process exited during startup")

    def _run_sapi_queue(self) -> None:
        while not self._stop.is_set():
            try:
                item = self._queue.get(timeout=0.25)
            except queue.Empty:
                self._check_sapi_alive()
                continue

            if item is _SENTINEL:
                break
            text = str(item).strip()
            if not text:
                continue

            try:
                self._send_sapi(text)
                self._error = None
            except Exception as exc:
                self._error = exc
                # One restart attempt. The same queue remains intact.
                try:
                    self._restart_sapi()
                    self._send_sapi(text)
                    self._error = None
                except Exception as retry_exc:
                    self._error = retry_exc

    def _send_sapi(self, text: str) -> None:
        proc = self._ps
        if proc is None or proc.poll() is not None or proc.stdin is None:
            raise RuntimeError("Windows speech process is not running")
        safe = text.replace("\r", " ").replace("\n", " ").strip()
        proc.stdin.write(safe + "\n")
        proc.stdin.flush()

    def _check_sapi_alive(self) -> None:
        proc = self._ps
        if proc is None:
            raise RuntimeError("Windows speech process is not running")
        if proc.poll() is not None:
            raise RuntimeError("Windows speech process stopped")

    def _restart_sapi(self) -> None:
        self._close_powershell()
        self._start_persistent_sapi()

    def _close_powershell(self) -> None:
        with self._lock:
            proc = self._ps
            self._ps = None
        if proc is None:
            return
        try:
            if proc.stdin is not None:
                try:
                    proc.stdin.write("__ISL_STOP__\n")
                    proc.stdin.flush()
                except Exception:
                    pass
                try:
                    proc.stdin.close()
                except Exception:
                    pass
            proc.wait(timeout=1.0)
        except Exception:
            try:
                proc.terminate()
                proc.wait(timeout=1.0)
            except Exception:
                pass

    def _run_pyttsx3_queue(self) -> None:
        import pyttsx3

        try:
            import pythoncom  # type: ignore
            pythoncom.CoInitialize()
        except Exception:
            pythoncom = None

        engine = None
        try:
            try:
                engine = pyttsx3.init(driverName="sapi5")
            except Exception:
                engine = pyttsx3.init()
            engine.setProperty("rate", self.rate)
            engine.setProperty("volume", self.volume)
            self._ready.set()

            while not self._stop.is_set():
                try:
                    item = self._queue.get(timeout=0.25)
                except queue.Empty:
                    continue
                if item is _SENTINEL:
                    break
                text = str(item).strip()
                if not text:
                    continue

                try:
                    engine.say(text)
                    engine.runAndWait()
                    self._error = None
                except Exception:
                    # Recreate on every failure and retry once.
                    try:
                        engine.stop()
                    except Exception:
                        pass
                    try:
                        engine = pyttsx3.init(driverName="sapi5")
                    except Exception:
                        engine = pyttsx3.init()
                    engine.setProperty("rate", self.rate)
                    engine.setProperty("volume", self.volume)
                    engine.say(text)
                    engine.runAndWait()
                    self._error = None
        finally:
            try:
                if engine is not None:
                    engine.stop()
            except Exception:
                pass
            if pythoncom is not None:
                try:
                    pythoncom.CoUninitialize()
                except Exception:
                    pass
