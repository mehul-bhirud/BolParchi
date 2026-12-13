# Module interfaces

Exact Python contracts for the pure modules. Tests and implementations must both follow this file. Where it narrows an earlier spec, the reason is in `docs/architecture/decisions.md`.

All text handling applies Unicode NFC normalisation to inputs and to vocabulary tables. All files are read with `encoding="utf-8"`.

## 1. Medicine item

A plain `dict`. Every key is always present.

| Key | Type | Default |
|---|---|---|
| `n` | int | position, from 1 |
| `name_heard` | str | `""` |
| `name_core` | str | `""`: the name words only, without form word or strength. Used for matching |
| `name_matched` | str or None | None |
| `generic` | str or None | None |
| `match_status` | `"matched"`, `"ambiguous"`, `"unmatched"` or None | None (set by matching) |
| `match_options` | list[str] | `[]` |
| `strength` | str or None | None |
| `form` | str or None | None |
| `amount` | float or None | None (`1` is stored as `1.0`) |
| `unit` | str or None | None |
| `unit_source` | `"said"`, `"list"`, `"speaker"` or None | None |
| `slots` | dict with bool keys `morning`, `afternoon`, `evening`, `night` | all False |
| `bedtime` | bool | False |
| `food` | `"empty_stomach"`, `"before"`, `"after"`, `"with"` or None | None |
| `duration_days` | int or None | None |
| `continue` | bool | False |
| `as_needed` | bool | False |
| `as_needed_reason` | `"fever"`, `"pain"`, `"acidity"`, `"cough"`, `"vomiting"` or None | None |
| `max_per_day` | int or None | None |
| `special` | bool | False |
| `source_text` | str | the segment's original text |
| `flags` | list[str] | `[]`: order not significant; compare as sets |
| `not_said` | list[str] | `[]`: item field names the speaker marked "not said". Allowed: `"amount"`, `"unit"`, `"slots"`, `"food"`, `"duration_days"` |

## 2. `app/reader.py`

```
parse(text: str) -> dict
```

Returns `{"items": [item, ...], "unused": [str, ...]}`.

- Applies `docs/architecture/reader-spec.md` sections 2 to 5 and 4.8.
- Sets every item field except `name_matched`, `generic`, `match_status`, `match_options`. Leaves them at defaults.
- Raises these flags only: `amount_missing`, `timing_missing`, `duration_missing`, `special_schedule`. It does **not** raise `unit_missing`; that is decided after matching.
- `unused`: each entry is one run of unused words, in original spelling and case, with surrounding punctuation stripped, joined by single spaces. Example: input `Pan 40 ek goli subah 5 din, thanda paani mat dena.` gives `["thanda paani mat dena"]`. Input `Namaste, kaise hain aap.` gives `["Namaste kaise hain aap"]`.
- At most 12 items. Segments beyond the twelfth go to `unused`, one entry per segment, as that segment's text.
- Empty or whitespace text returns `{"items": [], "unused": []}`.

## 3. `app/matching.py`

```
load_drugs(path: str | pathlib.Path) -> list[dict]
match_item(item: dict, drugs: list[dict]) -> dict
```

- `load_drugs` reads the CSV described in `docs/architecture/seed-data.md` section 3.1. Each drug dict has keys `brand`, `strengths` (list[str]), `generic`, `form`, `aliases` (list[str]), `spoken_hi`, `spoken_bn`.
- `match_item` returns a new item dict (does not mutate the input). It matches `item["name_core"]` using `docs/architecture/reader-spec.md` section 6 and sets `name_matched` (the brand), `generic`, `match_status`, `match_options` (brands), and raises `name_ambiguous` or `name_unmatched`.
- It applies rule 9: unit and form fill on `matched` only.
- It then raises `unit_missing` when `amount` is set and `unit` is still None.
- An item with empty `name_core` is `unmatched`.

## 4. `app/pipeline.py`

```
read_text(text: str, drugs: list[dict]) -> dict
```

`parse` then `match_item` on every item. Returns `{"items": [...], "unused": [...]}`. Parser fixtures marked "after matching" are tested through this function with the seed list.

## 5. `app/sentences.py`

```
LANGUAGES = ("hi", "mr", "en", "bn")
medicine_lines(item: dict, lang: str) -> list[str]
opening_line(lang: str, source: str) -> str
closing_line(lang: str) -> str
check_question(n: int, lang: str) -> str
ui_text(key: str, lang: str) -> str   # keys: "right", "wrong", "no_voice", "not_found"
```

- All text comes from pattern files in `app/patterns/{lang}.json`. No other source.
- Unknown `lang` or `source` raises `ValueError`.
- The name in the first line is `item["name_heard"]`. When it is empty (private card), the "number only" line is used.
- Amount rules:
  - Unit `ml`: amount always in digits (`10 ml`, `2.5 ml`). Digits drop a trailing `.0` (`5`, not `5.0`).
  - Other units: amount as a word from the number table when present; half forms only for unit `tablet`; any other amount in digits.
  - English plural unit when amount is greater than 1 (`Two tablets`), except `ml`.
- English: the first word of every line is capitalised; number words elsewhere are lower case.
- Lines whose data is empty or whose field is in `not_said` are omitted.
- Items with `special` True give exactly two lines: the name line (or number-only line) and the special line.

## 6. Drug-name spoken forms

Not used in the prototype. Names are spoken as written. See `docs/architecture/decisions.md`.
