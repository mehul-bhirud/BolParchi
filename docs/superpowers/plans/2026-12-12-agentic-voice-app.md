# BolParchi voice app: implementation plan

**For agentic workers:** use superpowers:subagent-driven-development or superpowers:executing-plans; steps use checkbox syntax (`- [ ]`).

**Goal:** Add an Expo phone app with one big voice button (patient and guardian roles), backed by a new `/api/v2` on the existing FastAPI service, that answers "which medicine now?", logs doses, reminds, records prescriptions from dictation plus a photo, tracks stock from pack photos and alerts the guardian. The web app keeps working.

**Architecture:** One turn endpoint runs speech to text, resolves any pending spoken yes/no, picks an intent (LLM tool calling through OpenRouter, or a keyword rules router), runs a deterministic handler and replies with fact lines built only from fixed sentence patterns, plus at most one filtered chat line. Pure domain functions (`app/domain/`) own schedules, doses, stock and escalation. OCR sits behind one `read_image` interface. All state is in the existing SQLite or Postgres store. Full design: the spec below.

**Tech Stack:** Python 3.12, FastAPI 0.165.0, Uvicorn 0.54.0 (existing pins); add `python-multipart` and `httpx` (every hosted model call goes through OpenRouter over HTTP, so there is no Google or Anthropic SDK; pin the current releases from PyPI at build time and record them in `requirements.txt`). Mobile: Expo SDK 58 development build, expo ~58.1.3, react-native 0.88.2, react 19.3.0, expo-router ~58.1.0, expo-dev-client ~58.0.23, expo-speech-recognition 58.2.x, expo-speech ~58.0.4, expo-audio ~58.0.12, expo-image-picker ~58.0.10, expo-image-manipulator ~58.0.16, expo-notifications ~58.1.11, expo-secure-store ~58.0.4, installed with `npx expo install`; Node 22.18 or newer (the `.ts` check scripts need type stripping, on by default from 22.18; older 22.x needs `--experimental-strip-types`).

**Spec path:** `docs/superpowers/specs/2026-12-12-agentic-voice-app-design.md`. API contract: `docs/api/openapi.yaml`.

## Global Constraints

- Medicine names, strengths, amounts, times, counts and stock days come only from fixed sentence patterns built by server code.
- A chat line is dropped if it has any digit (ASCII, Devanagari, Bengali), any number word from `app/vocab.py`, any regimen or drug list name (after `vocab.fold`), or more than 120 characters.
- No regimen, stock change or logged dose is saved without a spoken yes; pending actions expire after 300 seconds and apply once.
- No key mode must fully work: rules router, fixture OCR, device transcript, device voice.
- Every keyed feature switches on by its own env var; `GET /api/v2/config` reports which.
- Notification text never contains a medicine name; audio is never sent as a file to anyone.
- The audio route accepts only a key the server wrote to `spoken_lines`; it never accepts text.
- Every function that needs time takes `now` as an argument; tests inject the clock.
- Tests are functional only: real behaviour through real code paths, fake STT, LLM, OCR, TTS and push clients, one test per behaviour.
- Before writing code that calls any library, consult Context7 for its current API and report what was found; this applies to delegated agents too.
- Comments and docstrings are one or two short lines, never cite spec identifiers, and never narrate history.
- No em-dashes anywhere in code, docs or commit text.
- Commit messages carry no co-author trailer and no tool attribution.
- One native mobile build at a time (disk is tight); `JAVA_HOME=/opt/homebrew/opt/openjdk@17`, `ANDROID_HOME=~/Library/Android/sdk`.
- Mobile Expo versions come from `npx expo install`, never hand edited.

## Config values

| Name | Default | Used by |
|---|---|---|
| `OPENROUTER_API_KEY` | empty (rules router, fixture OCR) | agent, OCR |
| `OPENROUTER_BASE_URL` | `https://openrouter.ai/api/v1` | agent, OCR |
| `AGENT_MODEL` | `anthropic/claude-haiku-5.5` | agent |
| `OCR_MODEL` | `google/gemini-4-hydrogen` | OCR |
| `OCR_PROVIDER` | `auto` (`openrouter`, `fixture`; auto = openrouter when the key is set) | OCR |
| `OCR_FIXTURE_DEFAULT` | `0` (demo only: an unknown photo reads as a sample) | OCR |
| `SARVAM_API_KEY` | empty (existing) | STT and TTS |
| `SWEEP_SECRET` | empty (internal route off) | sweep route |
| `RUN_SWEEPER` | `0` | in process loop |
| `SWEEP_INTERVAL_S` | `300` | in process loop |
| `MISSED_ALERT_THRESHOLD` | `2` | escalation |
| `LOW_STOCK_DAYS` | `3` | escalation |
| `DATA_DIR` | `./data` (existing) | store, recordings |

Fixed values: OpenRouter requests set `provider.require_parameters` so they only reach providers that honour the schema and tool parameters; Expo push URL `https://exp.host/--/api/v2/push/send`, 100 messages per request; Sarvam STT model `saaras:v4`, mode `codemix`, at most 50 keyterms of 64 characters, 30 s per request (audio split into pieces of at most 29 s); pending expiry 300 s; pairing code 600 s; audio upload limit 6 MB, image limit 8 MB, turn request body 40 MB, at most 8 files per turn (audio plus up to 6 images); what-now window 1 h before to 3 h after the slot; retro window 24 h; rolling alert window 48 h; default slot times 08:00, 13:00, 18:00, 21:00 in `Asia/Kolkata`.

## Review Focus

Five inputs most likely to break the build. Each is pinned by a test in the named task.

1. **A chat line that leaks a fact.** Devanagari or Bengali digits, a spelled number ("teen"), a brand spelled differently from the regimen ("Paan" for "Pan"), a 121 character line. Pinned in Task 2.5.
2. **Ambiguous yes/no.** "haan nahi", "nahi nahi theek hai", "ok but no", silence or noise must ask again, never confirm. Pinned in Task 2.6.
3. **Time boundaries.** A night dose asked after midnight, the 24 hour retro cut, the rolling 48 hour count and the once per day alert across the patient's local midnight. Pinned in Tasks 1.4, 1.5 and 3.8.
4. **Fusion silently resolving a conflict.** Voice says "Pan 40", photo says "Pan 20"; a photo only medicine; a medicine with a gap. Pinned in Task 2.3.
5. **Stale or repeated confirmation.** A "yes" after 300 seconds, the same "yes" sent twice (stock added twice), a guardian answering a patient's pending dose, an audio key the server never wrote. Pinned in Tasks 3.4 and 3.7.

## Phase overview

| Phase | Modules | Entry dependency | Runs in parallel with | Exit check |
|---|---|---|---|---|
| P1 Backend domain and storage | store v2, domain, reader fixes | this plan | P2, P4 | `python -m pytest -q` green |
| P2 OCR, fusion, reply patterns | ocr, reply and chat text layer, rules router | this plan | P1, P4 | `python -m pytest -q` green |
| P3 Turn orchestration and API | turn and agents, stt/push/api/sweeper, scenario harness | P1 and P2 merged | P4 (disjoint files, but one native build at a time) | `python -m pytest -q` green with all scenarios; `uvicorn` starts in no key mode |
| P4 Mobile shell | scaffold and API client, voice and home | this plan and `docs/api/openapi.yaml` | P1, P2, P3 | `npx tsc --noEmit` clean, `npx expo-doctor` clean, prebuild succeeds, iOS simulator shows onboarding |
| P5 Mobile features and integration | camera and notify, action wiring and guardian alerts | P3 and P4 merged | none | end to end on simulator and emulator (see Task 5.2) |
| P6 Verification and docs | emulator runs, docs | P5 merged | none | docs checks and `python -m pytest -q` green |

P5 status: verified. `contract-check` passes against the live backend, and the app ran end to end on an Android emulator (patient) and an iOS simulator (guardian).

File ownership (no two parallel phases touch the same file):

