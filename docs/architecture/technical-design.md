# Technical design

## 1. Overview

One FastAPI service serves the web card pages (the doctor's speaker app and the patient page), the web card JSON API under `/api` and the phone app's voice API under `/api/v2`. State lives in Postgres when `DATABASE_URL` is set and in one SQLite file otherwise. Outside services are Sarvam (speech to text, hosted voices, translation of stored drug facts), OpenRouter (the agent model and prescription and pack photo reading) and Expo push; each is optional and has a fallback that needs no key.

```mermaid
flowchart LR
  DB["Doctor browser<br/>web card"]
  PB["Patient browser<br/>patient page"]
  PH["Phone app<br/>Expo, mobile/"]

  subgraph SVC["FastAPI service (app/main.py)"]
    WEB["Web card API /api<br/>and pages /c, /k"]
    V2["Voice app API /api/v2<br/>app/api_v2.py"]
    subgraph TURN["Voice turn pipeline (app/agent)"]
      T1["1. Pending question first"]
      T2["2. Rules and signals"]
      T3["3. One checked AI answer"]
      T4["4. Verifier"]
      T5["5. Fixed patterns and<br/>vetted drug facts"]
    end
    RD["Reader, matching,<br/>sentences"]
    DOM["Domain rules<br/>schedule, doses, stock"]
    SW["Sweeper"]
  end

  ST[("Storage<br/>Postgres or SQLite")]
  SAR["Sarvam<br/>speech and translation"]
  OR["OpenRouter<br/>agent model, photo reading"]
  EXP["Expo push"]

  DB --> WEB
  PB --> WEB
  PH --> V2
  WEB --> RD
  WEB --> ST
  V2 --> T1
  T1 --> T2 --> T3 --> T4 --> T5
  T5 --> DOM
  DOM --> ST
  V2 --> ST
  SW --> ST
  SW --> EXP
  EXP --> PH
  V2 -.-> SAR
  WEB -.-> SAR
  T3 -.-> OR
  V2 -.-> OR

  classDef client fill:#dbeafe,stroke:#1d4ed8,color:#0f172a
  classDef api fill:#dcfce7,stroke:#15803d,color:#0f172a
  classDef step fill:#fef9c3,stroke:#a16207,color:#0f172a
  classDef core fill:#ede9fe,stroke:#6d28d9,color:#0f172a
  classDef store fill:#fee2e2,stroke:#b91c1c,color:#0f172a
  classDef ext fill:#e5e7eb,stroke:#374151,color:#0f172a
  class DB,PB,PH client
  class WEB,V2 api
  class T1,T2,T3,T4,T5 step
  class RD,DOM,SW core
  class ST store
  class SAR,OR,EXP ext
```

Dotted arrows are optional outside calls. The sweeper runs as a loop inside the service (`RUN_SWEEPER=1`) or when `POST /api/v2/internal/sweep` is called. The turn pipeline is described in section 15.

## 2. Operating modes

Mode is decided per feature at start-up from environment variables. There is no global switch.

| Feature | No key (default) | Key present |
|---|---|---|
| Reading dictated text | Rule-based reader | Same. The model reader in section 6 is designed but not built (D18); `OPENROUTER_API_KEY` only serves the phone app (D37) |
| Speech output | Browser `speechSynthesis` on the device | Server proxy to hosted voices, with sentence-level cache; browser voices remain the fallback |
| Speech input | Flow or typing; browser `SpeechRecognition` button if the browser has it | Same |

`GET /api/config` tells the front end which features are keyed. The front end shows a small "key not set" note beside any keyed feature that is off. It never hides the feature's no-key path.

## 3. Repository layout

```
/
  README.md
  Dockerfile, docker-compose.yml   # one container; data volume at /data
  render.yaml, vercel.json         # hosting configs (Render with Postgres, Vercel)
  requirements.txt, requirements-dev.txt
  pytest.ini
  .env.example
  app/
    main.py            # FastAPI app: web card routes, pages, middleware, lifespan
    api_v2.py          # /api/v2 routes for the phone app
    config.py          # environment reading, feature availability
    store.py           # storage: Postgres if DATABASE_URL is set, else SQLite
    reader.py          # rule-based reader for dictated text (pure)
    vocab.py           # word tables used by the reader
    matching.py        # drug list loading and fuzzy matching (pure)
    pipeline.py        # reader then drug matching
    sentences.py       # patient sentences from fixed patterns (pure)
    printview.py       # printed picture slip
    qr.py              # QR SVG
    stt.py             # Sarvam speech to text
    tts.py             # Sarvam hosted voices with per-line cache
    openrouter.py      # one OpenRouter chat call, shared by the agent and photo reading
    push.py            # Expo push client
    sweeper.py         # periodic sweep: stale doses, alerts, pushes
    agent/             # voice turn logic
      turn.py          # one turn: pending question, then intent handler
      rules.py         # keyword router, yes/no, numbers, cancel
      rules_words.json # words the router matches
      answer.py        # one structured model call (action and fact ids)
      verify.py        # checks the model answer against the database and the caller's words
      replies.py       # builds spoken lines from fixed patterns
      facts.py         # stored drug facts in the patient's language
      memory.py        # short conversation memory
      language.py      # reply language from what was spoken
      chatfilter.py    # keeps a model chat line only if it is safe
      dictation_ai.py  # reads a dictated prescription with the agent model
      stock_ai.py      # reads pill counts said by the patient
      rx_questions.py  # guided questions for missing prescription fields
    ocr/               # prescription and pack photo reading
      __init__.py      # read_image(kind, bytes, mime)
      openrouter.py    # vision model through OpenRouter
      fixture.py       # canned results for tests and runs with no key
      fusion.py        # merges dictation with the photo, keeps conflicts
      prompts.py, schemas.py, errors.py
    domain/            # pure rules, no storage and no clock reads
      schedule.py      # doses a medicine produces and when they fall
      doses.py         # due, unconfirmed and too-old doses
      stock.py         # pill counts
      escalation.py    # when the guardian is told
    patterns/          # fixed sentences: hi, mr, en, bn
      agent/           # voice reply sentences: hi, mr, en, bn
    data/
      drugs.csv
      flow-dictionary.csv
      drug_facts.json  # vetted, translated drug facts
    fixtures/ocr/      # sample photo results (demo_prescription, demo_pack)
    static/            # web card front end
      index.html, app.js   # speaker app (dictate, review, hand-off)
      card.html, card.js   # patient page (card, self-check, doctor view)
      notfound.html, print.js
      common.js        # helpers shared by the pages
      base.css, app.css, card.css, print.css
      fonts/, icons/
  mobile/              # Expo phone app (see section 15)
    app/               # screens: index, onboarding, pair, settings, _layout
    src/               # api, camera, components, home, notify, state, voice, config.ts
    assets/images/
    scripts/           # contract-check.ts, logic-check.ts
    patches/           # package patches
    app.config.ts, app.json, package.json, tsconfig.json
    ios/, android/     # generated native projects (git-ignored)
  scripts/
    translate_facts.py # fills drug_facts.json translations with Sarvam Translate
  tests/
    test_*.py          # unit, API, turn and scenario tests
    scenarios/         # config-driven voice scenarios (JSON)
    fixtures/ocr/      # photo results used by tests
    ui/overlap-check.js
    api_support.py, llm_support.py, scenario_support.py, turn_support.py, conftest.py
  docs/
    README.md
    api/               # openapi.yaml (the /api/v2 contract)
    architecture/      # technical-design, voice-app, decisions, ai-assistant, module-interfaces, patient-messages, reader-spec, seed-data
    product/           # product-brief, ux-spec, language-templates
    testing/           # test-plan, manual-checks
    screenshots/       # web/, mobile/
    pitch/             # pitch decks (PDF)
```

## 4. Data model

### 4.1 Medicine item

The single structure passed between reader, review screen, storage and sentence assembly.

| Field | Type | Meaning |
|---|---|---|
| `n` | integer | Position on the card, starting at 1 |
| `name_heard` | string | Name exactly as dictated, including strength if spoken with it |
| `name_matched` | string or null | Brand name from the drug list |
| `generic` | string or null | Generic composition from the drug list |
| `match_status` | `matched`, `ambiguous`, `unmatched` | Result of name matching |
| `match_options` | list of strings | Candidates when `ambiguous` |
| `strength` | string or null | For example `40`, `500 mg` |
| `form` | `tablet`, `capsule`, `syrup`, `drops`, `ointment`, `inhaler`, `injection`, `other`, or null | |
| `amount` | number or null | Per dose. `0.5`, `1`, `1.5`, `2`, `10` |
| `unit` | `tablet`, `capsule`, `ml`, `spoon`, `drops`, `puff`, `application`, or null | |
| `unit_source` | `said`, `list`, `speaker`, or null | `said`: dictated. `list`: filled from the drug list after a match; shown to the speaker with a "from list" tag. `speaker`: picked on the review screen |
| `slots` | object of four booleans: `morning`, `afternoon`, `evening`, `night` | Times of day |
| `bedtime` | boolean | True when the speaker said "before sleep"; implies `night` |
| `food` | `empty_stomach`, `before`, `after`, `with`, or null | |
| `duration_days` | integer or null | |
| `continue` | boolean | True when the speaker said to keep taking it with no end date |
| `as_needed` | boolean | True for "only when needed" |
| `as_needed_reason` | `fever`, `pain`, `acidity`, `cough`, `vomiting`, or null | Closed list |
| `max_per_day` | integer or null | Only with `as_needed` |
| `special` | boolean | True when the schedule cannot be expressed by the patterns |
| `source_text` | string | The segment of dictated text this row came from |
| `flags` | list of flag codes | See 4.2 |
| `not_said` | list of field names | Fields the speaker explicitly marked as "not said" on the review screen |

### 4.2 Flag codes

| Code | Raised when | Blocks Confirm |
|---|---|---|
| `amount_missing` | No amount found and `special` is false | Yes, until filled or marked "not said" |
| `unit_missing` | Amount is set but no unit was said and none could be taken from a matched drug-list entry | Yes, until the speaker picks a unit |
| `timing_missing` | No slot set, and `as_needed` and `special` are false; also when a dose pattern and slot words contradict | Yes |
| `duration_missing` | No duration, `continue` false, `as_needed` false | Yes |
| `name_ambiguous` | Two or more close drug-list matches | Yes, until one is chosen |
| `name_unmatched` | No drug-list match | No. Shown as "spelled as heard" |
| `readers_disagree` | Keyed mode only: model and rules gave different values for a field | Yes, until the speaker picks one |
| `special_schedule` | Weekly, alternate-day, tapering, sliding or other unsupported schedule words found | No. Row is spoken as "ask your doctor or chemist" |

A field marked "not said" is stored as empty and its sentence is simply left out for the patient.

### 4.3 Card

| Field | Type | Meaning |
|---|---|---|
| `id` | string | 22-character URL-safe random token. This is the only access control for the patient page |
| `short_code` | string | 6 digits, unique among stored cards |
| `created_at` | ISO 8601 UTC timestamp | |
| `source_text` | string | Full original dictated text |
| `language` | `hi`, `mr`, `en`, `bn` | Patient language |
| `source` | `clinician`, `family_confirmed`, `family_unconfirmed` | Who entered the card and whether it was read back. Self-declared; the app has no accounts and cannot verify it |
| `private` | boolean | Private card. See 4.5 |
| `handoff` | `link` or `play_only` | `play_only` cards get no short code and no QR code. See 4.5 |
| `items` | list of medicine items | As confirmed |
| `reader_mode` | `rules` or `rules+model` | |
| `edits` | integer | Speaker edits before Confirm |
| `seconds_to_confirm` | integer | |
| `clinic_name` | string or null | Optional, set by an environment variable, shown on the doctor view only. Applied only to cards whose source is `clinician` |

### 4.4 SQLite tables

| Table | Columns |
|---|---|
| `cards` | `id` primary key, `short_code` unique, `created_at`, `language`, `source`, `source_text`, `items_json`, `reader_mode`, `edits`, `seconds_to_confirm` |
| `events` | `id` autoincrement, `card_id`, `kind` (`play_all`, `play_item`, `check`), `item_n`, `correct` (0, 1 or null), `created_at` |
| `tts_cache` | `key` primary key (hash of language, voice and sentence text), `audio` blob, `mime`, `created_at` |

Tables are created at start-up if absent. The database file lives at `${DATA_DIR}/bolparchi.db`. The `cards` table also holds `private` (0 or 1) and `handoff`; `short_code` is null for `play_only` cards.

### 4.5 Private and play-only cards

**Private card.** Applied on the server at creation, before anything is stored:

- In every item, `name_heard`, `name_matched`, `generic`, `match_options`, `strength` and `source_text` are blanked.
- The card's `source_text` is stored empty.
- Sentence assembly uses the "number only" first line. No name is spoken.
- `GET /api/cards/{id}` therefore cannot return a name; there is nothing to return.
- The doctor view is not offered for a private card.

The names are discarded, not hidden. The schedule, numbers and source remain.

**Play here only.** No `short_code` is issued and the QR endpoint returns 404. The card can still be fetched by its id, which only the speaker's browser holds, so it can be played and printed there.

**Every card.** The HTML title of the patient page is the fixed word "BolParchi". No medicine name appears in a title, a URL, link-preview tags or share text.

## 5. API

All bodies are JSON. Errors use `{ "error": { "code": "...", "message": "..." } }` with a suitable HTTP status.

| Method and path | Purpose | Request | Response |
|---|---|---|---|
| `GET /health` | Liveness | none | `{ "ok": true }` |
| `GET /` | Speaker app | none | `index.html` |
| `GET /c/{id}` | Patient page | none | `card.html`; 404 page if the card does not exist |
| `GET /c/{id}/print` | Printed picture slip | none | A print-ready page: black on white, one page for up to six medicines, no scripts needed to render. Includes the QR code unless the card is `play_only` |
| `GET /k/{short_code}` | Open by 6-digit code | none | Redirect to `/c/{id}`; 404 if unknown |
| `GET /api/config` | Feature availability | none | `{ "reader_model": bool, "hosted_tts": bool, "languages": [ { "code", "name_native", "reviewed": bool } ] }` |
| `POST /api/parse` | Read dictated text | `{ "text": string }` | `{ "items": [item], "unused": [string], "reader_mode": string }` |
| `GET /api/drugs?q=` | Name suggestions for manual edit | query string | `{ "results": [ { "brand", "generic" } ] }`, at most 8 |
| `POST /api/preview` | Lines for the check before Confirm. Stores nothing | `{ "items", "language", "source" }` | `{ "opening": { "text", "english" }, "medicines": [ { "n", "lines": [ { "text", "english" } ] } ] }` |
| `POST /api/cards` | Create a confirmed card | `{ "source_text", "items", "language", "source", "private": bool, "handoff", "confirmed": true, "edits", "seconds_to_confirm" }` | `{ "id", "short_code" (null when play-only), "url" }` |
| `GET /api/cards/{id}` | Card for the patient page | none | `{ "id", "short_code", "created_at", "language", "source", "opening": string, "closing": string, "items", "sentences": [ { "n", "lines": [string] } ], "check": [ { "n", "question": string, "answer_slots": [string] } ], "source_text" }` |
| `GET /api/cards/{id}/qr.svg` | QR code of the card URL | none | SVG |
| `GET /api/cards/{id}/audio?n=` | Hosted audio for one medicine, or the whole card when `n` is absent | none | Audio bytes; `503` with code `key_not_set` when hosted speech is off |
| `POST /api/cards/{id}/events` | Record a play or self-check result | `{ "kind", "item_n", "correct" }` | `{ "ok": true }` |

Rules for `POST /api/cards`:

- Reject unless `confirmed` is exactly `true`.
- Re-validate on the server: any item carrying a blocking flag whose field is neither filled nor listed in `not_said` causes a `422`.
- Reject unknown languages.
- Reject a missing or unknown `source`.

Rule for `POST /api/preview`: each line's `text` and `english` are produced by calling sentence assembly twice on the same item, once in the patient language and once in English. They are never produced by translating one into the other.
- Limit `items` to 12 and `source_text` to 2,000 characters.
- Sentences are assembled on the server at read time from the stored items, never accepted from the client.

## 6. Reading pipeline

1. Normalise the text (see `docs/architecture/reader-spec.md` section 2).
2. Split into segments, one per medicine.
3. Run the rule-based reader on each segment to produce an item and a list of unused words.
4. Match the name against the drug list.
5. Raise flags.
6. Keyed mode only (designed, not built; D18): send the same text to the language model with a strict output schema matching section 4.1. Compare field by field with the rule result. Where they differ, keep the rule value, attach the model value as an alternative and raise `readers_disagree` for that field. Where the rule value is empty and the model has one, show the model value as a suggestion that the speaker must accept by tapping; it is not filled in silently.
7. Return items, unused words and reader mode.

The model is given this instruction in substance: copy only what is present in the text; leave any field not stated empty; never infer a dose, frequency or duration; return nothing outside the schema. A model failure, timeout over 6 seconds or invalid output falls back to the rule result with no error shown beyond a small note.

## 7. Sentence assembly

- Input: one item and a language code. Output: an ordered list of short lines.
- Lines come only from the pattern files in `app/patterns/`, defined in `docs/product/language-templates.md`.
- Order of lines: number and name; amount and times; food; duration or continue; as-needed and daily limit.
- A field that is empty and listed in `not_said` produces no line.
- An item with `special` true produces exactly two lines: number and name, then the fixed "ask your doctor or chemist" line.
- The spoken name is the drug list's `spoken` form for that language when present; otherwise `name_heard` unchanged.
- The same function output is used for display text and for speech.
- A second function returns the card's opening line for a language and a `source`, and its closing line. Both come from `docs/product/language-templates.md` section 6.

## 8. Speech output

### 8.1 Browser voices (default)

- The patient page and the hand-off screen call `speechSynthesis` with the card's lines.
- Voice choice: first installed voice whose language tag matches (`hi-IN`, `mr-IN`, `en-IN`, `bn-IN`). For Marathi, fall back to a Hindi voice if no Marathi voice is installed, since the script is shared. For Bengali there is no fallback.
- Rate 0.85. Each line is a separate utterance, with a short pause between medicines.
- If no suitable voice exists, the page shows the text and day strips and a note in the patient's language that sound is unavailable on this phone.
- **VERIFY:** which voices real Android phones and desktop browsers ship. Browsers may load the voice list late; wait for the `voiceschanged` event. Some mobile browsers require a user tap before speaking.

### 8.2 Hosted voices (keyed)

- The server joins a medicine's lines, looks up the cache by hash, and on a miss requests audio in native script at slow pace, then stores it.
- The front end tries `GET .../audio` first; on any failure it falls back to browser voices.
- In the v2 app the turn starts synthesis for every reply line while it builds the reply (3 worker threads, line 1 first); `GET /api/v2/audio/{key}` waits for a running synthesis of the same line rather than starting another, and the daily character cap is reserved atomically; the worker pool stops at shutdown (D54).
- A request limit of 2,500 characters applies to one known provider; one medicine's lines are far below this.

## 9. Speech input

- Primary: Wispr Flow types into the focused field. The app does nothing special; the field must be a plain `textarea`, focused on load, with no input masking, no auto-formatting and no scripts that rewrite its value while Flow is typing.
- Fallback: a microphone button uses the browser's `SpeechRecognition` (`hi-IN`) where present and appends its result to the field. Hide the button where the API is absent.
- Typing always works.

## 10. Configuration

| Variable | Default | Purpose |
|---|---|---|
| `PORT` | `8000` | Listening port |
| `DATA_DIR` | `/data` | Folder for the SQLite file |
| `PUBLIC_BASE_URL` | empty | Base URL used in QR codes. When empty, use the scheme and host of the incoming request |
| `OPENROUTER_API_KEY` | empty | Turns on the phone app's AI answer and photo reading (not used by the web card reader, which is rule-based) |
| `OPENROUTER_BASE_URL`, `AGENT_MODEL`, `OCR_MODEL`, `OCR_PROVIDER`, `OCR_FIXTURE_DEFAULT` | see `.env.example` | Phone app model names (`AGENT_MODEL` is the answer model), provider choice and the sample-photo fallback for runs with no key |
| `SWEEP_SECRET`, `RUN_SWEEPER`, `SWEEP_INTERVAL_S`, `MISSED_ALERT_THRESHOLD`, `LOW_STOCK_DAYS` | see `.env.example` | Phone app guardian alerts |
| `SARVAM_API_KEY` | empty | Enables hosted voices |
| `CLINIC_NAME` | empty | Optional name shown on the doctor view of cards entered at the clinic |

## 11. Docker

- One service named `app`, built from the repository's `Dockerfile`, publishing `8000:8000`, with a named volume mounted at `/data`.
- Pass optional variables with empty defaults so that a missing `.env` file is not an error. Do **not** use `env_file` pointing at a file that may not exist.
- Base image: a slim Python 3.12 image. Install only `requirements.txt`. Run as a non-root user. Start Uvicorn bound to `0.0.0.0`.
- Add a health check that calls `/health` using Python itself; slim images do not include `curl`.
- Nothing is downloaded at run time. No fonts, scripts or styles from the internet.

## 12. Security and privacy

- Card ids come from a cryptographically secure generator. Card pages send `noindex` and a strict referrer policy.
- The 6-digit code is a convenience in the clinic. Rate-limit `/k/{short_code}` per address to slow guessing.
- All text from the speaker is treated as untrusted: insert into pages as text, never as HTML.
- No cookies, no local storage of medical content, no third-party requests from any page. The only value kept in local storage is the device's choice of "doctor" or "family".
- Request bodies are size-limited. `/api/parse` is rate-limited per address.
- Logs must not contain dictated text or card contents.
- The speaker is told on the dictation screen not to say the patient's name.
- `source` is a declaration, not an authenticated fact. Never present a card as verified by a named doctor.

## 13. Error handling

| Situation | Behaviour |
|---|---|
| Empty text | Stay on the dictation screen with a plain prompt |
| Reader finds no medicines | Show the text back with everything listed as "not used" and offer to add a row by hand |
| Model call fails | Use the rule result; small note "smart reading unavailable" |
| Hosted speech fails | Browser voices |
| No voice on device | Text and day strips, with the note described in 8.1 |
| Card not found | Simple page in Hindi and English saying the card was not found |
| Database write fails | Tell the speaker the card was not saved; nothing is shown to the patient |

## 14. Performance targets

| Step | Target |
|---|---|
| Rule-based parse | Under 200 ms |
| Card creation | Under 300 ms |
| Patient page first load on a slow phone connection | Under 150 KB total, usable within 3 seconds |
| Start of browser speech after tapping Play | Under 1 second |

## 15. The v2 phone app

Everything above describes the web card, which is unchanged. The phone app in `mobile/` talks to the same FastAPI process under `/api/v2`. Full design: `docs/architecture/voice-app.md`. Contract: `docs/api/openapi.yaml`. Decisions: `docs/architecture/decisions.md` D19 onward.

**Turn pipeline.** One endpoint, `POST /api/v2/turn`, takes audio, a device transcript or up to 6 images. Order: bearer token to device and patient, speech to text (Sarvam when `SARVAM_API_KEY` is set, asking it to detect the language, else the device transcript), then the reply language check (it switches to the spoken language past a stability guard and returns `language`, D59), then either the open pending question (a yes, a no, a dictation, a photo or a number) or intent routing, then a deterministic handler. A pending is the one open question the app is waiting on for a patient. The add-medicine steps (dictation, photo, regimen read-back, stock count, stock size, stock read-back) form a locked flow (D61): while one is open nothing reaches the router or the answer model, a question or another request gets a short hold line and the step is asked again, cancel leaves the flow, and urgent words still go out over every step except a dictation that names a medicine. A spoken correction at a read-back is applied before the hold. Flow steps expire after 900 s, other pendings after 300 s. Routing first runs `rules.signals`; when `rules.rules_only` is true the rules answer with no model call (D57). Otherwise, when `OPENROUTER_API_KEY` is set, `answer.answer` makes one structured call (OpenRouter `response_format` JSON schema, strict, 4 s cap) that returns an optional action plus reply parts; any failure falls back to the keyword rules router in four languages. `verify.verify` then replaces medicine ids, slot, time and taken with system values and keeps only fact ids of the patient's medicines. The existing handler builds the lines from fixed sentence patterns, and stored translated drug facts (`app/data/drug_facts.json`, loaded by `app/agent/facts.py`) are spoken beside them. Model free text is spoken only beside a fact, after the chat filter. A clinical question with no stored fact gets a fixed ask-the-doctor line and an offer to tell the family (D58). The response carries lines, an action for the phone (listen, open camera, confirm), a state version and debug info. Lines are spoken by hosted voice (`GET /api/v2/audio/{key}`, which only plays text the server wrote) or by the phone's own voice. Each turn that had speech and a reply also stores that exchange in short conversation memory (`conversation_turns`: the last 6 exchanges per device and patient, kept 30 minutes; D57).

**Storage.** New tables beside cards, events and the voice cache: patients, devices (token stored hashed), pairing codes, medicines, dose events, stock, stock events, pending actions (one open question per patient, 5 minute expiry, 15 minutes for the add-medicine flow, D61), alerts, recordings, spoken lines, conversation turns (short memory, D57). Same SQLite or Postgres choice as the web card.

**Per-medicine dose times (D64).** A medicine's own times are kept in its item JSON as `times` (slot to `HH:MM`), set by `PATCH /api/v2/medicines/{id}` (`Store.set_medicine_times`) or by the voice tool `set_medicine_time` after a spoken yes. `Store.list_doses` copies a medicine's `times` onto each dose row; `schedule.dose_datetime` and `slot_datetime` then use that time for the slot when present and the patient's `slot_times` otherwise. Everything that asks when a dose is due (the due window, the sweep, alert counts, `what_now`, the `GET /today` states) goes through those two functions, so a medicine's own time moves only its own doses. `doses.next_doses` picks the next group of doses by effective time for `what_now.next`. `GET /today` adds `next` per slot and `strength`, `time` and `state` per dose; the dose `time` is set only when the medicine has its own time, so the phone shows a period alone otherwise. Spoken replies carry a line `At 9:30 AM.` only for such a medicine. A time must fall inside its period (D66): `schedule.period_of` and `fit_times` check voice times, `PATCH` returns 422 otherwise, and `GET /today` marks a pending dose whose time has gone by with `passed`.

**Sweeper.** A function run by `POST /api/v2/internal/sweep` (header `X-Sweep-Secret`, route off when `SWEEP_SECRET` is empty) and, when `RUN_SWEEPER=1`, by a loop inside the server. It marks stale doses missed, raises missed-dose and low-stock alerts, and sends Expo pushes (`sweeper.send_pushes`, which a patient message turn also calls at once, D51; on a long-running host that call runs after the reply through `BackgroundTasks`, on Vercel inline, D53). Patient message alerts (`doing_well`, `medicine_out`, `unwell`, `need_help`) are created by the turn, not the sweep; urgent ones push with priority `high`. Alerts can also be polled with `GET /api/v2/alerts`, which a patient device may read too (the patient screen shows them as an in-app banner), and every new alert bumps the state version so the phone refreshes (D61). Outbound calls (agent, photo reading, speech to text, hosted voice, push) share one keep-alive `httpx.Client` built in `create_app` and closed at shutdown (D53). A countable medicine with no stock added yet raises no low-stock alert; `GET /api/v2/medicines` marks it `stock_added: false` with a null `days_left` (D50).

**Providers.** Speech to text: Sarvam. Voice out: Sarvam Bulbul, cached per line, with the phone voice as fallback. Answer model and photo reading: OpenRouter. Push: Expo. Each has a fake in tests.

**No-key mode.** With no keys the whole app still works: device speech recognition, the keyword router, the fixture photo reader (canned results from `app/fixtures/ocr`, searched first, then `tests/fixtures/ocr`; `OCR_FIXTURE_DEFAULT=1` makes any unknown photo read as a sample, only for trying the app with no key) and phone voices. Each keyed feature turns on by itself when its key is set.

**Guided questions (D62).** After the photo step, `rx_questions.next_question` asks for each empty field (name, amount, times, food, days) once, in the `rx_missing` pending inside the locked flow; answers only fill gaps (`rx_questions.fill_gaps`), then the list is read back with strengths and confirmed.

**Prescription by voice (D60).** With an OpenRouter key the dictation is read by the agent model (translated to English, each medicine listed as said), then matched and flagged like a photo; a count per day with no times fills the usual morning, afternoon, evening and night slots for the patient to confirm; at the confirm step a spoken correction (also after a yes or no) is applied by the agent model, patching only the changed fields, and read back again; with a key a bare no asks what to change instead of discarding the list, without a key it cancels; the photo step asks first and the phone offers Camera and Upload. After the regimen is saved the app moves on to the stock step (D61): it asks what the patient has at home, reads speech through `stock_ai` (one strict schema call with the open medicine ids as the allowed values; without a key the number near each name) and photos (several in one turn, one pack per matched photo, expiry read back but not stored), asks the strip size when no photo or word gives it (the drug list has none, so it is never guessed), reads the counts back and saves them after a yes. After a new prescription the saved count sets the stock to what is at home; when the patient asks to add stock (`start_add_stock`), the step carries `add` in its pending payload, asks `stock.ask_add`, reads back `stock.readback_add_line` and adds the count (D67). Only tablets and capsules are counted; other medicines get a not-counted line. The same step opens for the add-stock request. The talk button is tap to start, tap again to send; a tap while the app speaks stops the voice and starts listening in the same tap.

**Phone screens (D61).** Onboarding always creates a patient device. The patient screen holds an in-app alert banner (read from `GET /api/v2/alerts`); push notifications still go only to paired guardian phones. Settings no longer offers family options, so pairing a second phone is not offered in the app for now (D65).

**Phone voice loop.** The silent-mode audio setting is applied once at app start and again only on the first reply after a listen (listening can reset the iOS audio session). Microphone permission is requested on a manual press and skipped on auto-listen follow-ups once granted. The recording is kept and uploaded only when `GET /api/v2/config` reports `stt: sarvam`; in device mode the server ignores audio anyway. Hosted reply lines are prefetched (players for up to 3 upcoming lines are created ahead) and played strictly in order; stopping releases every created player, and a line whose audio fails falls back to the phone voice.
