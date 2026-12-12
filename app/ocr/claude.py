"""Claude image reader (anthropic SDK, structured output)."""

import base64
import json

from app.ocr.errors import OcrFailed
from app.ocr.prompts import PROMPTS
from app.ocr.schemas import SCHEMAS, errors

MODEL = "claude-opus-5-5"
TIMEOUT_S = 60.0
MAX_TOKENS = 2048


class ClaudeReader:
    def __init__(self, api_key: str, client=None):
        if not api_key and client is None:
            raise OcrFailed("ocr_not_configured", "ANTHROPIC_API_KEY is empty")
        if client is None:
            import anthropic

            client = anthropic.Anthropic(api_key=api_key)
        self.client = client

    def __call__(self, kind: str, image_bytes: bytes, mime: str) -> dict:
        schema = SCHEMAS[kind]
        image = {
            "type": "image",
            "source": {"type": "base64", "media_type": mime,
                       "data": base64.standard_b64encode(image_bytes).decode("ascii")},
        }
        try:
            response = self.client.messages.create(
                model=MODEL,
                max_tokens=MAX_TOKENS,
                messages=[{"role": "user", "content": [image, {"type": "text", "text": PROMPTS[kind]}]}],
                output_config={"format": {"type": "json_schema", "schema": schema}},
                timeout=TIMEOUT_S,
            )
            text = "".join(b.text for b in response.content if b.type == "text")
            data = json.loads(text)
        except Exception as exc:
            raise OcrFailed("ocr_provider_error", f"claude: {type(exc).__name__}") from exc
        problems = errors(schema, data)
        if problems:
            raise OcrFailed("ocr_invalid_result", problems[0])
        return data
