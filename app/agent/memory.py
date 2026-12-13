"""Short conversation memory: what the caller said and what the system spoke, nothing else."""
from datetime import datetime

MAX_TURNS = 6
MAX_AGE_MINUTES = 30


def remember(store, patient_id: str, device_id: str, role: str, user_text: str,
             reply_text: str, intent: str | None, now: datetime) -> None:
    """Save one exchange; an empty side means there is nothing to remember."""
    if not user_text or not reply_text:
        return
    store.memory_add(patient_id, device_id, role, user_text, reply_text, intent, now)


def recall(store, patient_id: str, device_id: str, now: datetime, sig: dict | None = None) -> dict:
    """Recent exchanges for this device, and whether a follow-up has nothing to refer back to."""
    turns = store.memory_recent(patient_id, device_id, now, MAX_TURNS, MAX_AGE_MINUTES)
    follow_up = bool(((sig or {}).get("weak") or {}).get("follow_up"))
    return {"turns": turns, "needs_context": follow_up and not turns}
