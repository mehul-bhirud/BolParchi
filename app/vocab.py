"""Word tables used by the rule-based reader (docs/architecture/reader-spec.md section 5).

Phrases are written in plain spelling. They are folded with `fold()` before use,
so spelling variants (aa/a, ee/i, oo/u, nukta, chandrabindu) match each other.
The placeholder "<N>" stands for one number token (digit or number word).
"""

import unicodedata

N = "<N>"


def fold(token: str) -> str:
    """Normalise one token for matching. Applied to input and to every table entry."""
    t = unicodedata.normalize("NFC", token).lower()
    t = t.replace("़", "")          # Devanagari nukta
    t = t.replace("ँ", "ं")    # chandrabindu -> anusvara
    t = t.replace("aa", "a").replace("ee", "i").replace("oo", "u")
    return t


# 5.3 Numbers
NUMBER_WORDS = {
    0.5: ["aadha", "aadhi", "adha", "half", "आधा", "आधी"],
    1: ["ek", "one", "एक"],
    1.5: ["dedh", "डेढ़"],
    2: ["do", "two", "दो"],
    2.5: ["dhai", "ढाई"],
    3: ["teen", "three", "तीन"],
    4: ["char", "chaar", "four", "चार"],
    5: ["paanch", "panch", "five", "पांच", "पाँच"],
    6: ["chhe", "cheh", "six", "छह", "छः"],
    7: ["saat", "seven", "सात"],
    8: ["aath", "eight", "आठ"],
    9: ["nau", "nine", "नौ"],
    10: ["das", "ten", "दस"],
    15: ["pandrah", "fifteen", "पंद्रह"],
    20: ["bees", "twenty", "बीस"],
    30: ["tees", "thirty", "तीस"],
}

# 5.1 Form words (only read directly after the name)
FORM_WORDS = {
    "tablet": ["tablet", "tab", "goli", "goliyan", "गोली", "टैबलेट"],
    "capsule": ["capsule", "cap", "कैप्सूल"],
    "syrup": ["syrup", "liquid", "suspension", "सिरप"],
    "drops": ["drops", "drop", "ड्रॉप", "बूंद"],
    "ointment": ["ointment", "cream", "gel", "lotion", "malham", "क्रीम", "मलहम"],
    "inhaler": ["inhaler", "pump", "rotacap", "इनहेलर"],
    "injection": ["injection", "inj", "इंजेक्शन"],
}

# 5.2 Dose unit words
UNIT_WORDS = {
    "tablet": ["goli", "goliyan", "tablet", "tablets", "tab", "गोली", "गोलियां", "टैबलेट"],
    "capsule": ["capsule", "capsules", "cap", "कैप्सूल"],
    "ml": ["ml", "mili", "millilitre", "एमएल", "मिली"],
    "spoon": ["chammach", "spoon", "spoonful", "teaspoon", "tsp", "चम्मच"],
    "drops": ["boond", "drop", "drops", "बूंद", "बूंदें", "ड्रॉप"],
    "puff": ["puff", "puffs", "पफ"],
    "application": ["lagana", "apply", "लगाना"],
}

UNIT_TO_FORM = {"tablet": "tablet", "capsule": "capsule", "ml": "syrup",
                "spoon": "syrup", "drops": "drops", "puff": "inhaler"}

STRENGTH_UNITS = ["mg", "mcg", "gm", "g", "iu"]

# 5.4 Explicit times of day. Value is the set of slots, plus "bedtime".
SLOT_PHRASES = {
    ("morning",): ["subah", "subha", "savere", "morning", "सुबह", "सवेरे"],
    ("afternoon",): ["dopahar", "dopeher", "dupahar", "afternoon", "lunch", "दोपहर"],
    ("evening",): ["shaam", "sham", "evening", "शाम"],
    ("night",): ["raat", "raat ko", "night", "dinner", "रात", "रात को"],
    ("night", "bedtime"): ["sone se pehle", "sote waqt", "sote samay", "bedtime",
                           "before sleep", "at bedtime", "hs",
                           "सोने से पहले", "सोते समय"],
    # docs/architecture/decisions.md D7: "subah shaam" names two slots explicitly.
    ("morning", "evening"): ["subah shaam", "सुबह शाम"],
}

# 5.4 Frequency phrases. Value is the slot set they imply.
FREQUENCY_PHRASES = {
    (): ["din mein ek baar", "ek baar", "ek time", "once a day", "once daily", "od",
         "दिन में एक बार"],
    ("morning", "night"): ["din mein do baar", "do baar", "do time", "twice a day",
                           "twice daily", "bd", "bid", "दिन में दो बार"],
    ("morning", "afternoon", "night"): ["din mein teen baar", "teen baar", "teen time",
                                        "thrice a day", "three times a day", "tds", "tid",
                                        "दिन में तीन बार"],
    ("morning", "afternoon", "evening", "night"): ["din mein char baar", "char baar",
                                                   "four times a day", "qid",
                                                   "दिन में चार बार"],
}

