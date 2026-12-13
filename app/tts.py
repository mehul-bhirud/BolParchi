"""Hosted Indian voices (Sarvam Bulbul) with a per-line cache.

Only sentences rebuilt on the server from a stored card are ever sent; the client never supplies text.
Each line is cached by a hash of model, speaker, pace, language and text, so a line such as
"खाली पेट।" is paid for once across every card. Without a key, nothing here runs.
"""

import base64
import hashlib
import threading
from concurrent.futures import Future, ThreadPoolExecutor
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
        self._guard = threading.Lock()   # protects the in-flight map and the reserved count
        self._inflight: dict[str, Future] = {}
        self._reserved = 0               # characters promised to syntheses still running
        self._pool = ThreadPoolExecutor(max_workers=3, thread_name_prefix="tts")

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
        return self._future(key, language, text).result()

    def prewarm(self, language: str, text: str) -> None:
        """Start synthesis in the background and return at once; a cached or running line is left alone."""
        if self.client is None or self.store.tts_get(self.key(language, text)) is not None:
            return
        self._future(self.key(language, text), language, text)

    def close(self) -> None:
        """Stop the pre-warm workers at shutdown; queued lines are dropped, running ones finish."""
        self._pool.shutdown(wait=False, cancel_futures=True)

    def _future(self, key: str, language: str, text: str) -> Future:
        """The running synthesis for this key, started if there is none."""
        with self._guard:
            future = self._inflight.get(key)
            if future is None:
                future = self._pool.submit(self._run, key, language, text)
                self._inflight[key] = future
            return future

    def _run(self, key: str, language: str, text: str) -> bytes:
        try:
            return self._make(key, language, text)
        finally:
            with self._guard:
                self._inflight.pop(key, None)

    def _reserve(self, size: int) -> None:
        """Check the daily cap and claim the characters in one short step, so parallel misses cannot overshoot."""
        today = datetime.now(timezone.utc).strftime("%Y-%m-%d")
        with self._guard:
            if self.store.tts_chars_since(today) + self._reserved + size > self.settings.tts_daily_chars:
                raise VoiceUnavailable("daily limit reached")
            self._reserved += size

    def _make(self, key: str, language: str, text: str) -> bytes:
        cached = self.store.tts_get(key)
        if cached is not None:
            return cached
        self._reserve(len(text))
        try:
            try:
                audio = self.client.synthesize(text, LANGUAGE_CODES[language], self.settings.tts_speaker,
                                               self.settings.tts_pace)
            except Exception as exc:   # network, quota or provider error: fall back, never crash
                raise VoiceUnavailable("provider error") from exc
            self.store.tts_put(key, audio, len(text))
            return audio
        finally:
            with self._guard:
                self._reserved -= len(text)
