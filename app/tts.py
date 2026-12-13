"""Hosted Indian voices (Sarvam Bulbul) with a per-line cache.

Only sentences rebuilt on the server from a stored card are ever sent; the client never supplies text.
Each line is cached by a hash of model, speaker, pace, language and text, so a line such as
"खाली पेट।" is paid for once across every card. Without a key, nothing here runs.
"""

import base64
import hashlib
import threading
from datetime import datetime, timezone

import httpx

SARVAM_URL = "https://api.sarvam.ai/text-to-speech"
MODEL = "bulbul:v3"
LANGUAGE_CODES = {"hi": "hi-IN", "mr": "mr-IN", "bn": "bn-IN", "en": "en-IN"}


class SarvamClient:
    """Calls Sarvam text-to-speech and returns MP3 bytes."""

    def __init__(self, api_key: str, timeout: float = 15.0, client: httpx.Client | None = None):
        self.api_key, self.timeout, self.client = api_key, timeout, client

    def synthesize(self, text: str, language: str, speaker: str, pace: float) -> bytes:
        body = {
            "text": text, "language_code": language, "model": MODEL, "speaker": speaker,
            "pace": pace, "enable_preprocessing": True, "output_audio_codec": "mp3",
            "speech_sample_rate": 24000,
        }
        headers = {"api-subscription-key": self.api_key}
        if self.client is None:
            with httpx.Client() as owned:
                response = owned.post(SARVAM_URL, json=body, headers=headers, timeout=self.timeout)
        else:
            response = self.client.post(SARVAM_URL, json=body, headers=headers, timeout=self.timeout)
        response.raise_for_status()
        payload = response.json()
        return base64.b64decode(payload["audios"][0])


class VoiceUnavailable(Exception):
    """No audio right now: the caller falls back to the phone's own voice."""


class Voice:
    def __init__(self, settings, store, client=None, http=None):
        self.settings, self.store = settings, store
        self.client = client or (SarvamClient(settings.sarvam_api_key, client=http)
                                 if settings.hosted_tts else None)
        self._lock = threading.Lock()

    def key(self, language: str, text: str) -> str:
        s = self.settings
        raw = "|".join([MODEL, s.tts_speaker, f"{s.tts_pace:.2f}", language, text])
        return hashlib.sha256(raw.encode("utf-8")).hexdigest()

    def audio(self, language: str, text: str) -> bytes:
        if self.client is None:
            raise VoiceUnavailable("key not set")
        key = self.key(language, text)
        cached = self.store.tts_get(key)
        if cached is not None:
            return cached
        with self._lock:
            return self._make(key, language, text)

    def _make(self, key: str, language: str, text: str) -> bytes:
        cached = self.store.tts_get(key)   # another request may have made it while we waited
        if cached is not None:
            return cached
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        if self.store.tts_chars_since(today) + len(text) > self.settings.tts_daily_chars:
            raise VoiceUnavailable("daily limit reached")
        try:
            audio = self.client.synthesize(text, LANGUAGE_CODES[language], self.settings.tts_speaker,
                                           self.settings.tts_pace)
        except Exception as exc:   # network, quota or provider error: fall back, never crash
            raise VoiceUnavailable("provider error") from exc
        self.store.tts_put(key, audio, len(text))
        return audio
