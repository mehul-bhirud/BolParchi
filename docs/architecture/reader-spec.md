# Rule-based reader specification

The reader turns dictated text into medicine items (`docs/architecture/technical-design.md` section 4.1). It is pure: text in, items and unused words out. It never fills a value that was not said.

Input arrives from Wispr Flow as Hinglish in Latin letters, Hindi in Devanagari, or English, with ordinary sentence punctuation. Flow handles one language per dictation, but speakers mix words, so all three vocabularies are active at once.

## 1. Taught speaking order

Speakers are shown this order on the dictation screen:

> name and strength → amount → when → food → days

The reader must accept the fields after the name in any order. The name must come first in its segment.

## 2. Normalisation

1. Trim; collapse repeated spaces.
2. Lowercase Latin letters for matching, but keep the original text for `name_heard` and `source_text`.
3. Convert Devanagari digits to ASCII digits.
4. Treat `।`, `.`, `;`, `?`, `!` and line breaks as segment ends. A `.` between two digits is a decimal point, not a segment end.
5. Treat `-` between digits as part of a dose pattern (`1-0-1`). Elsewhere treat it as a space.
6. Remove commas after recording their position; they do not end a segment.

## 3. Segmentation

1. Split at segment ends from rule 2.4.
2. Within a segment, if a second drug-list name (exact or close match, see section 6) appears after at least one schedule word has been consumed, split before it.
3. Split before the joining words `phir`, `uske baad`, `aur` + drug-list name, `then`, `and then`, `फिर`.
4. Drop empty segments.
5. A segment becomes a medicine item only when at least one of these holds: it sets a schedule field (amount, slot, food, duration, continue, as-needed, special), or its leading words match the drug list. Otherwise the whole segment goes to the unused list.

## 4. Field rules

Apply to each segment. Every consumed word is marked used.

### 4.0 Matching order

1. Read name, form and strength first (4.1). Words consumed there are not offered to later rules.
2. For the rest, match multi-word phrases before single words, longest phrase first.
3. Match in this order: special schedule words (4.7), as-needed phrases including the daily limit (4.6), food (4.4), dose pattern and frequency phrases (4.3), amount and unit (4.2), duration (4.5), single slot words (4.3).

This order prevents `hafte mein` (weekly, special) being read as a duration in weeks, and `din mein teen se zyada nahi` (daily limit) being read as a duration in days.

### 4.1 Name, form and strength

- **Name:** the leading run of words up to the first word that is a number, a form word, an amount word, or any schedule word. Keep letters and embedded tokens such as `LC`, `D`, `CV`, `XR`, `SR`, `MR`, `DSR`, `Plus`, `Forte` as part of the name.
- **Form word** (optional, directly after the name): sets `form`. See table 5.1.
- **Strength:** the first number directly after the name or form word, with an optional `mg`, `mcg`, `gm`, `g`, `iu`, when that number is **not** followed by a dose unit word from table 5.2. Store as written.
- If the number after the name is followed by a dose unit word, it is the amount, not a strength.
- `name_heard` is the name plus form word plus strength, as dictated.

### 4.2 Amount and unit

- A number word or digit from table 5.3 followed by a unit word from table 5.2 sets `amount` and `unit`.
- A unit word with no number does not set an amount.
- A dose pattern (4.3) sets `amount` only when all non-zero positions carry the same number and no explicit amount was said.
- When `form` is empty, infer it from the unit: tablet → `tablet`, capsule → `capsule`, ml or spoon → `syrup`, drops → `drops`, puff → `inhaler`.
- A spoken unit sets `unit_source` to `said`.
- When an amount is set but no unit was said (typical of `1-0-1` dictation), the reader leaves `unit` empty. Name matching (section 6) may then fill it from the drug list with `unit_source` set to `list`. If it stays empty, raise `unit_missing`.

### 4.3 Times of day

| Said | Sets |
|---|---|
| A slot word from table 5.4 | That slot |
| "Before sleep" phrases from table 5.4 | `night` and `bedtime` |
| Dose pattern of three numbers `a-b-c` | morning, afternoon, night for each non-zero position |
| Dose pattern of four numbers `a-b-c-d` | morning, afternoon, evening, night |
| "Twice a day" phrases, `BD`, `BID` | morning and night |
| "Three times a day" phrases, `TDS`, `TID` | morning, afternoon, night |
| "Four times a day" phrases, `QID` | all four |
| "Once a day" phrases, `OD` with no slot word | nothing; raises `timing_missing` |
| `HS` | `night` and `bedtime` |

Conflicts and mixed amounts:

