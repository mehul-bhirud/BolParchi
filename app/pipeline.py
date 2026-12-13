"""Reading pipeline: rule-based reader, then drug-name matching (docs/architecture/technical-design.md section 6)."""

from app.matching import match_item
from app.reader import parse


def read_text(text: str, drugs: list) -> dict:
    result = parse(text)
    return {
        "items": [match_item(item, drugs) for item in result["items"]],
        "unused": result["unused"],
    }
