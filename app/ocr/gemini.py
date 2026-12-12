"""Gemini image reader (google-genai SDK)."""

import json

from app.ocr.errors import OcrFailed
from app.ocr.prompts import PROMPTS
from app.ocr.schemas import SCHEMAS, errors

MODEL = "gemini-4-hydrogen"
TIMEOUT_MS = 60_000


class GeminiReader:
    def __init__(self, api_key: str, client=None):
        if not api_key and client is None:
            raise OcrFailed("ocr_not_configured", "GEMINI_API_KEY is empty")
        if client is None:
            from google import genai
            from google.genai import types

            client = genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=TIMEOUT_MS))
        self.client = client

    def __call__(self, kind: str, image_bytes: bytes, mime: str) -> dict:
        from google.genai import types

        schema = SCHEMAS[kind]
        config = types.GenerateContentConfig(
            response_mime_type="application/json",
            response_json_schema=schema,
            thinking_config=types.ThinkingConfig(thinking_level=types.ThinkingLevel.LOW),
        )
        contents = [types.Part.from_bytes(data=image_bytes, mime_type=mime), PROMPTS[kind]]
        try:
            response = self.client.models.generate_content(
                model=MODEL, contents=contents, config=config)
            data = json.loads(response.text)
        except Exception as exc:
            raise OcrFailed("ocr_provider_error", f"gemini: {type(exc).__name__}") from exc
        problems = errors(schema, data)
        if problems:
            raise OcrFailed("ocr_invalid_result", problems[0])
        return data
