"""JSON schemas for the two image kinds, kept to the subset both hosted providers accept.

Only type, enum, items, properties, required, anyOf and additionalProperties are used.
"""

SLOT_NAMES = ["morning", "afternoon", "evening", "night", "bedtime"]
UNIT_NAMES = ["tablet", "capsule", "ml", "spoon", "drops", "puff", "application"]


def _nullable(schema: dict) -> dict:
    return {"anyOf": [schema, {"type": "null"}]}


_STR = {"type": "string"}

PRESCRIPTION_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["medicines"],
    "properties": {
        "medicines": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["name", "strength", "amount", "unit", "slots", "food",
                             "duration_days", "notes"],
                "properties": {
                    "name": _nullable(_STR),
                    "strength": _nullable(_STR),
                    "amount": _nullable({"type": "number"}),
                    "unit": _nullable({"type": "string", "enum": UNIT_NAMES}),
                    "slots": {"type": "array", "items": {"type": "string", "enum": SLOT_NAMES}},
                    "food": _nullable({"type": "string", "enum": ["before", "after", "with"]}),
                    "duration_days": _nullable({"type": "integer"}),
                    "notes": _nullable(_STR),
                },
            },
        }
    },
}

PACK_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["brand", "strength", "units_per_pack", "expiry"],
    "properties": {
        "brand": _nullable(_STR),
        "strength": _nullable(_STR),
        "units_per_pack": _nullable({"type": "integer"}),
        "expiry": _nullable(_STR),
    },
}

SCHEMAS = {"prescription": PRESCRIPTION_SCHEMA, "pack": PACK_SCHEMA}


def _type_ok(kind: str, value) -> bool:
    if kind == "null":
        return value is None
    if kind == "string":
        return isinstance(value, str)
    if kind == "boolean":
        return isinstance(value, bool)
    if kind == "integer":
        return isinstance(value, int) and not isinstance(value, bool)
    if kind == "number":
        return isinstance(value, (int, float)) and not isinstance(value, bool)
    if kind == "object":
        return isinstance(value, dict)
    if kind == "array":
        return isinstance(value, list)
    return False


def errors(schema: dict, value, path: str = "$") -> list:
    """Check `value` against the schema subset above; returns a list of problems."""
    if "anyOf" in schema:
        if any(not errors(option, value, path) for option in schema["anyOf"]):
            return []
        return [f"{path}: matches no option"]
    if not _type_ok(schema["type"], value):
        return [f"{path}: expected {schema['type']}"]
    if "enum" in schema and value not in schema["enum"]:
        return [f"{path}: {value!r} not allowed"]
    problems = []
    if schema["type"] == "object":
        props = schema.get("properties", {})
        problems += [f"{path}.{k}: missing" for k in schema.get("required", []) if k not in value]
        if schema.get("additionalProperties") is False:
            problems += [f"{path}.{k}: unexpected" for k in value if k not in props]
        for key, sub in props.items():
            if key in value:
                problems += errors(sub, value[key], f"{path}.{key}")
    elif schema["type"] == "array":
        for i, entry in enumerate(value):
            problems += errors(schema["items"], entry, f"{path}[{i}]")
    return problems