- Explicit slot words override a frequency phrase in the same segment (`do baar subah aur shaam` gives morning and evening).
- A dose pattern and explicit slot words that name different slots contradict each other. Set no slots and raise `timing_missing`; the speaker decides.
- A dose pattern whose non-zero positions carry different numbers (`2-0-1`) cannot be expressed by the patient sentences. Set the slots, leave `amount` empty, set `special` and raise `special_schedule`.

### 4.4 Food

Phrases from table 5.5 set `food`. Longest phrase wins.

### 4.5 Duration

| Said | Sets |
|---|---|
| Number + day word | `duration_days` = number |
| Number + week word | number × 7 |
| Number + month word | number × 30 |
| "Continue" words from table 5.6 | `continue` = true |

### 4.6 As needed

- `SOS`, `PRN` or an "if needed" phrase from table 5.7 sets `as_needed`.
- A symptom phrase from table 5.7 sets `as_needed` and `as_needed_reason`.
- "Not more than N a day" phrases set `max_per_day`.

### 4.7 Special schedules

Any word from table 5.8 sets `special` and raises `special_schedule`. The other fields are still read and shown to the speaker, but the patient hears only the fixed "ask your doctor or chemist" line.

### 4.8 Unused words

After all rules run, any word not consumed and not in the filler list (table 5.9) is added to the unused list, in order, grouped into runs.

A filler word that sits next to an unused word joins that run, so the speaker sees the phrase whole. Example: in `thanda paani mat dena`, `dena` is a filler but is shown with the run. A filler standing between used words is ignored.

## 5. Vocabulary tables

Each table lists accepted spellings. Matching is case-insensitive and tolerant of the common doubled-vowel variants (`aa`/`a`, `ee`/`i`, `oo`/`u`). Build these as data in `vocab.py`, not as scattered conditions.

### 5.1 Form words

| Form | Latin | Devanagari |
|---|---|---|
| tablet | tablet, tab, goli, goliyan | गोली, टैबलेट |
| capsule | capsule, cap | कैप्सूल |
| syrup | syrup, liquid, suspension | सिरप |
| drops | drops, drop | ड्रॉप, बूंद |
| ointment | ointment, cream, gel, lotion, malham | क्रीम, मलहम |
| inhaler | inhaler, pump, rotacap | इनहेलर |
| injection | injection, inj | इंजेक्शन |

### 5.2 Dose unit words

| Unit | Latin | Devanagari |
|---|---|---|
| tablet | goli, goliyan, tablet, tablets, tab | गोली, गोलियां, टैबलेट |
| capsule | capsule, capsules, cap | कैप्सूल |
| ml | ml, mili, millilitre | एमएल, मिली |
| spoon | chammach, spoon, spoonful, teaspoon, tsp | चम्मच |
| drops | boond, drop, drops | बूंद, बूंदें, ड्रॉप |
| puff | puff, puffs | पफ |
| application | baar lagana, lagana, apply | लगाना |

### 5.3 Numbers

| Value | Latin | Devanagari |
|---|---|---|
| 0.5 | aadha, aadhi, adha, half | आधा, आधी |
| 1 | ek, one | एक |
| 1.5 | dedh, one and a half | डेढ़ |
| 2 | do, two | दो |
| 2.5 | dhai, two and a half | ढाई |
| 3 | teen, three | तीन |
| 4 | char, chaar, four | चार |
| 5 | paanch, panch, five | पांच, पाँच |
| 6 | chhe, cheh, six | छह, छः |
| 7 | saat, seven | सात |
| 8 | aath, eight | आठ |
| 9 | nau, nine | नौ |
| 10 | das, ten | दस |
| 15 | pandrah, fifteen | पंद्रह |
| 20 | bees, twenty | बीस |
| 30 | tees, thirty | तीस |

Digits are always accepted. Flow usually writes digits for numbers.

### 5.4 Times of day

| Slot | Latin | Devanagari |
|---|---|---|
| morning | subah, subha, savere, morning | सुबह, सवेरे |
| afternoon | dopahar, dopeher, dupahar, afternoon, lunch | दोपहर |
| evening | shaam, sham, evening | शाम |
| night | raat, raat ko, night, dinner | रात |
| night + bedtime | sone se pehle, sote waqt, sote samay, bedtime, before sleep, at bedtime | सोने से पहले, सोते समय |

Frequency phrases:

| Meaning | Latin | Devanagari |
|---|---|---|
| once a day | din mein ek baar, ek baar, once a day, once daily, od | दिन में एक बार |
| twice a day | din mein do baar, do baar, do time, twice a day, twice daily, bd, bid, subah shaam | दिन में दो बार |
| three times a day | din mein teen baar, teen baar, teen time, thrice a day, three times a day, tds, tid | दिन में तीन बार |
| four times a day | din mein char baar, char baar, four times a day, qid | दिन में चार बार |

