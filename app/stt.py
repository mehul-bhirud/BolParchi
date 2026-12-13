"""Speech to text with Sarvam saaras:v4. Callers fall back to the device transcript on SttFailed."""

import io
import json
import wave

import httpx

STT_URL = "https://api.sarvam.ai/speech-to-text"
MODEL = "saaras:v4"
MODE = "codemix"
MAX_KEYTERMS = 50
MAX_KEYTERM_CHARS = 64
MAX_PIECE_S = 29
TIMEOUT_S = 30.0
LANGUAGE_CODES = {"hi": "hi-IN", "mr": "mr-IN", "bn": "bn-IN", "en": "en-IN"}


class SttFailed(Exception):
    """The audio could not be transcribed; use the device transcript instead."""


def clean_keyterms(keyterms) -> list:
    """Distinct terms in the given order, skipping any over the length limit, at most 50."""
    seen, out = set(), []
    for term in keyterms or []:
        term = (term or "").strip()
        if term and len(term) <= MAX_KEYTERM_CHARS and term not in seen:
            seen.add(term)
            out.append(term)
    return out[:MAX_KEYTERMS]


def split_wav(wav_bytes: bytes, max_seconds: int = MAX_PIECE_S) -> list:
    """Cut a WAV into consecutive WAV files of at most `max_seconds` each."""
    try:
        with wave.open(io.BytesIO(wav_bytes), "rb") as source:
            params = source.getparams()
            per_piece = max(1, int(params.framerate * max_seconds))
            pieces = []
            while True:
                frames = source.readframes(per_piece)
                if not frames:
                    break
                out = io.BytesIO()
                with wave.open(out, "wb") as piece:
                    piece.setparams(params)
                    piece.writeframes(frames)
                pieces.append(out.getvalue())
    except (wave.Error, EOFError) as exc:
        raise SttFailed("not a readable WAV file") from exc
    if not pieces:
        raise SttFailed("empty audio")
    return pieces


def transcribe(settings, wav_bytes: bytes, language: str, keyterms, client=None) -> str:
    """Return the transcript of a WAV, sending pieces of at most 29 seconds in order."""
    return transcribe_detect(settings, wav_bytes, language, keyterms, client=client, detect=False)[0]


def transcribe_detect(settings, wav_bytes: bytes, language: str, keyterms, client=None,
                      detect: bool = True) -> tuple:
    """Return (transcript, detected BCP-47 code, probability); detect asks Sarvam to find the language."""
    if not settings.sarvam_api_key:
        raise SttFailed("SARVAM_API_KEY is empty")
    pieces = split_wav(wav_bytes)
    form = {"model": MODEL, "mode": MODE}
    if detect:
        form["language_code"] = "unknown"
    elif language in LANGUAGE_CODES:
        form["language_code"] = LANGUAGE_CODES[language]
    terms = clean_keyterms(keyterms)
    if terms:
        form["keyterms"] = json.dumps(terms, ensure_ascii=False)
    headers = {"api-subscription-key": settings.sarvam_api_key}
    owned = client is None
    client = client or httpx.Client(timeout=TIMEOUT_S)
    texts, code, probability = [], None, None
    try:
        for piece in pieces:
            try:
                response = client.post(STT_URL, data=form, headers=headers, timeout=TIMEOUT_S,
                                       files={"file": ("audio.wav", piece, "audio/wav")})
                body = response.json()
            except Exception as exc:
                raise SttFailed(type(exc).__name__) from exc
            if response.status_code != 200 or not isinstance(body, dict) \
                    or not isinstance(body.get("transcript"), str):
                raise SttFailed(f"http {response.status_code}")
            texts.append(body["transcript"].strip())
            if code is None and isinstance(body.get("language_code"), str):
                code, probability = body["language_code"], body.get("language_probability")
    finally:
        if owned:
            client.close()
    return " ".join(t for t in texts if t), code, probability
