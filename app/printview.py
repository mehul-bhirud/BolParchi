"""Printed picture slip (docs/product/ux-spec.md P4). Server-rendered, no scripts needed to read it."""

from html import escape
from pathlib import Path

from app import sentences
from app.reader import SLOT_KEYS

ICON_DIR = Path(__file__).parent / "static" / "icons"
_ICONS = {}


def icon(name: str) -> str:
    if name not in _ICONS:
        _ICONS[name] = (ICON_DIR / f"{name}.svg").read_text(encoding="utf-8")
    return _ICONS[name]


def _amount_label(item: dict) -> str:
    amount = item["amount"]
    return "&#9679;" if amount is None else escape(f"{amount:g}")


def _day_strip(item: dict, labels: dict) -> str:
    cells = []
    for key in SLOT_KEYS:
        on = item["slots"][key]
        cells.append(f'<div class="slot {"on" if on else "off"}">{icon(key)}'
                     f'<span class="dose">{_amount_label(item) if on else ""}</span>'
                     f'<span class="slot-label">{escape(labels["slots"][key])}</span></div>')
    return f'<div class="strip">{"".join(cells)}</div>'


def _chip(icon_name: str, text: str) -> str:
    return f'<span class="chip">{icon(icon_name)}<span>{escape(text)}</span></span>'


def _medicine(item: dict, language: str, labels: dict) -> str:
    lines = sentences.medicine_lines(item, language)
    name = ""
    if item["name_heard"]:
        generic = f'<div class="generic">{escape(item["generic"])}</div>' if item["generic"] else ""
        name = f'<div class="name">{escape(item["name_heard"])}</div>{generic}'
    if item["special"]:
        body = f'<div class="chips">{_chip("question", labels["special"])}</div>'
    elif item["as_needed"]:
        body = f'<div class="chips">{_chip("hand", labels["as_needed"])}</div>'
    else:
        chips = []
        if item["food"] and "food" not in item["not_said"]:
            chips.append(_chip("food_" + item["food"], labels["food"][item["food"]]))
        if item["duration_days"] is not None:
            unit = labels["day"] if item["duration_days"] == 1 else labels["days"]
            chips.append(_chip("calendar", f'{item["duration_days"]} {unit}'))
        elif item["continue"]:
            chips.append(_chip("loop", labels["ongoing"]))
        body = _day_strip(item, labels) + (f'<div class="chips">{"".join(chips)}</div>' if chips else "")
    text = "".join(f"<p>{escape(line)}</p>" for line in lines)
    return (f'<section class="med"><div class="med-head"><div class="num">{item["n"]}</div>'
            f'<div class="names">{name}</div></div>{body}'
            f'<div class="lines" lang="{language}">{text}</div></section>')


def render_print(card: dict, qr: str | None, url: str | None, clinic_name: str) -> str:
    lang = card["language"]
    labels = sentences.page_labels(lang)
    opening = escape(sentences.opening_line(lang, card["source"]))
    caution = " caution" if card["source"] == "family_unconfirmed" else ""
    meds = "".join(_medicine(item, lang, labels) for item in card["items"])
    clinic = ""
    if clinic_name and card["source"] == "clinician":
        clinic = f'<span class="clinic">{escape(clinic_name)}</span>'
    footer_qr = ""
    if qr:
        footer_qr = (f'<div class="qr">{qr}<div class="qr-text"><b>{escape(labels["scan"])}</b>'
                     f'<span class="code">{escape(card["short_code"] or "")}</span>'
                     f'<span class="url">{escape(url or "")}</span></div></div>')
    return f"""<!doctype html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>BolParchi</title>
<link rel="icon" href="/static/icons/logo.svg" type="image/svg+xml">
<link rel="stylesheet" href="/static/print.css">
</head>
<body>
<div class="toolbar"><button type="button" id="print-now">{escape(labels["print"])}</button></div>
<article class="slip">
<header class="masthead">
<span class="brand"><img src="/static/icons/logo.svg" alt="" width="18" height="18">BolParchi</span>{clinic}<span class="date">{escape(card["created_at"][:10])}</span>
</header>
<p class="opening{caution}">{opening}</p>
<main>{meds}</main>
<footer>
<p class="closing">{escape(sentences.closing_line(lang))}</p>
{footer_qr}
</footer>
</article>
<script src="/static/print.js"></script>
</body>
</html>"""