`subah shaam` sets morning and evening, not morning and night.

### 5.5 Food

| Value | Latin | Devanagari |
|---|---|---|
| empty_stomach | khali pet, khaali pet, empty stomach | खाली पेट |
| before | khane se pehle, khana khane se pehle, khaane se pehle, before food, before meal, before meals | खाने से पहले |
| after | khane ke baad, khana khane ke baad, khaane ke baad, after food, after meal, after meals | खाने के बाद |
| with | khane ke saath, khane ke sath, with food, with meal | खाने के साथ |

### 5.6 Duration

| Meaning | Latin | Devanagari |
|---|---|---|
| day | din, dino, day, days | दिन |
| week | hafta, hafte, hafton, week, weeks | हफ्ता, हफ्ते |
| month | mahina, mahine, month, months | महीना, महीने |
| continue | roz, rozana, regular, continue, chalu rakhna, chalu rakhein, jaari rakhna, daily lena hai | रोज़, रोज, जारी रखना, चालू रखना |

`roz` and `daily` set `continue` only when no duration number is present in the segment.

### 5.7 As needed

| Meaning | Latin | Devanagari |
|---|---|---|
| if needed | sos, prn, zaroorat ho to, zarurat padne par, jab zaroorat ho, if needed, as needed, when required | ज़रूरत हो तो, जरूरत पड़ने पर |
| fever | bukhar ho to, bukhar aaye to, bukhar mein, for fever, if fever | बुखार हो तो, बुखार आए तो |
| pain | dard ho to, dard mein, for pain, if pain | दर्द हो तो |
| acidity | acidity ho to, gas ho to, for acidity | एसिडिटी हो तो, गैस हो तो |
| cough | khansi ho to, for cough | खांसी हो तो |
| vomiting | ulti ho to, for vomiting | उल्टी हो तो |
| daily limit | din mein N se zyada nahi, N se zyada nahi, not more than N, maximum N, max N | दिन में N से ज़्यादा नहीं |

### 5.8 Special schedule words

`hafte mein`, `weekly`, `once a week`, `ek din chhod kar`, `alternate day`, `alternate days`, `har doosre din`, `taper`, `kam karte jana`, `ghatate jana`, `sliding`, `sugar ke hisab se`, `unit`, `units`, `weight ke hisab se`, a weekday name (`somvar`, `mangalvar`, `budhvar`, `guruvar`, `shukravar`, `shanivar`, `ravivar`, Monday to Sunday), and Devanagari forms of these.

### 5.9 Filler words (ignored, never listed as unused)

`ko`, `ka`, `ki`, `ke`, `mein`, `me`, `se`, `tak`, `lena`, `leni`, `lene`, `lena hai`, `leni hai`, `dena`, `deni`, `hai`, `hain`, `to`, `par`, `aur`, `ya`, `bas`, `sirf`, `take`, `for`, `a`, `the`, `in`, `at`, `of`, `per`, `daily` (when a duration is present), and Devanagari forms of these.

## 6. Name matching

Run after the reader, in `matching.py`.

1. Normalise both sides: lowercase, remove spaces, hyphens and dots.
2. Compare the heard name (with and without strength) against each list entry's brand and its aliases, including Devanagari aliases.
3. Score with `difflib.SequenceMatcher` ratio.
4. Best score ≥ 0.85 and the runner-up at least 0.05 lower → `matched`.
5. Two or more entries ≥ 0.85 within 0.05 of each other → `ambiguous`; return up to four options; raise `name_ambiguous`.
6. Otherwise → `unmatched`; raise `name_unmatched`.
7. Two list entries with the same normalised brand name (a real collision: one brand name, different drugs) are always `ambiguous`, whatever the score.
8. When the spoken strength is not among the list entry's known strengths, keep the match and add nothing. The reader does not judge strengths.
9. On `matched`, if the item has an amount but no unit, set `unit` from the entry's form (tablet, capsule; for syrup use `ml` only if the amount was said with it, otherwise leave empty) and set `unit_source` to `list`. If `form` is empty, set it from the entry. Nothing else is filled from the list.

## 7. Test fixtures

Each row is a required test. "—" means empty. Unlisted fields are empty or false.