| Phase | Owns |
|---|---|
| P1 | `app/store.py`, `app/domain/*`, `app/reader.py`, `app/matching.py`, `app/vocab.py`, `tests/test_store_v2.py`, `tests/test_domain_*.py`, `tests/test_reader.py`, `tests/test_matching.py` |
| P2 | `app/ocr/*`, `app/agent/replies.py`, `app/agent/chatfilter.py`, `app/agent/rules.py`, `app/agent/rules_words.json`, `app/patterns/agent/*`, `app/sentences.py`, `requirements.txt`, `tests/fixtures/ocr/*`, `tests/test_ocr_*.py`, `tests/test_fusion.py`, `tests/test_chatfilter.py`, `tests/test_rules.py`, `tests/test_replies.py`, `tests/test_sentences.py` |
| P3 | `app/agent/turn.py`, `app/agent/llm_agent.py`, `app/stt.py`, `app/push.py`, `app/api_v2.py`, `app/sweeper.py`, `app/config.py`, `app/main.py`, `tests/conftest.py`, `tests/scenarios/*`, `tests/test_scenarios.py`, `tests/test_turn_*.py`, `tests/test_api_v2.py`, `tests/test_stt.py`, `tests/test_push.py`, `tests/test_sweeper.py`, `tests/test_config.py` |
| P4, P5 | `mobile/*` (P5 starts only after P4 is merged) |
| P6 | `README.md`, `docs/*` (except the spec, plan and openapi files), `.env.example` |

Interfaces between phases are fixed here so P2 and P3 can be written against them.

- **Domain (P1, `app/domain/`).**
  - `schedule.py`: `SLOTS`, `DEFAULT_SLOT_TIMES`, `slot_datetime(day, slot, slot_times, tz) -> datetime` (aware), `item_slots(item) -> list[str]`, `is_schedulable(item) -> bool`, `end_date(start, item) -> date | None`, `doses_for_day(medicines, day) -> list[tuple[medicine_id, slot]]`.
  - `doses.py`: `window_doses(pending, now, slot_times, tz) -> list`, `next_slot(now, slot_times, tz, has_doses) -> tuple[date, slot]`, `unconfirmed(pending, now, slot_times, tz) -> list` (oldest first, within 24 h), `expired(pending, now, slot_times, tz) -> list` (past 24 h), `slot_state(doses, slot, now, slot_times, tz) -> str`.
  - `stock.py`: `is_countable(item) -> bool`, `daily_units(item) -> float | None`, `days_left(units, item) -> int | None`, `after_taken(units, item) -> float`.
  - `escalation.py`: `alert_counts(doses, now, slot_times, tz) -> dict` returning `{"missed", "not_confirmed"}` for the rolling 48 hours, `missed_alert_due(counts, alerted_today, threshold) -> bool` (the two counts added together), `low_stock_due(days_left, threshold, alerted_since_rise) -> bool`.
- **Store v2 (P1, methods on `Store`).** `create_patient(language, tz, slot_times) -> dict`, `create_device(role, language, patient_id, token_hash) -> dict`, `device_by_token_hash(h) -> dict | None`, `update_device(device_id, **fields)`, `update_patient(patient_id, **fields)`, `new_pairing_code(patient_id, now) -> dict`, `use_pairing_code(code, now) -> str | None` (returns patient id, single use), `get_patient(patient_id) -> dict | None`, `list_patients() -> list[dict]`, `list_devices(patient_id, role=None) -> list[dict]` (each with `push_token`), `get_medicine(medicine_id) -> dict | None`, `save_medicines(patient_id, entries, start_date, *, now=None) -> list[dict]` (with `now`, start-date slots already passed are never created), `list_medicines(patient_id, active_only) -> list[dict]`, `deactivate_medicine(medicine_id, now)`, `ensure_doses(patient_id, day) -> list[dict]`, `list_doses(patient_id, start, end) -> list[dict]`, `set_dose_status(dose_id, status, now, source)`, `stock_get(medicine_id) -> float | None`, `stock_change(medicine_id, delta, reason, now) -> float`, `stock_events(medicine_id) -> list`, `pending_get(patient_id, now) -> dict | None` (drops expired), `pending_put(patient_id, kind, payload, expires_at)`, `pending_clear(patient_id) -> bool` (True only for the caller that removed the row: apply a pending action only when it returns True, so a repeated yes does nothing), `add_alert(patient_id, kind, payload, now) -> dict`, `list_alerts(patient_id, since) -> list`, `mark_alert_delivered(alert_id, now)`, `add_recording(patient_id, path, transcript, now)`, `spoken_put(key, language, text)`, `spoken_get(key) -> dict | None`, `state_version(patient_id) -> int`, plus `reset_for_tests` extended to every new table.
- **OCR (P2, `app/ocr/`).** `read_image(kind, image_bytes, mime) -> dict` in `app/ocr/__init__.py`, with `get_reader(settings) -> callable` choosing the provider. Prescription result: `{"medicines": [{"name", "strength", "amount", "unit", "slots", "food", "duration_days", "notes"}]}`. Pack result: `{"brand", "strength", "units_per_pack", "expiry"}`. Fusion: `fuse(voice_items, photo_medicines, drugs) -> dict` returning `{"items": [...], "flags": [...]}` where each item has the reader shape plus `provenance` and `conflicts`.
- **Text layer (P2, `app/agent/`).** `replies.build(reply_id, lang, **fields) -> list[str]` and `replies.dose_lines(item, lang) -> list[str]` (fact lines); `chatfilter.accept(line, names, lang) -> str | None`; `rules.route(transcript, lang, role, medicines) -> dict` returning `{"tool", "args"}`, where `medicines` is the patient's active medicine rows; `rules.yes_no(text, lang) -> "yes" | "no" | "unclear"`; `rules.parse_number(text, lang) -> float | None`; `rules.is_cancel(text, lang) -> bool`. In `app/sentences.py`: `dose_phrase(item, lang) -> str`.

## Phase P1: Backend domain and storage

Modules: store v2, domain, reader fixes. Entry: this plan. Parallel with P2 and P4. Files owned: see table. Exit: `python -m pytest -q` is green and `python -m pytest tests/test_store_v2.py tests/test_domain_schedule.py tests/test_domain_doses.py tests/test_domain_stock.py -q` passes.

### Task 1.1: Store v2 identity tables

Files: `app/store.py`, `tests/test_store_v2.py`.
Consumes: existing `Store`, `SqliteStore`, `PostgresStore`. Produces: tables `patients`, `devices`, `pairing_codes`, and the identity methods in the interface list.
Behaviour: schema created for both SQLite and Postgres the same way the current tables are (dual placeholder and id style). `slot_times` and other json columns are stored as text. Tokens are stored only as hashes. `use_pairing_code` is atomic: the first call returns the patient id and sets `used_at`; a second call, an expired code or an unknown code returns None. A new code for a patient voids the earlier unused one.

- [ ] Step 1: write failing tests in `tests/test_store_v2.py` (SQLite, with the Postgres store covered by the same tests when `DATABASE_URL` is set in the environment): create patient then device and find it by token hash; unknown hash -> None; pairing code works once -> second use None; code used at 10 minutes and 1 second -> None; a second code for the same patient voids the first; guardian device updated with a patient id.
- [ ] Step 2: run `python -m pytest tests/test_store_v2.py -q`; expected: FAIL (methods missing).
- [ ] Step 3: implement the schema block and the methods in `app/store.py` (signatures in the interface list); extend `reset_for_tests`.
- [ ] Step 4: run the same command; expected: PASS. Also run `python -m pytest tests/test_store.py -q`; expected: PASS (old tables unchanged).
- [ ] Step 5: commit with message "Store: patients, devices and pairing codes".

### Task 1.2: Store v2 regimen, dose, stock, pending and alert tables

Files: `app/store.py`, `tests/test_store_v2.py`.
Produces: tables `medicines`, `dose_events`, `stock`, `stock_events`, `pending_actions`, `alerts`, `recordings`, `spoken_lines`, with the methods listed in the interface section.
Behaviour: `save_medicines` stores each item json with `brand`, `generic`, `schedulable` (from the caller), `source`, `start_date`, `end_date` and creates a stock row at zero for countable medicines. `ensure_doses` creates one pending `dose_events` row per schedulable active medicine and slot for the day, once (a unique key on medicine, date and slot makes it safe to call repeatedly). `stock_change` writes a `stock_events` row and never takes the total below zero (the recorded delta is the real change). `pending_get` returns None and deletes the row when expired. `state_version` is the count of state changing writes for the patient (medicines saved, dose statuses set, stock changes). `deactivate_medicine` sets `active` false, sets `end_date` to the patient's local date for `now`, and turns that medicine's future pending doses to `skipped`.

