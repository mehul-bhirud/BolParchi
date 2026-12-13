# BolParchi AI assistant with vetted drug facts: design

Status: approved by the user on 13 Dec 2026. Built: drug facts, signals and memory, and the AI answer mode (structured answer, verifier, renderer, ask the doctor and offer, pending interrupt; see D58 in `docs/DECISIONS.md`). Still planned: language auto-detect. Plan: `docs/superpowers/plans/2026-12-13-ai-assistant.md`.

## Intent and why

The patient should be able to talk to BolParchi like a real assistant. Follow-ups such as "and the evening one?" should work. So should questions such as "what is Pan for?", "can I take it with milk?" and "I missed my morning dose, what now?". The AI must never invent a medicine, a dose, a time or a medical fact.

This is the credibility pitch: helpful like a chatbot, safe like a pharmacist's leaflet.

Where we are today (built, on main):

- One voice button. Speech to text comes from the phone recognizer or Sarvam.
- A pending-question state machine (yes/no, dictation, photo) answers follow-up replies with no AI.
- A router sends urgent words and simple requests to rules (about 5 ms). Everything else goes to Claude Haiku 5.5 through OpenRouter, which picks one of 12 tools in about 1.0 to 1.4 s (reasoning off, 4 s cap).
- Replies are built only from fixed sentence patterns in four languages (en, hi, mr, bn), stored drug facts, and a short filtered free text spoken only beside a fact.
- Photo reading, check-ins, urgent alerts to the guardian, stock tracking and missed-dose alerts all work.

The gap that motivated this work (now closed by the built answer mode):

- The blind chat line once contradicted the facts ("Well done for taking it" when no dose was due). It is removed.
- Any question outside the 12 tools got "Sorry, I did not understand". Questions now get a stored fact or an ask-the-doctor line.
- There was no conversation memory. The last 6 exchanges are now kept and passed to the AI.

## Goals, non-goals, anti-goals

Goals:

- Answer common medicine questions from a vetted facts table, in the patient's language.
- Understand follow-ups through short conversation memory.
- Keep the fast path fast: simple and urgent requests stay at about 5 ms.
- Keep every number, name and medical statement traceable to our database or to a vetted fact.

Non-goals:

- General medical advice, diagnosis, interaction checking beyond the table, or dose changes.
- A free-form chatbot. The AI picks and arranges; it does not author medical content.
- Reviewed clinical translations. Translations are machine made and labelled as such until a person reviews them.

Anti-goals (outcomes we refuse to ship):

- An AI that sounds helpful but states a wrong dose.
- Facts that drift from their source (every fact carries its source and checked date, and a fact is read from the store, never retyped by the AI).
- A demo that burns the Sarvam budget (translation happens once at build time with a hard cap).

## Approaches

Which knowledge the AI may use:

- A. Own records only (medicines, doses, schedule, stock). Safe, but it cannot say what a medicine is for. Rejected as too thin.
- B. Own records plus a vetted facts table. Chosen. The AI can only point at fact ids (a fact id is a stable key such as `metformin.missed_dose`) and the system speaks the stored sentence.
- C. General AI knowledge. Rejected: confident wrong advice is the exact failure we are avoiding.

Which language the facts are spoken in:

- Translate once at build time with Sarvam Translate and store the result. Chosen. Demo runs cost nothing and the sentence is fixed and inspectable.
- Live AI translation. Rejected: nobody can verify it before the patient hears it.
- English only. Rejected: the patients speak Hindi, Marathi and Bengali.

## Architecture

A turn runs the cheap checks first and calls the AI only when needed.

- Signals are small facts the rules layer finds in the transcript. A strong signal is an exact intent phrase or an urgent word. A weak signal is a medicine name, a slot or time word, a negation, a correction, a day shift or a question word.
- A strong signal on a predefined case with no conflicting weak signal gives a rules-only answer (about 5 ms). This generalises today's rules-first allow-list.
- Built as `rules.signals` and `rules.rules_only`, with short memory in the `conversation_turns` table (one row per exchange, last 6 per device and patient, 30 minutes). See D57 in `docs/DECISIONS.md`.
- Everything else goes to the AI, which receives all the signals.
- Built (D58): the AI answer is one OpenRouter call (Claude Haiku 5.5, reasoning off, strict structured output through `response_format` with a JSON schema, 4 s cap, 300 tokens). Any miss, timeout, cut-off or bad JSON falls back to the rules. Its output is an optional action (tool, medicine ids, slot, time, taken) plus reply parts (short free text, fact ids, medicine references).
- The verifier then checks and the renderer speaks. Critical fields are checked against system values and replaced where they differ. Medicine names and doses come from the database. Facts are read from the stored translation in the patient's language. The free text may not contain digits, number words, medicine names, dose words or time words (the existing chat filter). Actions run through the existing handlers, and anything that saves still needs a spoken yes.
- Clinical questions the table does not cover get a fixed "please ask your doctor" line and an offer to tell the family (patient only). A yes sends a `need_help` alert with the patient's words. These lines are spoken only when the action gave no real answer.
- A question during an open yes/no is answered and the question is asked again with its original expiry. Requests that would save or open another question are held with "please say yes or no".
- When the outcome is "nothing happened", the AI adds no extra text. This replaces the blind chat line.

