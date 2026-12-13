"""Instruction text sent with the image."""

_COMMON = (
    "Read only what is printed or written on the image. Never guess or fill in a value. "
    "Use null for anything you cannot read clearly. Return JSON that matches the schema."
)

PROMPTS = {
    "prescription": (
        "This is a doctor's prescription. List each medicine with its name, strength, how much "
        "to take each time, the unit (tablet, capsule, ml, spoon, drops, puff, application; null if none of these), the times of day "
        "(morning, afternoon, evening, night, bedtime), whether before, after or with food, the "
        "number of days, and any short note. " + _COMMON
    ),
    "pack": (
        "This is a photo of a medicine pack. Give the brand name, the strength, how many units "
        "(tablets or capsules) the pack holds, and the expiry date as printed. " + _COMMON
    ),
}
