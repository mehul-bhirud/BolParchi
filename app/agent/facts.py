"""Stored drug facts: lookup by generic or fact id, in the patient's language."""

import json
from pathlib import Path

from app.matching import match_item

FACTS_PATH = Path(__file__).resolve().parent.parent / "data" / "drug_facts.json"
_cache: dict[str, dict] = {}
_index: dict[int, tuple[dict, dict]] = {}


def load(path=None) -> dict:
    """Read the facts file once per path; pass a path in tests."""
    key = str(path or FACTS_PATH)
    if key not in _cache:
        with open(key, encoding="utf-8") as fh:
            _cache[key] = json.load(fh)
    return _cache[key]


def clear_cache() -> None:
    _cache.clear()
    _index.clear()


def _resolve(table: dict, fact: dict) -> dict:
    """Follow same_as references to the fact that holds the text."""
    seen = set()
    while "same_as" in fact:
        target = fact["same_as"]
        if target in seen:
            return {}
        seen.add(target)
        found = _by_id(table).get(target)
        if found is None:
            return {}
        fact = found
    return fact


def _by_id(table: dict) -> dict:
    # Kept outside the table so the loaded data stays as it is on disk.
    held = _index.get(id(table))
    if held is None or held[0] is not table:
        index = {}
        for entry in table["generics"].values():
            for fact in entry["facts"].values():
                index[fact["id"]] = fact
        held = _index[id(table)] = (table, index)
    return held[1]


def facts_for(generic: str, path=None) -> list[dict]:
    """The six facts for a generic, references resolved, in field order."""
    table = load(path)
    entry = table["generics"].get(generic)
    if not entry:
        return []
    out = []
    for name in table["fields"]:
        fact = entry["facts"].get(name)
        if fact is None:
            continue
        resolved = _resolve(table, fact)
        if resolved:
            out.append({**resolved, "id": fact["id"], "field": name})
    return out


def text(fact_id: str, lang: str, path=None) -> str | None:
    """Stored text in lang. A missing translation gives None, never English."""
    fact = _by_id(load(path)).get(fact_id)
    if fact is None:
        return None
    fact = _resolve(load(path), fact)
    value = (fact.get(lang) or "").strip()
    return value or None


def ids_for(generics: list[str], path=None) -> list[str]:
    ids: list[str] = []
    for generic in generics:
        for fact in facts_for(generic, path):
            if fact["id"] not in ids:
                ids.append(fact["id"])
    return ids


def generic_of(medicine_row: dict, drugs: list[dict], path=None) -> str | None:
    """A patient's medicine row mapped to a generic that has facts, else None."""
    known = load(path)["generics"]
    generic = medicine_row.get("generic")
    if generic in known:
        return generic
    item = dict(medicine_row.get("item") or {})
    name = item.get("name_matched") or medicine_row.get("brand") or item.get("name_heard") or ""
    item.setdefault("amount", None)
    item.setdefault("unit", None)
    item.setdefault("form", None)
    item.setdefault("flags", [])
    item["flags"] = list(item["flags"])
    item["name_core"] = item.get("name_core") or name
    matched = match_item(item, drugs).get("generic")
    return matched if matched in known else None