| # | Input | Expected items | Flags | Unused |
|---|---|---|---|---|
| F1 | `Pan 40 ek goli subah khali pet 5 din.` | name `Pan 40`; strength `40`; amount 1 tablet; morning; empty_stomach; 5 days | none | none |
| F2 | `Azee 500 ek goli raat khane ke baad 3 din.` | name `Azee 500`; amount 1 tablet; night; after; 3 days | none | none |
| F3 | `Pan 40 ek goli subah khali pet 5 din. Azee 500 ek goli raat khane ke baad 3 din.` | two items as F1 and F2, numbered 1 and 2 | none | none |
| F4 | `Crocin 650 ek goli bukhar ho to, din mein teen se zyada nahi.` | amount 1 tablet; as_needed; reason fever; max_per_day 3 | none | none |
| F5 | `Telma 40 1-0-0 roz.` | amount 1; morning; continue; reader leaves unit —; after matching, unit tablet with `unit_source` `list` | none after matching | none |
| F6 | `Glycomet 500 BD khane ke baad continue.` | morning and night; after; continue | `amount_missing` | none |
| F7 | `Augmentin 625 one tablet twice a day after food for 5 days.` | amount 1 tablet; morning and night; after; 5 days | none | none |
| F8 | `Ascoril syrup 10 ml teen baar 5 din.` | form syrup; amount 10 ml; morning, afternoon, night; 5 days; strength — | none | none |
| F9 | `Montair LC ek goli sone se pehle 10 din.` | name `Montair LC`; amount 1 tablet; night; bedtime; 10 days | none | none |
| F10 | `Amlong 5 aadhi goli subah roz.` | strength `5`; amount 0.5 tablet; morning; continue | none | none |
| F11 | `पैन 40 एक गोली सुबह खाली पेट 5 दिन।` | as F1, with `name_heard` in Devanagari and matched to Pan 40 | none | none |
| F12 | `Folitrax 10 hafte mein ek baar somvar ko.` | special true; amount — | `special_schedule` | none |
| F13 | `Shelcal 500 ek goli dopahar khane ke baad 1 mahina.` | amount 1 tablet; afternoon; after; 30 days | none | none |
| F14 | `Zifi 200 1-0-1 khane ke baad 5 din.` | amount 1; morning and night; after; 5 days; unit tablet from list after matching | none after matching | none |
| F15 | `Pan 40 ek goli subah khali pet.` | as F1 without duration | `duration_missing` | none |
| F16 | `Pan 40 ek goli subah 5 din, thanda paani mat dena.` | amount 1 tablet; morning; 5 days | none | `thanda paani mat dena` |
| F17 | `Dolo 650 ek goli OD 3 din.` | amount 1 tablet; 3 days; no slots | `timing_missing` | none |
| F18 | `Asthalin inhaler 2 puff subah shaam roz.` | form inhaler; amount 2 puff; morning and evening; continue | none | none |
| F19 | `Calpol 5 ml din mein teen baar 3 din.` | amount 5 ml; form syrup; strength —; morning, afternoon, night; 3 days | none | none |
| F20 | `Namaste, kaise hain aap.` | no items | none | whole text |
| F21 | `Becosules ek capsule subah 1-0-1 15 din.` | amount 1 capsule; 15 days; no slots, because the slot word and the pattern contradict | `timing_missing` | none |
| F22 | `Omez 20 ek goli khane se pehle subah 2 hafte.` | amount 1 tablet; morning; before; 14 days | none | none |
| F23 | `Glycomet 500 2-0-1 roz.` | morning and night; amount —; continue; special true | `special_schedule` | none |
| F24 | `Xyzolam 1-0-1 5 din.` | amount 1; morning and night; 5 days; unit — (name unmatched, so nothing fills it) | `unit_missing`, `name_unmatched` | none |
| F25 | `Glycomet 500 do baar subah aur shaam khane ke baad roz.` | morning and evening; after; continue | `amount_missing` | none |

Name-matching fixtures (against the seed list in `docs/architecture/seed-data.md`):

| # | Heard | Expected |
|---|---|---|
| M1 | `Pan 40` | matched, Pan 40, Pantoprazole |
| M2 | `Pen 40` | matched, Pan, through the alias `Pen` |
| M3 | `Azi 500` | matched, Azee, through the alias `Azi` |
| M4 | `Xyzolam 3` | unmatched, `name_unmatched` |
| M5 | `Alpha`, against a two-entry test list `Alphax` and `Alphay` | ambiguous; both returned as options; `name_ambiguous` |
| M6 | `Linamac`, against a test list holding two entries both named `Linamac` with different generics | ambiguous by rule 7 |

M5 and M6 use small lists defined inside the test, not the seed list.

## 8. Known limits (state these in the root README)

- The name must come first in each medicine's sentence.
- Only the listed vocabularies are understood. Regional words outside them appear as unused.
- Different amounts at different times for one medicine ("2 in the morning, 1 at night") are marked special; the patient is told to ask their doctor or chemist.
- Marathi, Bengali and other input languages are not read by the rules. Only the output is multilingual.