```mermaid
flowchart TD
    A[Speech to text] --> B{Pending question open?}
    B -- yes, plain answer --> C[Pending state machine: yes, no, dictation, photo]
    B -- no, or a new question --> D[Signal extraction in rules]
    D --> E{Strong signal, no conflict?}
    E -- yes --> F[Rules-only answer, about 5 ms]
    E -- no --> G[AI answer: one call with signals, records, facts, last 6 turns]
    G --> H[Verifier: replace critical fields, filter free text, check fact ids]
    F --> I[Renderer: fixed sentence patterns, stored translations]
    C --> I
    H --> I
    H -- not covered --> J[Ask the doctor line, offer to tell family]
    J --> I
    I --> K[Voice reply]
```

Latency stays as it is. The rules path is about 5 ms. The AI path is one call. Facts and records are input tokens (cheap and fast) and the output stays short.

## Data

The facts table is `app/data/drug_facts.json`, keyed by generic name, covering the generics already in `app/data/drugs.csv` (32, counting combinations). Common ones include paracetamol, pantoprazole, metformin, amlodipine and cetirizine. Specialised ones need extra care: methotrexate is taken once a week, and levothyroxine is taken on an empty stomach.

Fields per medicine: `uses`, `how_to_take`, `missed_dose`, `side_effects`, `urgent_warnings` (the "see a doctor now if" list) and `avoid`.

Each fact holds:

- a stable id like `metformin.missed_dose`
- one short sentence, paraphrased in our own words, never copied
- a source URL (`source_url`)
- combination products may instead point at a part's fact with `same_as`
- a checked date
- translations for hi, mr and bn
- a review status, which starts as "machine translated, not reviewed"

Sources and licences:

- NHS Medicines A to Z, under the UK Open Government Licence. Chosen, with attribution.
- DailyMed, from the US National Library of Medicine, public domain. Chosen.
- Manufacturer leaflets: used only to cross-check, never as the source of a sentence.

## Budget

Sarvam translation (build time only):

- Sarvam lists translation at 2 rupees per 1000 characters, and credits are counted in rupees.
- The user has 80 rupees of credit. The hard cap is 75 rupees, which is about 37,500 translated characters.
- Three target languages means the English source must stay under about 12,500 characters. We aim for under 12,000, about 375 per medicine across the 32 generics.
- Request limits: 1000 characters per call for model `mayura:v1`, 2000 for `sarvam-translate:v1`. Endpoint: POST `https://api.sarvam.ai/translate`.
- The build script counts characters before each call and stops at the cap. It skips facts that are already translated, so a rerun costs nothing.

OpenRouter (live): one AI answer turn costs about 0.0003 dollars. A full demo of a few hundred turns stays at a few cents.

## What is left to the builder

- `sarvam-translate:v1` was picked after one test call. The run cost 71.62 rupees.
- Done: the facts are written and checked by an independent reviewer. Methotrexate weekly dosing and levothyroxine timing were checked. Stored fact text holds time words ("once a week"), so the verifier must not run the number-word filter on it.
- Find a person who reads hi, mr and bn to review the translations. Until then the review status stays "machine translated, not reviewed" and the pitch says so.
- Done: the guardian wording for the offer is "Shall I tell your family you have a question?". The "no" reply reuses "Nothing was saved.", which may want its own line.
- Done: the live check ran 19 calls for about 0.005 dollars (D58).
- Marathi and Bengali suffixed evening forms such as "संध्याकाळची" and "সন্ধ্যারটা" are not yet slot words, so a follow-up using them does not resolve the slot.
- Language auto-detect is still planned and not built.