- [ ] Step 1: write failing tests: save two medicines then `ensure_doses` twice for one day -> doses created once; `stock_change` of minus 5 on stock 3 -> stock 0, event delta minus 3; expired pending -> None and gone; deactivated medicine -> end date today, future doses skipped, past ones unchanged; `state_version` rises after each write and not after a read; `spoken_put` then `spoken_get` round trips; alert listing respects `since`.
- [ ] Step 2: run `python -m pytest tests/test_store_v2.py -q`; expected: FAIL.
- [ ] Step 3: implement the tables and methods in `app/store.py`.
- [ ] Step 4: run the same command and `python -m pytest -q`; expected: PASS.
- [ ] Step 5: commit with message "Store: medicines, doses, stock, pending actions, alerts".

### Task 1.3: Domain schedule

Files: `app/domain/__init__.py`, `app/domain/schedule.py`, `tests/test_domain_schedule.py`.
Behaviour: `item_slots` gives slots in order morning to night. `is_schedulable` is true only when the item is not special, not as needed, has an amount and at least one slot, and carries none of the flags `amount_missing`, `unit_missing`, `timing_missing`, `name_ambiguous`, nor any `conflicts`. A missing duration does not block: the medicine is ongoing and `duration_missing` stays on the item (D35). `end_date` is start plus `duration_days` minus 1, or None when `continue` or when no duration was said. `slot_datetime` builds an aware datetime in the patient's zone from a local date and the slot time. `doses_for_day` returns the (medicine id, slot) pairs between start and end dates inclusive.

- [ ] Step 1: write failing tests: ten day course starting 1 Dec -> doses on 1 Dec and 10 Dec, none on 11 Dec; continuing medicine -> doses far in the future; special item -> not schedulable; as needed -> not schedulable; item with `duration_missing` but an amount and a slot -> schedulable, end date None, flag kept; item with a blocking flag such as `timing_missing` -> not schedulable; two slots -> two doses per day; `slot_datetime` for night on a date returns 21:00 in `Asia/Kolkata`; custom slot times honoured.
- [ ] Step 2: run `python -m pytest tests/test_domain_schedule.py -q`; expected: FAIL (module missing).
- [ ] Step 3: implement `app/domain/schedule.py` (signatures in the interface list).
- [ ] Step 4: run the command; expected: PASS.
- [ ] Step 5: commit with message "Domain: schedule rules".

### Task 1.4: Domain doses (windows, unconfirmed, expiry)

Files: `app/domain/doses.py`, `tests/test_domain_doses.py`.
Behaviour: a pending dose is "in window" from 1 hour before to 3 hours after its slot time. `window_doses` returns those; if none, the caller uses `next_slot`, which is the next slot that has doses, today or the following day. `unconfirmed` returns pending doses more than 3 hours past their slot and less than 24 hours past, oldest first. `expired` returns pending doses 24 hours or more past. All comparisons use aware datetimes in the patient's zone; dates come from the patient's local calendar. `slot_state` gives the day strip summary: empty, upcoming, due (in window), done (all taken), unconfirmed, missed.

- [ ] Step 1: write failing tests: 07:00 and 11:00 with a morning dose -> in window; 06:59 -> not; 11:01 -> not in window and unconfirmed; 08:00 next day -> expired; 23:30 asking about the 21:00 night dose of the same day -> unconfirmed; 00:30 after midnight asking about yesterday's 21:00 dose -> unconfirmed, and today's morning dose is not; a dose slot is grouped under the patient's local date, not the UTC date (a 21:00 `Asia/Kolkata` night dose is 15:30 UTC the same day); two unconfirmed slots -> oldest first; all four slots empty after the 21:00 slot -> `next_slot` is tomorrow morning.
- [ ] Step 2: run `python -m pytest tests/test_domain_doses.py -q`; expected: FAIL.
- [ ] Step 3: implement `app/domain/doses.py`.
- [ ] Step 4: run the command; expected: PASS.
- [ ] Step 5: commit with message "Domain: dose windows and unconfirmed doses".

### Task 1.5: Domain stock and escalation

Files: `app/domain/stock.py`, `app/domain/escalation.py`, `tests/test_domain_stock.py`.
Behaviour: only tablet and capsule units are countable; liquids and others return None for daily units and days left. `daily_units` is amount times number of slots. `days_left` is units divided by daily units, rounded down, None for as needed or not countable. `after_taken` subtracts the amount and never goes below zero. `alert_counts(doses, now, slot_times, tz)` counts, over the 48 hours ending at `now`, the doses with status `missed` (key `missed`) and the pending doses more than 3 hours past their slot (key `not_confirmed`, the same rule as unconfirmed in Task 1.4). `missed_alert_due(counts, alerted_today, threshold)` is true when the two counts added together reach the threshold and no such alert was sent that patient local day (D36). `low_stock_due` is true when days left is at most the threshold and no alert has been sent since the stock last rose.

- [ ] Step 1: write failing tests: 10 tablets, one tablet twice a day -> 5 days; 11 tablets -> 5 days (rounded down); syrup -> None; half tablet amount 0.5 once a day with 3 units -> 6 days; stock 0.5 after taking 1 -> 0; one missed dose with threshold 2 -> not due; one missed plus one not confirmed dose in 48 h with threshold 2 -> due; two pending doses not yet 3 hours past slot -> counts zero, not due; a missed dose 49 hours old -> not counted; five doses with `alerted_today` true -> not due; days left 3 with threshold 3 -> due; days left 4 -> not due; already alerted and stock not risen -> not due; as needed -> never due.
- [ ] Step 2: run `python -m pytest tests/test_domain_stock.py -q`; expected: FAIL.
- [ ] Step 3: implement both modules.
- [ ] Step 4: run the command; expected: PASS.
- [ ] Step 5: commit with message "Domain: stock and escalation rules".

### Task 1.6: Reader fix, split two medicines at a comma

Files: `app/reader.py`, `tests/test_reader.py`.
Behaviour (DECISIONS D30): a segment is split at a comma only when both sides carry a name plus a schedule field (slot, frequency, amount) or a strength. Commas in a slot list, a food phrase or a "name, strength" pair do not split.

- [ ] Step 1: write failing tests: "Pan 40 ek goli subah, Pan D ek goli raat" -> two items; "Dolo 650 ek goli subah, dopahar, raat" -> one item with three slots; "Pan 40 subah, khali pet" -> one item; "Dolo, 650 ek goli subah" -> one item; all existing reader tests still pass.
- [ ] Step 2: run `python -m pytest tests/test_reader.py -q`; expected: FAIL on the new cases.
- [ ] Step 3: implement the split in the segment step of `app/reader.py`.
- [ ] Step 4: run the command; expected: PASS.
- [ ] Step 5: commit with message "Reader: split two medicines joined by a comma".

### Task 1.7: Matching generic names

Files: `app/matching.py`, `tests/test_matching.py`.
Behaviour (D31): the match score also compares the name core against each drug's whole generic. A combination generic is never split, so one ingredient never matches a combination brand ("Domperidone" is not Pan D). A generic match sets the drug as matched in the same way a brand does. A generic shared by several brands (Pantoprazole) stays ambiguous and lists the brands.

- [ ] Step 1: write failing tests: "Losartan 50" -> matched to Losar; "paracetamol 500" -> ambiguous with Crocin, Dolo, Calpol among options and not Combiflam; "Domperidone" and "Levocetirizine" -> not matched to Pan D or Montair LC; "Pan 40" still matched to Pan; an unrelated word still unmatched.
- [ ] Step 2: run `python -m pytest tests/test_matching.py -q`; expected: FAIL.
- [ ] Step 3: implement in `_score` and `_match` in `app/matching.py`.
- [ ] Step 4: run `python -m pytest tests/test_matching.py tests/test_reader.py -q`; expected: PASS.
- [ ] Step 5: commit with message "Matching: also match generic names".

### Task 1.8: Reader fix, strip leading words

Files: `app/reader.py`, `app/vocab.py`, `tests/test_reader.py`.
Behaviour (D32): a closed list `LEADING_WORDS` in `app/vocab.py` (take, give, have, start, please, mujhe, mereko, dena, lena, and Devanagari equivalents) is dropped from the front of a segment before the name is read. Words inside the name are never removed.

