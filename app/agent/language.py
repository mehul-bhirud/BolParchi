"""Pick the reply language from what the patient actually spoke or typed, with a guard against flips."""
import threading
import time

SUPPORTED = ("hi", "mr", "bn", "en")
SWITCH_PROBABILITY = 0.9
MIN_WORDS = 3
# The last detection per device is kept in memory for a short while; losing it only slows a switch.
_RECENT_S = 30 * 60
_recent: dict = {}
_lock = threading.Lock()


def from_sarvam(code: str | None, probability: float | None) -> tuple:
    """Map a Sarvam BCP-47 code like hi-IN to one of our languages, with its confidence."""
    base = (code or "").split("-")[0].lower()
    if base not in SUPPORTED:
        return None, None
    return base, probability


def from_script(text: str, current: str, patient_language: str | None) -> tuple:
    """Detect by script: Bengali script is bn; Devanagari is hi or mr; Latin text never decides."""
    bengali = sum(1 for ch in text if "ঀ" <= ch <= "৿")
    devanagari = sum(1 for ch in text if "ऀ" <= ch <= "ॿ")
    if bengali > devanagari and bengali >= 2:
        return "bn", 1.0
    if devanagari >= 2:
        if current in ("hi", "mr"):
            return current, 1.0
        return (patient_language if patient_language in ("hi", "mr") else "hi"), 1.0
    return None, None


def should_switch(current: str, detected: str | None, probability: float | None, words: int,
                  previous: str | None, answering: bool) -> bool:
    """Switch only on a confident, long enough utterance, or the same language twice in a row."""
    if not detected or detected == current or answering or words < 2:
        return False
    if words >= MIN_WORDS and (probability or 0.0) >= SWITCH_PROBABILITY:
        return True
    return previous == detected


def previous(device_id: str) -> str | None:
    """The language detected on this device's last turn, if recent."""
    with _lock:
        entry = _recent.get(device_id)
    if entry and time.monotonic() - entry[1] < _RECENT_S:
        return entry[0]
    return None


def note(device_id: str, detected: str | None) -> None:
    """Remember this turn's detection for the next turn's guard."""
    with _lock:
        if detected:
            _recent[device_id] = (detected, time.monotonic())
        else:
            _recent.pop(device_id, None)


def decide(settings, device: dict, patient: dict, text: str, sarvam: tuple | None, answering: bool) -> str | None:
    """Return the new reply language when the guard allows a switch, else None."""
    if not settings.auto_language or not text:
        return None
    current = device.get("language") or patient.get("language") or "en"
    if sarvam and sarvam[0]:
        detected, probability = sarvam
    else:
        detected, probability = from_script(text, current, patient.get("language"))
    words = len(text.split())
    before = previous(device["id"])
    note(device["id"], detected)
    if should_switch(current, detected, probability, words, before, answering):
        return detected
    return None
