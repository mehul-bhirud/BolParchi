"""Drug-name matching (docs/03-parser-spec.md section 6, docs/09-module-interfaces.md section 3)."""

import copy
import csv
import difflib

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


def match_item(item, drugs):
    out = copy.deepcopy(item)
    _match(out, drugs)
    if out["amount"] is not None and out["unit"] is None:
        _add_flag(out, "unit_missing")
    return out
