"""Image reader that calls a vision model through OpenRouter."""

import base64
import json

from app import openrouter
from app.ocr.errors import OcrFailed
from app.ocr.prompts import PROMPTS
from app.ocr.schemas import SCHEMAS, errors

DEFAULT_MODEL = "google/gemini-4-hydrogen"


class OpenRouterReader:
    def __init__(self, api_key: str, model: str = DEFAULT_MODEL,
                 base_url: str = openrouter.DEFAULT_BASE_URL, client=None):
        if not api_key:
            raise OcrFailed("ocr_not_configured", "OPENROUTER_API_KEY is empty")
        self.api_key, self.base_url, self.client = api_key, base_url, client
        self.model = model or DEFAULT_MODEL

    def __call__(self, kind: str, image_bytes: bytes, mime: str) -> dict:
        schema = SCHEMAS[kind]
        data_url = f"data:{mime};base64,{base64.b64encode(image_bytes).decode('ascii')}"
        payload = {
            "model": self.model,
            "messages": [{"role": "user", "content": [
                {"type": "text", "text": PROMPTS[kind]},
                {"type": "image_url", "image_url": {"url": data_url}},
            ]}],
            "response_format": {"type": "json_schema",
                                "json_schema": {"name": kind, "strict": True, "schema": schema}},
            "provider": {"require_parameters": True},
        }
        try:
            message = openrouter.chat(self.api_key, self.base_url, payload, client=self.client)
            data = json.loads(message.get("content") or "")
        except Exception as exc:
            raise OcrFailed("ocr_provider_error", f"openrouter: {type(exc).__name__}") from exc
        problems = errors(schema, data)
        if problems:
            raise OcrFailed("ocr_invalid_result", problems[0])
        return data
