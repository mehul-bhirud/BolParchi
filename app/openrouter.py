"""One OpenRouter chat-completions call, shared by the image reader and the agent."""

import httpx

DEFAULT_BASE_URL = "https://openrouter.ai/api/v1"
TIMEOUT_S = 60.0


class OpenRouterError(Exception):
    """The call failed, or the reply carried an error or no choice."""


def chat(api_key: str, base_url: str, payload: dict, client: httpx.Client | None = None,
         timeout: float = TIMEOUT_S) -> dict:
    """POST to /chat/completions and return the first choice's message dict plus its finish_reason."""
    url = (base_url or DEFAULT_BASE_URL).rstrip("/") + "/chat/completions"
    headers = {"Authorization": f"Bearer {api_key}"}
    try:
        if client is None:
            with httpx.Client(timeout=timeout) as owned:
                response = owned.post(url, json=payload, headers=headers)
        else:
            response = client.post(url, json=payload, headers=headers, timeout=timeout)
        body = response.json()
    except Exception as exc:
        raise OpenRouterError(type(exc).__name__) from exc
    if response.status_code != 200:
        raise OpenRouterError(f"http {response.status_code}")
    choices = body.get("choices") if isinstance(body, dict) else None
    # Errors during generation arrive in a 200 body, at the top level or on the choice.
    if not choices or body.get("error") or choices[0].get("error"):
        raise OpenRouterError("error in reply")
    message = choices[0].get("message")
    if not isinstance(message, dict):
        raise OpenRouterError("no message")
    return {**message, "finish_reason": choices[0].get("finish_reason")}