- [ ] Step 1: write failing tests: "Take paracetamol 500 ek goli subah" -> `name_core` "paracetamol"; "mujhe Pan 40 ek goli subah" -> `name_core` "pan"; "Pan 40 ek goli subah" unchanged; a name that equals a leading word is not stripped when it is the only word.
- [ ] Step 2: run `python -m pytest tests/test_reader.py -q`; expected: FAIL.
- [ ] Step 3: implement in `app/reader.py` and add the list to `app/vocab.py` (folded with `fold` like the other tables).
- [ ] Step 4: run `python -m pytest -q`; expected: PASS.
- [ ] Step 5: commit with message "Reader: strip leading fillers before the name".

## Phase P2: OCR, fusion and reply patterns

Modules: ocr, reply and chat text layer, rules router. Entry: this plan. Parallel with P1 and P4. Consumes only the reader item shape and the public functions of `app/matching.py` and `app/vocab.py` (read only). Exit: `python -m pytest -q` green.

### Task 2.1: OCR interface and fixture provider

Files: `app/ocr/__init__.py`, `app/ocr/schemas.py`, `app/ocr/fixture.py`, `tests/fixtures/ocr/*.json`, `tests/test_ocr_fixture.py`.
Behaviour: `read_image(kind, image_bytes, mime)` validates `kind`, picks the provider and returns the dict. `schemas.py` holds the two JSON schemas (prescription, pack), kept to the strict `json_schema` subset both hosted models accept (type, enum, items, properties, required, anyOf, additionalProperties; no regex). The fixture provider looks up a file by the image's SHA 256, then by the file name given in the image bytes' header marker used by tests (a tiny text file prefixed `FIXTURE:name`), and fails with a clear error when none matches.

- [ ] Step 1: write failing tests: same bytes twice -> same result; a `FIXTURE:` marker file selects that fixture; unknown image -> error `ocr_no_fixture`; unknown kind -> ValueError; every fixture file validates against its schema.
- [ ] Step 2: run `python -m pytest tests/test_ocr_fixture.py -q`; expected: FAIL.
- [ ] Step 3: implement the three modules and add fixtures `prescription_two_meds.json`, `prescription_conflict.json`, `pack_pan_30.json`, `pack_no_count.json`.
- [ ] Step 4: run the command; expected: PASS.
- [ ] Step 5: commit with message "OCR: interface, schemas and fixture provider".

### Task 2.2: OpenRouter provider

Files: `app/openrouter.py` (one shared chat-completions call), `app/ocr/openrouter.py`, `app/ocr/__init__.py` (provider choice), `requirements.txt`, `tests/test_ocr_providers.py`.
Consult Context7 first for OpenRouter (`POST {base}/chat/completions`, bearer header, `image_url` content part with a data URL, `response_format` of type `json_schema` with `strict`, `provider.require_parameters`, error bodies) and for `httpx` (client, `MockTransport`).
Behaviour: one user message with the instruction text and one `image_url` part carrying the photo as a base64 data URL; `response_format` is `json_schema` with `strict` true and our schema; `provider.require_parameters` is true; the model is `OCR_MODEL` (default `google/gemini-4-hydrogen`) and the address is `OPENROUTER_BASE_URL`. The reply's first choice message content is parsed as JSON and validated against the schema. A non 200 status, an `error` at the top of the body or on the choice (errors during generation arrive in a 200 body), invalid JSON or a schema mismatch raises `OcrFailed`. `OCR_PROVIDER=auto` picks OpenRouter when `OPENROUTER_API_KEY` is set, else fixture. Prompts say: read only what is printed or written, never guess, use null for anything unreadable.

- [ ] Step 1: write failing tests with an `httpx.MockTransport` client injected: provider choice for key and no key and each explicit setting; a valid JSON reply -> dict; the request carries the bearer key, model, base address, data URL image, strict schema and `require_parameters`; transport error, non 200, error in the body, error on the choice, invalid JSON and schema mismatch -> `OcrFailed`; explicit `openrouter` without a key -> `ocr_not_configured`.
- [ ] Step 2: run `python -m pytest tests/test_ocr_providers.py -q`; expected: FAIL.
- [ ] Step 3: implement the provider and the selector; pin `httpx` in `requirements.txt` and drop `google-genai` and `anthropic`.
- [ ] Step 4: run the command; expected: PASS.
- [ ] Step 5: commit with message "OCR: OpenRouter provider".

### Task 2.3: Fusion of dictation and photo

Files: `app/ocr/fusion.py`, `tests/test_fusion.py`.
Consumes: voice items from `app.pipeline.read_text`, photo medicines from the prescription schema, and the drug list. Produces `fuse(voice_items, photo_medicines, drugs) -> dict`.
Behaviour (spec 8.2): photo medicines are turned into reader items by mapping their fields directly, then calling `matching.match_item` (the dictation reader is not run on photo text). Pair by the same matched brand or equal folded name. Agreed fields kept with provenance `both`. Single source fields kept with that source. Different values leave the field empty, add a `conflicts` entry and raise the matching missing flag. Photo only medicines are included with provenance `photo` and the flag `photo_only`. Output order: voice order, then photo only. A voice only medicine stays with provenance `voice`. When no photo is given (skipped), the items pass through with provenance `voice`.

- [ ] Step 1: write failing tests: voice "Pan 40" and photo "Pan 20" -> strength empty, conflict listing both, flag raised, never resolved; both say one tablet morning -> kept, provenance both; photo has food "after" and voice has none -> kept with provenance photo; photo has a third medicine -> included with `photo_only`; names "Paan" and "Pan" pair via matching; no photo -> items unchanged except provenance; two voice items with the same brand pair with distinct photo lines in order.
- [ ] Step 2: run `python -m pytest tests/test_fusion.py -q`; expected: FAIL.
- [ ] Step 3: implement `app/ocr/fusion.py`.
- [ ] Step 4: run the command; expected: PASS.
- [ ] Step 5: commit with message "OCR: fuse dictation and photo without resolving conflicts".

### Task 2.4: Agent reply patterns and builder

Files: `app/patterns/agent/hi.json`, `en.json`, `mr.json`, `bn.json`, `app/agent/__init__.py`, `app/agent/replies.py`, `app/sentences.py`, `tests/test_replies.py`, `tests/test_sentences.py`.
Produces: `replies.build(reply_id, lang, **fields) -> list[str]`, `replies.dose_lines(item, lang) -> list[str]`, `replies.all_ids() -> set[str]`, and `sentences.dose_phrase(item, lang)` (amount word plus unit word, for example "one tablet").
Reply ids (the contract with the scenario tests): `what_now.due`, `what_now.next`, `what_now.nothing_today`, `day.header`, `day.slot`, `dose.confirm_prompt`, `dose.logged`, `dose.not_taken`, `dose.ask_retro`, `dose.nothing_pending`, `regimen.speak_now`, `regimen.take_photo`, `regimen.readback`, `regimen.conflict`, `regimen.photo_only`, `regimen.ask_doctor`, `regimen.confirm_prompt`, `regimen.saved`, `regimen.cancelled`, `stock.take_pack_photo`, `stock.ask_count`, `stock.readback`, `stock.saved`, `stock.status`, `stock.not_counted`, `stock.no_match`, `adherence.summary`, `guardian.notified`, `slot.time_changed`, `confirm.ask_again`, `confirm.expired`, `help`, `not_understood`, `not_allowed`, `ocr.failed`, `pair.code_shown`, `rx.duration_not_said`, `stop.confirm_prompt`, `stop.done`, `alert.missed_doses`, `alert.low_stock`, `alert.patient_request`. Every id exists in all four files. Marathi and Bengali carry a "not yet reviewed" marker in a top level field, as the existing pattern files do for Bengali.
Behaviour: facts are assembled from templates plus `sentences` helpers, never from free text. A missing id or field raises a clear error. Lines are NFC normalised.

- [ ] Step 1: write failing tests: every id from `all_ids` builds in all four languages with sample fields; `dose_phrase` for one tablet and two capsules in each language; `what_now.due` for a Pan 40 item contains the brand name and the amount word from the existing number table; unknown id -> error; a field left out -> error; the existing sentence tests still pass.
- [ ] Step 2: run `python -m pytest tests/test_replies.py tests/test_sentences.py -q`; expected: FAIL.
- [ ] Step 3: implement the files above; write the four language drafts with the ids and the review marker.
- [ ] Step 4: run the command; expected: PASS.
- [ ] Step 5: commit with message "Agent: reply patterns in four languages and reply builder".

