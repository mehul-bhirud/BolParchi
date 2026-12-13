"""Drug-name matching (docs/architecture/reader-spec.md section 6, docs/architecture/module-interfaces.md section 3)."""

import copy
import csv
import difflib
import re

from app.vocab import fold

THRESHOLD = 0.85
MARGIN = 0.05
MAX_OPTIONS = 4
UNIT_FORMS = ("tablet", "capsule")
_EPS = 1e-9


def load_drugs(path):
    drugs = []
    with open(path, encoding="utf-8", newline="") as fh:
        for row in csv.DictReader(fh):
            drugs.append({
                "brand": row["brand"],
                "strengths": _split(row["strengths"]),
                "generic": row["generic"],
                "form": row["form"],
                "aliases": _split(row["aliases"]),
                "spoken_hi": row["spoken_hi"],
                "spoken_bn": row["spoken_bn"],
            })
    return drugs


def _split(value):
    return [part for part in value.split("|") if part] if value else []


def _norm(text):
    return fold(text).replace(" ", "").replace("-", "").replace(".", "")


def _score(core, drug):
    candidates = [drug["brand"], *drug["aliases"]]
    if drug["spoken_hi"]:
        candidates.append(drug["spoken_hi"])
    if drug["generic"]:
        candidates.append(drug["generic"])   # the whole generic only, never one part of a combination
    return max(difflib.SequenceMatcher(None, core, _norm(c)).ratio() for c in candidates)


def _add_flag(out, flag):
    if flag not in out["flags"]:
        out["flags"].append(flag)


def _set_unmatched(out, status, options):
    out["match_status"] = status
    out["match_options"] = options
    out["name_matched"] = None
    out["generic"] = None


def _set_matched(out, drug):
    out["match_status"] = "matched"
    out["match_options"] = []
    out["name_matched"] = drug["brand"]
    out["generic"] = drug["generic"]
    if not out["form"]:
        out["form"] = drug["form"]
    if out["amount"] is not None and out["unit"] is None and drug["form"] in UNIT_FORMS:
        out["unit"] = drug["form"]
        out["unit_source"] = "list"


def _match(out, drugs):
    core = _norm(out["name_core"] or "")
    if not core or not drugs:
        _set_unmatched(out, "unmatched", [])
        _add_flag(out, "name_unmatched")
        return

    scored = sorted(
        ((_score(core, d), i, d) for i, d in enumerate(drugs)),
        key=lambda t: (-t[0], t[1]),
    )
    best_score, _, best = scored[0]
    runner_up = scored[1][0] if len(scored) > 1 else 0.0
    gap = best_score - runner_up
    best_brand = _norm(best["brand"])

    close = [
        (s, d) for s, _, d in scored
        if (s >= THRESHOLD - _EPS and best_score - s < MARGIN - _EPS)
        or _norm(d["brand"]) == best_brand
    ]

    if len(close) >= 2:
        _set_unmatched(out, "ambiguous", [d["brand"] for _, d in close][:MAX_OPTIONS])
        _add_flag(out, "name_ambiguous")
    elif best_score >= THRESHOLD - _EPS and gap >= MARGIN - _EPS:
        _set_matched(out, best)
    else:
        _set_unmatched(out, "unmatched", [])
        _add_flag(out, "name_unmatched")


_NUMBER = re.compile(r"^\d+(?:\.\d+)?(?:mg|mcg|ml|g)?$", re.I)
_STRENGTH_UNITS = ("mg", "mcg", "ml", "g")


def _generic_words(drug):
    return {_norm(w) for w in re.split(r"[^\w]+", drug["generic"] or "") if w}


def _combined(out, drugs):
    """A several-word unmatched name such as "Paracetamol Dolo 650": take the one brand among its words
    when the rest is that brand's generic or a strength. Two different brands stay ambiguous."""
    words = (out["name_core"] or "").split()
    if out["match_status"] != "unmatched" or len(words) < 2:
        return
    found = []
    for size in (1, 2):
        for start in range(len(words) - size + 1):
            if _NUMBER.match(words[start]):
                continue
            probe = copy.deepcopy(out)
            probe["name_core"] = " ".join(words[start:start + size])
            probe["flags"] = []
            _match(probe, drugs)
            if probe["match_status"] == "matched":
                found.append((start, start + size, probe["name_matched"]))
    found = [f for f in found if not any(o is not f and o[0] <= f[0] and f[1] <= o[1] and o != f for o in found)]
    brands = list(dict.fromkeys(f[2] for f in found))
    if len(brands) >= 2:
        _set_unmatched(out, "ambiguous", brands[:MAX_OPTIONS])
        out["flags"] = [f for f in out["flags"] if f != "name_unmatched"]
        _add_flag(out, "name_ambiguous")
        return
    if len(brands) != 1:
        return
    start, end, brand = found[0]
    drug = next(d for d in drugs if d["brand"] == brand)
    rest = words[:start] + words[end:]
    if not all(_NUMBER.match(w) or w.lower() in _STRENGTH_UNITS or _norm(w) in _generic_words(drug) for w in rest):
        return
    number = next((w for w in rest if _NUMBER.match(w)), None)
    unit = next((w for w in rest[rest.index(number) + 1:][:1] if w.lower() in _STRENGTH_UNITS), None) if number else None
    number = f"{number} {unit}" if unit else number
    _set_matched(out, drug)
    out["flags"] = [f for f in out["flags"] if f != "name_unmatched"]
    out["name_heard"] = out["name_core"] = brand
    if number and not out.get("strength"):
        out["strength"] = number


def match_item(item, drugs):
    out = copy.deepcopy(item)
    _match(out, drugs)
    _combined(out, drugs)
    if out["amount"] is not None and out["unit"] is None:
        _add_flag(out, "unit_missing")
    return out
