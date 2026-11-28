"""Printed picture slip (docs/05-ux-spec.md P4). Server-rendered, no scripts needed."""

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
    if amount is None:
        return "&#9679;"
    text = f"{amount:g}"
    return escape(text)


def _day_strip(item: dict) -> str:
    cells = []
    for key in SLOT_KEYS:
        on = item["slots"][key]
        mark = _amount_label(item) if on else ""
        cells.append(f'<div class="slot {"on" if on else "off"}">{icon(key)}'
                     f'<span class="dose">{mark}</span></div>')
    return f'<div class="strip">{"".join(cells)}</div>'


def _medicine(item: dict, language: str) -> str:
    lines = sentences.medicine_lines(item, language)
    name = ""
    if item["name_heard"]:
        generic = f'<div class="generic">{escape(item["generic"])}</div>' if item["generic"] else ""
        name = f'<div class="name">{escape(item["name_heard"])}</div>{generic}'
    if item["special"]:
        body = f'<div class="flagline">{icon("question")}</div>'
    elif item["as_needed"]:
        body = f'<div class="flagline">{icon("hand")}</div>'
    else:
        extras = []
        if item["food"] and "food" not in item["not_said"]:
            extras.append(f'<span class="extra">{icon("food_" + item["food"])}</span>')
        if item["duration_days"] is not None:
            extras.append(f'<span class="extra">{icon("calendar")}'
                          f'<b>{item["duration_days"]}</b></span>')
        elif item["continue"]:
            extras.append(f'<span class="extra">{icon("loop")}</span>')
        body = _day_strip(item) + f'<div class="extras">{"".join(extras)}</div>'
    text = "".join(f"<p>{escape(line)}</p>" for line in lines)
    return (f'<section class="med"><div class="num">{item["n"]}</div>'
            f'<div class="main">{name}{body}<div class="lines" lang="{language}">{text}</div>'
            f"</div></section>")


def render_print(card: dict, qr: str | None, url: str | None, clinic_name: str) -> str:
    lang = card["language"]
    opening = escape(sentences.opening_line(lang, card["source"]))
    caution = " caution" if card["source"] == "family_unconfirmed" else ""
    meds = "".join(_medicine(item, lang) for item in card["items"])
    clinic = ""
    if clinic_name and card["source"] == "clinician":
        clinic = f'<div class="clinic">{escape(clinic_name)}</div>'
    footer_qr = ""
    if qr:
        footer_qr = (f'<div class="qr">{qr}<div class="code">{escape(card["short_code"] or "")}</div>'
                     f'<div class="url">{escape(url or "")}</div></div>')
    return f"""<!doctype html>
<html lang="{lang}">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<title>BolParchi</title>
<link rel="stylesheet" href="/static/print.css">
</head>
<body>
<header>{clinic}<div class="opening{caution}">{opening}</div></header>
<main>{meds}</main>
<footer>
<p class="closing">{escape(sentences.closing_line(lang))}</p>
<div class="date">{escape(card["created_at"][:10])}</div>
{footer_qr}
</footer>
<script src="/static/print.js"></script>
</body>
</html>"""
