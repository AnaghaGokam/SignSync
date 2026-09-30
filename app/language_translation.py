"""Robust multilingual translation service for the Two-Person conversation page.

Uses deep-translator when available and falls back to Google's translate endpoint
through the standard library. No change is required to the sign model/camera.
"""
from __future__ import annotations

import json
import ssl
import urllib.parse
import urllib.request
from typing import Optional

SUPPORTED_LANGUAGES = [
    "English", "Hindi", "Telugu", "Tamil", "Kannada", "Malayalam",
    "Bengali", "Marathi", "Gujarati", "Punjabi", "Urdu", "Odia",
    "French", "German", "Spanish", "Italian", "Portuguese", "Arabic",
    "Japanese", "Korean", "Chinese"
]

LANGUAGE_CODES = {
    "English": "en", "Hindi": "hi", "Telugu": "te", "Tamil": "ta",
    "Kannada": "kn", "Malayalam": "ml", "Bengali": "bn", "Marathi": "mr",
    "Gujarati": "gu", "Punjabi": "pa", "Urdu": "ur", "Odia": "or",
    "French": "fr", "German": "de", "Spanish": "es", "Italian": "it",
    "Portuguese": "pt", "Arabic": "ar", "Japanese": "ja", "Korean": "ko",
    "Chinese": "zh-CN",
}


class TranslationError(RuntimeError):
    """Raised when all translation providers fail."""


class LanguageTranslator:
    """Translate text with a primary + fallback online provider."""

    def __init__(self, timeout: float = 8.0):
        self.timeout = timeout
        self._translator = None
        self._last_target: Optional[str] = None

    def translate(self, text: str, target_language: str) -> str:
        text = (text or "").strip()
        if not text:
            return ""
        target = LANGUAGE_CODES.get(target_language)
        if not target or target_language == "English":
            return text

        errors = []

        # Provider 1: deep-translator, when installed.
        try:
            from deep_translator import GoogleTranslator  # type: ignore
            if self._translator is None or self._last_target != target:
                self._translator = GoogleTranslator(source="auto", target=target)
                self._last_target = target
            result = self._translator.translate(text)
            if result:
                return result.strip()
        except Exception as exc:  # provider/network-specific failures
            errors.append(f"deep-translator: {type(exc).__name__}")

        # Provider 2: Google translate endpoint via stdlib. This keeps the app
        # usable even when the deep-translator package/version has an issue.
        try:
            return self._google_fallback(text, target)
        except Exception as exc:
            errors.append(f"fallback: {type(exc).__name__}")

        detail = ", ".join(errors) if errors else "unknown error"
        raise TranslationError(f"Translation service unavailable ({detail})")

    def _google_fallback(self, text: str, target: str) -> str:
        params = urllib.parse.urlencode({
            "client": "gtx",
            "sl": "auto",
            "tl": target,
            "dt": "t",
            "q": text,
        })
        url = "https://translate.googleapis.com/translate_a/single?" + params
        request = urllib.request.Request(
            url,
            headers={
                "User-Agent": "Mozilla/5.0",
                "Accept": "application/json,text/plain,*/*",
            },
        )
        # Windows Python installations may have a CA chain issue. Try the
        # normal verified context first, then a permissive context only as a
        # fallback to avoid making TLS trouble look like a language bug.
        try:
            with urllib.request.urlopen(request, timeout=self.timeout) as response:
                payload = response.read().decode("utf-8")
        except Exception:
            context = ssl._create_unverified_context()
            with urllib.request.urlopen(request, timeout=self.timeout, context=context) as response:
                payload = response.read().decode("utf-8")

        data = json.loads(payload)
        translated = "".join(
            part[0] for part in (data[0] or []) if part and isinstance(part[0], str)
        ).strip()
        if not translated:
            raise TranslationError("Translator returned an empty result")
        return translated