### Task 2.5: Chat line filter

Files: `app/agent/chatfilter.py`, `tests/test_chatfilter.py`.
Produces: `accept(line, names, lang) -> str | None`. `names` is the folded set built by `names_for(regimen_items, drugs) -> set[str]` in the same module.
Behaviour: return the stripped line, or None when it is empty, over 120 characters, has any ASCII, Devanagari or Bengali digit, has any token that is a number word in `vocab.NUMBER_WORDS` (compared after `fold`), or has any token equal to a folded name, or starting with a name of four or more characters. Never edits a line. The known false drop of English "do" is accepted.

- [ ] Step 1: write failing tests: "Good job, keep it up" -> accepted; "Take 2 tablets" -> None; "तीन बजे" and "৩টায়" and "३ गोली" -> None; "teen goli lena" -> None; "Take Paan now" with regimen "Pan" (alias Paan) -> None; "Take Paracetamol" with Dolo in the regimen (generic is a name) -> None; "paracetamols" -> None; 120 characters -> accepted, 121 -> None; empty -> None; "Do you feel fine?" -> None (documented).
- [ ] Step 2: run `python -m pytest tests/test_chatfilter.py -q`; expected: FAIL.
- [ ] Step 3: implement `app/agent/chatfilter.py`.
- [ ] Step 4: run the command; expected: PASS.
- [ ] Step 5: commit with message "Agent: chat line filter".

### Task 2.6: Rules router, yes/no and number parsing

Files: `app/agent/rules.py`, `app/agent/rules_words.json`, `tests/test_rules.py`.
Produces: `route`, `yes_no`, `parse_number`, `is_cancel` (see the interface list).
Behaviour: word lists (yes, no, cancel, intent keywords per tool) live in `rules_words.json` for hi, en, mr, bn plus Hinglish spellings, all compared after `vocab.fold`. `yes_no` returns "yes" only when yes words are present and no words absent, "no" the reverse, otherwise "unclear". `route` returns a tool and args; role filtering applies (a guardian saying "I took it" gets `not_allowed`); unknown speech returns `not_understood`. The stop keywords ("band karo", "stop", "बंद") select `stop_medicine` for both roles; the medicine is the one active medicine whose folded name or brand appears in the transcript, and no match or several matches give `not_understood`. "stop" is an intent keyword here, not a cancel word. `parse_number` reads digits (ASCII, Devanagari, Bengali) and number words from `vocab.NUMBER_WORDS`; no number -> None.

- [ ] Step 1: write failing tests: "haan", "ji haan", "हाँ", "होय", "হ্যাঁ", "yes" -> yes; "nahi", "नहीं", "नाही", "না", "no" -> no; "haan nahi", "nahi nahi theek hai", "ok but no", "hmm", "" -> unclear; "abhi kaun si dawai" -> `what_now`; "mai ne goli le li" with patient -> `log_dose` taken; same with guardian -> `not_allowed`; "prescription record karna hai" -> `start_prescription`; "dawai ka stock" -> `stock_status`; "parivar ko batao" -> `notify_guardian`; "stock add karna hai" -> `start_add_stock`; "tees" and "30" and "३०" -> 30; "paanch goli" -> 5; "cancel" and "rehne do" -> cancel; "Pan band karo" with the patient, and with the guardian -> `stop_medicine` with Pan's id; "stop" with no medicine named -> `not_understood`.
- [ ] Step 2: run `python -m pytest tests/test_rules.py -q`; expected: FAIL.
- [ ] Step 3: implement `app/agent/rules.py` and the word file.
- [ ] Step 4: run `python -m pytest -q`; expected: PASS.
- [ ] Step 5: commit with message "Agent: rules router, yes/no and number parsing".

## Phase P3: Turn orchestration and API

Modules: turn and agents, stt/push/api/sweeper, scenario harness. Entry: P1 and P2 merged. Files owned: see table. Exit: `python -m pytest -q` green including every file in `tests/scenarios/`; `python -m uvicorn app.main:app` starts with no keys set and `curl localhost:8000/api/v2/config` shows router `rules`, stt `device`, ocr `fixture`, tts `device`.

### Task 3.1: Settings and injectable clock

Files: `app/config.py`, `tests/test_config.py`.
Behaviour: add the env vars from the config table to `Settings` with the stated defaults; add properties `router` (llm or rules), `stt_mode`, `ocr_provider` (resolved), `push_enabled` (always true; sending needs a token). A small `Clock` class in `app/config.py` returns aware UTC now and can be replaced by the test harness. Bad numbers fall back to defaults like the existing `_float`.

- [ ] Step 1: write failing tests: no env -> defaults; each key set -> the matching property flips; `OCR_PROVIDER=openrouter` with no key -> flagged unavailable (`ocr_unavailable`) and `ocr_provider` falls back to fixture; invalid `LOW_STOCK_DAYS` -> 3.
- [ ] Step 2: run `python -m pytest tests/test_config.py -q`; expected: FAIL.
- [ ] Step 3: implement in `app/config.py`.
- [ ] Step 4: run the command; expected: PASS.
- [ ] Step 5: commit with message "Config: v2 settings and clock".

### Task 3.2: Speech to text

Files: `app/stt.py`, `tests/test_stt.py`.
Consult Context7 for the Sarvam speech to text REST parameters (model, language code, mode, keyterms, response field) and confirm them before writing.
Produces: `transcribe(settings, wav_bytes, language, keyterms, client=None) -> str`. Behaviour: model `saaras:v4`, mode `codemix`, keyterms made distinct, terms over 64 characters skipped (never cut, a cut name is wrong), then the first 50 kept. Audio longer than 29 seconds is split into consecutive WAV pieces of at most 29 seconds, each sent, transcripts joined with a space. Any piece failing raises `SttFailed` so the caller falls back to the device transcript. Not a WAV -> `SttFailed`.

- [ ] Step 1: write failing tests with a fake client: short WAV -> one call, transcript returned; 70 second WAV -> three calls in order and joined text; keyterms limited to 50 and 64 characters; fake error on second piece -> `SttFailed`; non WAV bytes -> `SttFailed`.
- [ ] Step 2: run `python -m pytest tests/test_stt.py -q`; expected: FAIL.
- [ ] Step 3: implement `app/stt.py`.
- [ ] Step 4: run the command; expected: PASS.
- [ ] Step 5: commit with message "STT: Sarvam speech to text with chunking".

### Task 3.3: Push client

Files: `app/push.py`, `tests/test_push.py`.
Consult Context7 for the Expo push send API (done once for this plan: up to 100 messages per request, tickets in `data`); re-check the dead token error code before writing the clearing rule.
Produces: `send(messages, client=None) -> list[dict]` where a message is `{to, title, body, data}`. Behaviour: batches of 100, one post per batch, returns tickets; a ticket with status error is returned for the caller to log; a ticket that reports a dead token is returned with `dead_token` true so the caller clears it. Network error -> tickets marked failed, never raised.

- [ ] Step 1: write failing tests with a fake client: 250 messages -> three posts of 100, 100, 50; error ticket surfaces; dead token flagged; transport error -> failed tickets and no exception.
- [ ] Step 2: run `python -m pytest tests/test_push.py -q`; expected: FAIL.
- [ ] Step 3: implement `app/push.py`.
- [ ] Step 4: run the command; expected: PASS.
- [ ] Step 5: commit with message "Push: Expo push client".

### Task 3.4: Turn core, pending actions and dose handlers

