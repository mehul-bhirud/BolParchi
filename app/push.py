"""Expo push client. Never raises: failures come back as error tickets."""

import httpx

PUSH_URL = "https://exp.host/--/api/v2/push/send"
BATCH_SIZE = 100
TIMEOUT_S = 15.0


def _failed(message: dict, reason: str) -> dict:
    return {"status": "error", "message": reason, "failed": True, "to": message.get("to")}


def _send_batch(batch: list, client) -> list:
    try:
        response = client.post(PUSH_URL, json=batch, timeout=TIMEOUT_S,
                               headers={"accept": "application/json"})
        body = response.json()
        data = body.get("data") if isinstance(body, dict) else None
        if response.status_code != 200 or not isinstance(data, list):
            raise ValueError(f"http {response.status_code}")
    except Exception as exc:
        return [_failed(m, type(exc).__name__ if not isinstance(exc, ValueError) else str(exc))
                for m in batch]
    tickets = []
    for index, message in enumerate(batch):
        ticket = dict(data[index]) if index < len(data) and isinstance(data[index], dict) else None
        if ticket is None:
            tickets.append(_failed(message, "missing ticket"))
            continue
        ticket["to"] = message.get("to")
        if (ticket.get("details") or {}).get("error") == "DeviceNotRegistered":
            ticket["dead_token"] = True
        tickets.append(ticket)
    return tickets


def send(messages: list, client=None) -> list:
    """Send `{to, title, body, data}` messages (plus optional Expo fields such as priority) in batches of 100; return one ticket per message."""
    owned = client is None
    client = client or httpx.Client(timeout=TIMEOUT_S)
    tickets = []
    try:
        for start in range(0, len(messages), BATCH_SIZE):
            tickets.extend(_send_batch(messages[start:start + BATCH_SIZE], client))
    finally:
        if owned:
            client.close()
    return tickets