# 5.5 Food
FOOD_PHRASES = {
    "empty_stomach": ["khali pet", "khaali pet", "empty stomach", "on empty stomach",
                      "on an empty stomach", "खाली पेट"],
    "before": ["khane se pehle", "khana khane se pehle", "khaane se pehle", "before food",
               "before meal", "before meals", "खाने से पहले"],
    "after": ["khane ke baad", "khana khane ke baad", "khaane ke baad", "after food",
              "after meal", "after meals", "खाने के बाद"],
    "with": ["khane ke saath", "khane ke sath", "with food", "with meal", "खाने के साथ"],
}

# 5.6 Duration
DURATION_UNITS = {
    1: ["din", "dino", "day", "days", "दिन"],
    7: ["hafta", "hafte", "hafton", "week", "weeks", "हफ्ता", "हफ्ते"],
    30: ["mahina", "mahine", "month", "months", "महीना", "महीने"],
}
CONTINUE_ALWAYS = ["continue", "regular", "chalu rakhna", "chalu rakhein", "jaari rakhna",
                   "jari rakhna", "जारी रखना", "चालू रखना"]
# Only mean "continue" when the segment has no duration number.
CONTINUE_IF_NO_DURATION = ["roz", "rozana", "daily", "daily lena hai", "रोज़", "रोज"]

# 5.7 As needed
AS_NEEDED_PHRASES = ["sos", "prn", "zaroorat ho to", "zarurat ho to", "zarurat padne par",
                     "zaroorat padne par", "jab zaroorat ho", "jab zarurat ho", "if needed",
                     "as needed", "when required", "ज़रूरत हो तो", "जरूरत पड़ने पर"]
REASON_PHRASES = {
    "fever": ["bukhar ho to", "bukhar aaye to", "bukhar mein", "for fever", "if fever",
              "बुखार हो तो", "बुखार आए तो"],
    "pain": ["dard ho to", "dard mein", "for pain", "if pain", "दर्द हो तो"],
    "acidity": ["acidity ho to", "gas ho to", "for acidity", "एसिडिटी हो तो", "गैस हो तो"],
    "cough": ["khansi ho to", "for cough", "खांसी हो तो"],
    "vomiting": ["ulti ho to", "for vomiting", "उल्टी हो तो"],
}
LIMIT_PHRASES = [
    "din mein <N> se zyada nahi", "din mein <N> se zyada nahin", "din mein <N> se jyada nahi",
    "<N> se zyada nahi", "<N> se zyada nahin", "<N> se jyada nahi",
    "not more than <N>", "maximum <N>", "max <N>",
    "दिन में <N> से ज़्यादा नहीं", "<N> से ज़्यादा नहीं",
]

# 5.8 Special schedules
SPECIAL_PHRASES = [
    "hafte mein", "weekly", "once a week", "ek din chhod kar", "ek din chod kar",
    "alternate day", "alternate days", "har doosre din", "har dusre din", "taper",
    "kam karte jana", "ghatate jana", "sliding", "sugar ke hisab se", "unit", "units",
    "weight ke hisab se",
    "somvar", "mangalvar", "budhvar", "guruvar", "shukravar", "shanivar", "ravivar",
    "monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday",
    "हफ्ते में", "हर दूसरे दिन", "एक दिन छोड़ कर",
    "सोमवार", "मंगलवार", "बुधवार", "गुरुवार", "शुक्रवार", "शनिवार", "रविवार",
]

# 5.9 Filler words
FILLER_WORDS = [
    "ko", "ka", "ki", "ke", "mein", "me", "se", "tak", "lena", "leni", "lene", "dena",
    "deni", "hai", "hain", "to", "par", "aur", "ya", "bas", "sirf", "take", "for", "a",
    "an", "the", "in", "at", "of", "per", "on", "and",
    "को", "का", "की", "के", "में", "से", "तक", "लेना", "लेनी", "लेने", "है", "हैं",
    "तो", "पर", "और", "या", "बस", "सिर्फ",
]

# Segment joining words (docs/architecture/decisions.md D2)
JOINING_PHRASES = ["phir", "uske baad", "then", "and then", "फिर"]


def phrase(text: str) -> tuple:
    return tuple(w if w == N else fold(w) for w in text.split())


def number_lookup() -> dict:
    return {fold(w): float(v) for v, words in NUMBER_WORDS.items() for w in words}


def word_lookup(table: dict) -> dict:
    return {fold(w): key for key, words in table.items() for w in words}


# Words dropped from the front of a segment before the name is read.
LEADING_WORDS = [
    "take", "give", "have", "start", "please", "mujhe", "mereko", "dena", "lena",
    "मुझे", "मेरको", "देना", "लेना", "दीजिए", "शुरू",
]