Files: `app/agent/turn.py`, `tests/test_turn_core.py`.
Produces: `handle_turn(ctx, device, patient, inputs) -> dict` returning the TurnResponse shape; `ctx` carries store, settings, clock, voice, drugs, fake clients. Handlers: `what_now`, `day_schedule`, `log_dose`, `stock_status`, `adherence_summary`, `notify_guardian`, `set_slot_time`, `stop_medicine`, `help`, `not_understood`.
Behaviour: `stop_medicine` opens `confirm_stop` with the medicine id in the payload and reads back `stop.confirm_prompt`; a yes deactivates the medicine (end date today, future pending doses skipped, reply `stop.done`), a no cancels and changes nothing. The order is: record the transcript, resolve a pending action if one is open (yes/no, cancel, or its payload type), else, on any patient `press` or `app_open` when unconfirmed doses exist, ask about the oldest unconfirmed slot first (one question, grouped by slot, kind `retro`), else route the intent. Saying cancel to a retro question postpones asking until the next `app_open`. Retro or log answers: yes marks the doses taken and decrements stock for countable units; no marks them missed; unclear asks again (`confirm.ask_again`) and keeps the pending row. A yes arriving for an expired pending gets `confirm.expired`. Pending apply is atomic: the row is cleared in the same step that applies it, so a repeated yes does nothing. Every line is written to `spoken_lines` and gets a key; `audio_url` is added only when hosted voice is on. A chat line is accepted only through `chatfilter.accept`. The response lists `reply_ids` in `debug`. A yes with nothing open also gets `confirm.expired`; a `pending_id` that differs from the open action gets `confirm.expired` and changes nothing; a guardian who answers yes, no or cancel while a dose question is open gets `not_allowed` and the question stays; the cancelled retro snooze is held in memory (`TurnContext.retro_snooze`) and cleared on `app_open`; `set_slot_time` applies at once and raises the state version, but only when the spoken transcript carries the slot and a time (the LLM's arguments are checked against the rules parse, else `not_understood`). A guardian intent that would open a new pending action (`stop_medicine`, `start_prescription`, `start_add_stock`) while a dose question is open gets `not_allowed`, and a yes clears only the row it read (kind and expiry match). `GET /medicines` serves `item.conflicts` as an object keyed by field; the scenario harness validates every turn and call response against openapi.yaml.

- [ ] Step 1: write failing tests: what now at 08:10 with a Pan morning dose -> `what_now.due`; at 15:00 -> `what_now.next` for evening; patient says "le li" -> `dose.confirm_prompt`, then "haan" -> taken and stock down by the amount; "haan" twice -> stock down once; "haan" after 301 seconds -> `confirm.expired`, nothing changed; "haan nahi" -> `confirm.ask_again`, pending kept; unconfirmed morning dose at 12:30 on `app_open` -> `dose.ask_retro`, "nahi" -> missed; guardian answering a patient's retro -> `not_allowed`; chat line with a digit is dropped and the facts remain; liquid medicine taken -> stock unchanged; "stop Pan" -> `stop.confirm_prompt`, then "haan" -> medicine inactive, end date today, future doses skipped, `stop.done`; "stop Pan" then "nahi" -> nothing changed.
- [ ] Step 2: run `python -m pytest tests/test_turn_core.py -q`; expected: FAIL.
- [ ] Step 3: implement `app/agent/turn.py`.
- [ ] Step 4: run the command; expected: PASS.
- [ ] Step 5: commit with message "Agent: turn pipeline, pending actions and dose handlers".

### Task 3.5: Prescription and pack flows

Files: `app/agent/turn.py`, `tests/test_turn_flows.py`.
Behaviour: `start_prescription` opens `dictation` (action `start_dictation`). A medicine flagged `duration_missing` is saved as ongoing and its readback adds `rx.duration_not_said`. The dictation turn reads the transcript with `app.pipeline.read_text`, stores a recording when audio exists, opens `photo_prescription` (action `open_camera`, kind `prescription`; "skip" jumps to readback). The image turn calls `read_image`, runs `fuse`, reads back every medicine with `replies.dose_lines` plus flags (`regimen.conflict`, `regimen.photo_only`, `regimen.ask_doctor`), stores the fused items in the pending payload and opens `confirm_regimen`. A yes saves the medicines (start date today in the patient's zone, `schedulable` from `is_schedulable`, source from provenance), deactivates medicines it replaces only when the user says so (not built; a new regimen adds to the old one), and bumps state. `start_add_stock` opens `photo_pack`; the pack image is read, matched to one active medicine (several or none -> `stock.no_match`), a missing count opens `units` and parses the answer with `rules.parse_number`, then `stock.readback` and `confirm_stock`; yes adds the count and a `stock_events` row. OCR failure -> `ocr.failed` and the pending action stays so the user can retry or cancel.

- [ ] Step 1: write failing tests: full prescription flow with typed dictation and the fixture photo -> medicines saved after yes, none before; "skip" at the photo step -> readback from voice only; conflicting photo -> `regimen.conflict`, the medicine saved as not schedulable; no to the readback -> nothing saved; pack flow with count -> stock up after yes only; pack without count -> `stock.ask_count`, "tees" -> 30; pack matching two medicines -> `stock.no_match`; OCR error -> `ocr.failed` and pending kept.
- [ ] Step 2: run `python -m pytest tests/test_turn_flows.py -q`; expected: FAIL.
- [ ] Step 3: implement in `app/agent/turn.py`.
- [ ] Step 4: run the command; expected: PASS.
- [ ] Step 5: commit with message "Agent: prescription and pack flows".

### Task 3.6: LLM agent

Files: `app/agent/llm_agent.py`, `tests/test_llm_agent.py`.
Consult Context7 for OpenRouter tool calling (`tools` as function definitions with `strict`, `tool_choice` `auto` and no `parallel_tool_calls`, reading `message.tool_calls[].function.name` and the JSON string in `function.arguments`) and reuse `app/openrouter.py`.
Produces: `choose_tool(settings, transcript, role, medicines, language, client=None) -> dict` (`medicines` are the active medicine rows; only their ids are sent, the rows serve the rules fallback) returning `{"tool", "args", "chat_line"}`. Behaviour: tools are built from a table of definitions filtered by role; every tool is strict with no additional properties; the request sets `tool_choice` `auto`, the prompt asks for exactly one tool call, and it sets `provider.require_parameters`; any text content is ignored; arguments must parse and validate (slot in the enumeration, medicine ids among the given ones) or the call falls back to `rules.route`; a reply with no call or several calls falls back too. Any provider error falls back to `rules.route`. The transcript is the only user content sent; no medicine names are sent, only opaque ids. Under strict mode every property is required, so optional ones (`chat_line`, `slot` and `medicine_ids` of `log_dose`) accept null. For `stop_medicine` the medicine named in the transcript is matched on the server and wins over the model's id, because the model never sees names.

- [ ] Step 1: write failing tests with an `httpx.MockTransport` client: a `tool_calls` entry for `what_now` -> mapped; text only -> fallback to rules; unknown medicine id -> fallback; malformed arguments -> fallback; guardian role -> `log_dose` not offered in the request; provider error -> rules; the request has strict tools, `tool_choice` auto, no `parallel_tool_calls` and the model from settings; the request body contains no medicine name.
- [ ] Step 2: run `python -m pytest tests/test_llm_agent.py -q`; expected: FAIL.
- [ ] Step 3: implement `app/agent/llm_agent.py`; wire it into `turn.py` when `settings.router == "llm"`.
- [ ] Step 4: run the command and `python -m pytest tests/test_turn_core.py -q`; expected: PASS.
- [ ] Step 5: commit with message "Agent: LLM tool calling router".

### Task 3.7: API routes, auth and audio

Files: `app/api_v2.py`, `app/main.py`, `tests/test_api_v2.py`.
Behaviour: router `/api/v2` mounted in `app/main.py`, routes exactly as in `docs/api/openapi.yaml`. Bearer auth looks up the SHA 256 of the token. Role checks per route as the contract says. `POST /turn` accepts multipart, enforces size limits (audio 6 MB, image 8 MB, `too_large`), runs STT when allowed, then `handle_turn`. `GET /audio/{key}` reads `spoken_lines`, reuses `tts.Voice`, returns MP3 or the contract's error; it never takes text. Rate limits reuse `_RateLimiter` keyed by device id for turns (60 per minute) and by address for register (10 per minute) and pair (20 per minute). The response of every route matches the schemas in the contract.

- [ ] Step 1: write failing tests (real app through the test client, fake clients): register patient then `GET /me`; guardian register, patient creates code, guardian pairs, code reused -> 404 `code_invalid`; wrong role on `/pairing-codes` -> 403; no token -> 401; turn with transcript returns the contract shape (validate with the schemas in `docs/api/openapi.yaml`); oversize image -> 413; audio route with a key not in `spoken_lines` -> 404; audio route with a stored line and a fake voice -> MP3; audio route with no TTS key -> `key_not_set`; `/today` returns four slots; `/alerts` for a patient device -> 403; `/config` in no key mode.
- [ ] Step 2: run `python -m pytest tests/test_api_v2.py -q`; expected: FAIL.
- [ ] Step 3: implement `app/api_v2.py` and mount it.
- [ ] Step 4: run `python -m pytest -q`; expected: PASS (web API tests unchanged).
- [ ] Step 5: commit with message "API v2: routes, auth and audio".

### Task 3.8: Sweeper and alerts

Files: `app/sweeper.py`, `app/api_v2.py` (the internal route), `tests/test_sweeper.py`.
Produces: `run_sweep(ctx, now) -> dict` returning the counts in the contract; `sweep_loop(ctx)` async, started on app start when `RUN_SWEEPER=1`.
Behaviour: for every patient, mark pending doses 24 hours or more past as missed; count missed and not confirmed doses in the rolling 48 hours with `alert_counts`; apply `missed_alert_due` and `low_stock_due`; create alerts with payloads of ids and counts only (`missed_count` and `not_confirmed_count` for missed doses), with the guardian text built from `alert.missed_doses`, which says "not confirmed" for the second count; send push to guardian devices that have a token with generic text (no names); mark delivered on an ok ticket; clear dead tokens. Low stock re-arms only when a positive stock event followed the last low stock alert. A medicine whose stock was never entered (no positive stock event) raises no low stock alert. Every undelivered alert of the last 48 hours is pushed, including `patient_request` ones, with a fixed text per alert kind (`alert.low_stock`, `alert.patient_request`) and `{alert_id, kind}` as data; `sweep_loop(ctx, interval_s=None)` takes an optional interval override for tests. The internal route requires `X-Sweep-Secret` equal to `SWEEP_SECRET` and is off when the secret is empty.

- [ ] Step 1: write failing tests: two missed doses within 48 h -> one alert, a second sweep the same local day -> none; one missed plus one not confirmed dose within 48 h -> one alert with `missed_count` 1 and `not_confirmed_count` 1, and the guardian text says "not confirmed" for the second; two pending doses not yet 3 hours past slot -> no alert; missed doses straddling local midnight -> counted by the rolling window, alert limited per local day; stock at 3 days -> low stock alert once, sweep again -> none, add stock then drop again -> a new alert; unconfirmed dose 25 hours old -> missed; push body contains no medicine name; guardian without push token -> alert stored, no send; dead token cleared; wrong or empty secret -> 401.
- [ ] Step 2: run `python -m pytest tests/test_sweeper.py -q`; expected: FAIL.
- [ ] Step 3: implement `app/sweeper.py` and the route.
- [ ] Step 4: run the command; expected: PASS.
- [ ] Step 5: commit with message "Sweeper: missed doses, low stock and alerts".

### Task 3.9: Scenario harness and scenarios

Files: `tests/test_scenarios.py`, `tests/scenario_support.py` (the runner), `tests/api_support.py` (fake STT, voice and push clients, contract validation, shared with the API tests), `tests/scenarios/*.json`, `tests/scenarios/facts.json`. `requirements-dev.txt` pins `pyyaml` and `jsonschema` for validating responses against `docs/api/openapi.yaml`.
Behaviour: one parametrised test loads every `tests/scenarios/*.json`. A scenario file holds: the patient (language, optional slot times), the devices (name and role), optional seed medicines, the fake providers (rules router, fixture OCR, scripted STT), and a list of turns. A turn names the device, the clock time, the input (transcript, audio fixture or image fixture, context event) and the expectations: reply ids, action type, and state facts. Steps are `turn`, `call` (any route, with an expected status, response paths to compare and values to save such as a pairing code) and `sweep`; a step may set `at` (a clock time) and `day` (days after the start). A fact is an entry in `facts.json` naming a query kind (dose status, stock units, medicine count, alert count, pending kind) and its parameters, so a new check is a data change. The harness sets the injectable clock per turn and runs through the real test client. Scenarios to add: happy path (record prescription, what now, log dose, stock down); ongoing medicine with no days said (saved as ongoing, readback carries `rx.duration_not_said`), then "stop" on it (`stop.confirm_prompt`, yes gives `stop.done`, future doses skipped); retro (unconfirmed morning dose asked, no answer marks missed, second miss raises an alert); pack stock (add stock by photo, low stock alert after doses); guardian pairing and alert polling; conflict (photo disagrees, saved as not schedulable); noisy yes ("haan nahi" asks again); one each in Hindi, Marathi, Bengali and English.

- [ ] Step 1: write the harness and the first scenario file; confirm it fails because the scenario test cannot find the fixtures it needs.
- [ ] Step 2: run `python -m pytest tests/test_scenarios.py -q`; expected: FAIL.
- [ ] Step 3: implement the harness and fact registry; add the remaining scenario files.
- [ ] Step 4: run `python -m pytest -q`; expected: PASS with every scenario reported as its own case.
- [ ] Step 5: commit with message "Scenario harness and scenarios for the voice agent".

## Phase P4: Mobile shell

Modules: scaffold and API client, voice and home. Entry: this plan and `docs/api/openapi.yaml`. Parallel with P1, P2 and P3 (disjoint files; only one native build at a time). Consult Context7 before writing code for each Expo package (expo-router, expo-secure-store, expo-speech-recognition, expo-speech, expo-audio) and report what was checked. Exit: in `mobile/`, `npx tsc --noEmit` and `npx expo-doctor` are clean, `npx expo prebuild` succeeds and the iOS simulator shows onboarding.

### Task 4.1: Scaffold

Files: `mobile/*` (generated project), `mobile/app.json`, `mobile/app.config.ts`. There is no mobile env file; `EXPO_PUBLIC_API_URL` is optional and Settings can change the address.
Behaviour: create the project with Expo SDK 58 and expo-router in TypeScript; install the packages in the tech stack line with `npx expo install`; set Android package and iOS bundle id to `com.bolparchi.app`; register the plugins for expo-router, expo-speech-recognition (microphone and speech permission strings), expo-notifications, expo-image-picker (camera permission string) and expo-secure-store; allow cleartext traffic in development only; read `EXPO_PUBLIC_API_URL` with defaults per platform.

- [ ] Step 1: write the failing check: `npx tsc --noEmit` and `npx expo-doctor` in `mobile/` (nothing exists yet).
- [ ] Step 2: run both; expected: FAIL (no project).
- [ ] Step 3: generate and configure the project as above.
- [ ] Step 4: run both; expected: clean; run `npx expo prebuild --no-install`; expected: success.
- [ ] Step 5: commit with message "Mobile: Expo SDK 58 scaffold".

### Task 4.2: API client, state, onboarding and settings

Files: `mobile/src/api/client.ts`, `mobile/src/api/types.ts`, `mobile/src/state/*`, `mobile/app/_layout.tsx`, `mobile/app/onboarding.tsx`, `mobile/app/settings.tsx`, `mobile/scripts/contract-check.ts`.
Produces: `api.register(role, language)`, `api.me()`, `api.turn({audioUri?, transcript?, imageUri?, context})`, `api.today()`, `api.createPairingCode()`, `api.pair(code)`, `api.alerts(since)`, `api.updatePatient(...)`, `api.updateDevice(...)`, with types written from the OpenAPI file. The token is kept in `expo-secure-store`; an unregistered device is sent to onboarding. Settings edits slot times, language and (in development) the server address.
Behaviour: every call sends the bearer token; errors become typed errors with the contract's code.

- [ ] Step 1: write `mobile/scripts/contract-check.ts`, a functional script that registers a patient against a running backend in no key mode, takes a typed turn and checks every field of the responses against the contract types; it fails now because the client does not exist.
- [ ] Step 2: run it (`node --experimental-strip-types scripts/contract-check.ts` after `python -m uvicorn app.main:app` is up; check the flag name for the installed Node); expected: FAIL.
- [ ] Step 3: implement the client, types, state, onboarding and settings.
- [ ] Step 4: run the script and `npx tsc --noEmit`; expected: PASS and clean. Run the app on the iOS simulator; expected: onboarding shows, choosing patient and Hindi registers the device and opens home.
- [ ] Step 5: commit with message "Mobile: API client, onboarding and settings".

### Task 4.3: Voice button, home and pairing

Files: `mobile/src/voice/useVoiceButton.ts`, `mobile/src/voice/speak.ts`, `mobile/app/index.tsx`, `mobile/app/pair.tsx`.
Behaviour: `useVoiceButton` starts `expo-speech-recognition` on press with the patient's language (`hi-IN`, `en-IN`, `mr-IN`, `bn-IN`), `interimResults` on, and recording persisted when `supportsRecording()` says it can; on release it sends one turn with the transcript and the recording file (valid after the audio end event). `speak(lines)` plays each line's `audio_url` with `expo-audio` when present, otherwise `expo-speech` in the line's language, one after another, and can be stopped by pressing the button. Home shows the big mic button, the last exchange in large text bubbles, a placeholder today strip, and a small "type instead" box that sends a typed transcript. The pair screen shows the code on a patient phone and takes a spoken or typed code on a guardian phone. A response with action `start_dictation` or `confirm` starts listening again after speaking.

- [ ] Step 1: extend the contract script to take a typed turn through the same code path used by the type instead box and assert the response lines; run it before the screens exist.
- [ ] Step 2: run it and `npx tsc --noEmit`; expected: FAIL (hook and screens missing).
- [ ] Step 3: implement the hook, speak helper, home and pair screens.
- [ ] Step 4: run both checks, then run on the iOS simulator against the backend in no key mode: typing "abhi kaun si dawai" gets a spoken and written answer; patient shows a code, guardian pairs with it.
- [ ] Step 5: commit with message "Mobile: voice button, home and pairing".

## Phase P5: Mobile features and integration

Modules: camera and notify, action wiring and guardian alerts. Entry: P3 and P4 merged. Owns `mobile/*`. Exit: Task 5.2 checks pass on the iOS simulator and the Android emulator (AVD `Baari_Pixel`, android-36 arm64).

### Task 5.1: Camera and reminders

Files: `mobile/src/camera/capture.ts`, `mobile/src/notify/reminders.ts`, `mobile/src/notify/alerts.ts`, `mobile/app/_layout.tsx` (notification response handler).
Also built: `mobile/src/camera/resize.ts` and `mobile/src/notify/plan.ts` (pure logic checked by `node scripts/logic-check.ts`), `mobile/src/notify/useNotifications.ts` (reminder sync, alert polling, tap routing), and `mobile/patches/` (a `patch-package` fix so `expo-dev-launcher` 58.1.1 compiles on Xcode 27.0, applied by `postinstall`).
Consult Context7 for expo-image-picker, expo-image-manipulator and expo-notifications (daily trigger, permissions, response listener) before writing.
Produces: `capture(kind) -> {uri, mime}`: open the camera (gallery when no camera, as on emulators), resize to a long edge of 1600 px and save as JPEG. `syncReminders(patient)`: cancel old ones and schedule a daily local notification for each slot in `active_slots` at the slot time, with generic text (no names). A tap opens home and sends a turn with event `notification`. `pollAlerts(since)`: for guardian phones, foreground poll plus every 15 minutes while open; shows a local notification for each new alert with generic text; registers an Expo push token with `api.updateDevice` when a project id and push permission exist, and skips quietly otherwise.

- [ ] Step 1: add to the contract script a check that `GET /me` returns `active_slots` after a seeded regimen and that `GET /alerts` returns the contract shape for a guardian; run it (expected: FAIL until seeded data and client calls exist).
- [ ] Step 2: run the script and `npx tsc --noEmit`; expected: FAIL.
- [ ] Step 3: implement the three modules.
- [ ] Step 4: run both checks; expected: PASS and clean. On the simulator, a reminder scheduled one minute ahead appears with generic text.
- [ ] Step 5: commit with message "Mobile: camera capture, reminders and guardian alert polling".

### Task 5.2: Action wiring, today strip and end to end

Files: `mobile/app/index.tsx`, `mobile/src/state/*`, `mobile/src/voice/*`, `mobile/src/home/view.ts` (pure strip and guardian wording, checked by `node scripts/logic-check.ts`), `mobile/src/components/HomePanels.tsx`.
Behaviour: every `TurnResponse.action` drives the UI: `start_dictation` auto listens; `open_camera` opens `capture(camera_kind)` and sends an image turn with `context.event` image and the `pending_id`; `confirm` auto listens for yes or no. The today strip reads `GET /today` and refreshes whenever `state_version` changes; each slot shows a tick for done, a dot for due, an exclamation for unconfirmed or missed. The guardian home shows medicines with days left from `GET /medicines` and the alert list.

- [ ] Step 1: write the end to end checklist as a script of typed turns in the contract script for the backend side (register patient, pair guardian, dictation text, fixture photo marker, yes, what now, log dose, retro, pack photo marker, yes); run it before wiring (expected: the UI steps are not yet possible).
- [ ] Step 2: run `npx tsc --noEmit`; expected: FAIL until the wiring types exist.
- [ ] Step 3: implement the wiring, strip and guardian view.
- [ ] Step 4: run the checks, then on the iOS simulator and the Android emulator with the backend in no key mode and `RUN_SWEEPER=1 SWEEP_INTERVAL_S=30`: register a patient, pair a second device as guardian, record a prescription (typed dictation plus fixture photo), ask what now, log a dose, answer a retro question, add stock with a pack photo, then confirm that the low stock alert and the missed dose alert appear on the guardian device. Expected: every step works and shows text and speech.
- [ ] Step 5: commit with message "Mobile: wire turn actions, today strip and guardian view".

## Phase P6: Verification and docs

Modules: emulator verification, documentation. Entry: P5 merged. Owns docs, `README.md`, `.env.example`. Exit: `python -m pytest -q` green, `npx tsc --noEmit` clean, and an independent reviewer (one that did not write the change) finds no docs drift.

### Task 6.1: Verification runs

Files: none changed unless a bug is found.
- [ ] Step 1: run `python -m pytest -q`; expected: PASS.
- [ ] Step 2: in `mobile/` run `npx tsc --noEmit` and `npx expo-doctor`; expected: clean.
- [ ] Step 3: repeat the Task 5.2 run on the iOS simulator and on the Android emulator, one build at a time, and record any bug as a failing test first, then fix it.
- [ ] Step 4: re-run steps 1 and 2; expected: PASS and clean.
- [ ] Step 5: commit any fixes with a message that names the bug, for example "Fix: stale confirmation applied after expiry".

### Task 6.2: Docs and env example

Files: `README.md`, `docs/DECISIONS.md`, `docs/01-product-brief.md`, `docs/02-technical-design.md`, `docs/00-agent-guide.md`, `docs/11-upgrade-plan.md`, `.env.example`.
Behaviour: add `DECISIONS.md` entries D19 to D37 exactly as listed in the spec, each with its reason. README: new pitch line ("No AI says a medicine, a dose or a time"), updated safety table, a short section on the phone app and how to run it, the mobile paths in the development table. `docs/01`: update the Never list (photo reading and reminders are now in; patient facing sentences by a model is replaced by the no AI facts rule). `docs/02`: new v2 section (pipeline, data model, flows) pointing to the spec and `docs/api/openapi.yaml`. `docs/00`: stack lock adds the new libraries and Expo. `docs/11`: strike "Reminders" from Not doing with a pointer to D20. `.env.example`: add `OPENROUTER_API_KEY`, `OPENROUTER_BASE_URL`, `AGENT_MODEL`, `OCR_MODEL`, `OCR_PROVIDER`, `SWEEP_SECRET`, `RUN_SWEEPER`, `SWEEP_INTERVAL_S`, `MISSED_ALERT_THRESHOLD`, `LOW_STOCK_DAYS`, `DATA_DIR`, with the defaults from the config table.

- [ ] Step 1: write the failing check as a reviewer task: an independent reviewer lists every statement in the docs that contradicts the code or the spec (for example the old Never list).
- [ ] Step 2: run the reviewer; expected: findings listed.
- [ ] Step 3: edit the files above; fix or record every finding as a known issue.
- [ ] Step 4: run `python -m pytest -q` and re-run the reviewer; expected: green and no unresolved contradiction.
- [ ] Step 5: commit with message "Docs: record the voice app decisions and update the product docs".
