# BolParchi voice app: design

API contract: [`docs/api/openapi.yaml`](../api/openapi.yaml). Decisions log: [`docs/architecture/decisions.md`](decisions.md) (entries D19 onward cover this app).

## 1. Intent and why

Today BolParchi turns a doctor's dictation into an anonymous speaking card. It does one job well: the prescription is said once and can be heard again. It does not help with what happens after the clinic: an elderly patient on four medicines forgets which one is due, forgets whether the morning dose was taken, and runs out of tablets. The family finds out late.

The new product is a phone app with one primary control, a big voice button. The patient presses it and asks "which medicine now?", says "I took it", or says "I want to record a prescription". The app answers aloud. A family member (the guardian) on another phone sees the same regimen, adds stock by photographing the medicine packs the family bought, and is alerted when doses are missed or a medicine is about to run out.

The web app stays and keeps working. The new product is added beside it, on a new API under `/api/v2`, and reuses the reader, the drug matching, the sentence patterns and the voice cache.

## 2. Goals

- A patient who cannot read can run their day by voice alone: ask what is due, log doses, hear reminders.
- A prescription can be captured by speaking it and then photographing the slip, with the two sources checked against each other.
- A guardian gets stock and adherence information and is alerted without having to ask.
- Everything works with no API keys, so the app can be built and tested on an emulator. Each keyed feature turns on by itself when its key is set.
- The core safety property survives the move to an agent: no medicine, dose or time is ever produced by a model.

## 3. Non-goals and anti-goals

Non-goals for this build:

- No fine tuning of any model.
- No on device OCR (reading text from images). The interface allows it later.
- No accounts, logins, phone numbers or any personal identifier.
- No diagnosis, no dose advice, no interaction checks, no "is this safe" answers.
- No languages beyond Hindi, Marathi, Bengali and English. No Tamil, Telugu and so on yet.
- No web version of the new app.

Anti-goals (outcomes the design must make impossible):

- An AI generated sentence that states a medicine, a dose, a time, a count or a stock figure.
- A regimen, a stock change or a logged answer saved without a spoken yes from the user.
- A medicine name on a lock screen or in a push notification.

## 4. Constraints

- Backend stays Python and FastAPI in `app/`, same SQLite or Postgres choice as today (`app/store.py`).
- The patient is often elderly, speaks Hindi, Hinglish or English, and may be unsteady with a touch screen. Text must be large, the mic button must be the obvious control, and every answer must be spoken as well as shown.
- Hosted voice (Sarvam Bulbul v3) has a daily character budget and terms that forbid sharing generated audio as files (D16). Push notifications never carry audio.

## 5. Decisions and approaches considered

### 5.1 How the agent speaks: options A, B, C

The agent must understand free speech ("do baje wali goli le li") and answer in natural language. The risk is a model saying a wrong dose.

| Option | What it means | Verdict |
|---|---|---|
| A | The model writes every reply, grounded in tool results. | Rejected. A single hallucinated digit is a dosing error, and it cannot be tested exhaustively. |
| B | Medicine facts come only from fixed sentence patterns built by server code. The model may add one short chat line per turn, which code filters. | **Chosen.** |
| C | No model at all: keyword rules only. | Kept as the fallback, not the product. It cannot follow free speech, but it makes the no key mode work. |

Option B, in detail. Every fact (names, strengths, amounts, times, counts, stock days) is built by server code from stored data and the per language pattern files, the same way the web card is built. The model, when a key exists, only chooses which action to run and which stored facts to speak, and may add one short friendly line ("Good, keep it up"). Code rejects the chat line, and drops it silently, if it:

- contains any digit: ASCII (0 to 9), Devanagari (० to ९) or Bengali (০ to ৯);
- contains any number word from the vocabulary tables in `app/vocab.py` (after `vocab.fold`);
- contains a frequency, multiplier or number word beyond those tables (once, twice, double, half, dozen, eleven to a hundred, ek baar, dugna, दुगना, দুবার and the like), a dose or unit word (dose, tablet, pill, goli, गोली, गोळी, বড়ি and the unit words in the pattern files) or a time of day word (tonight, morning, raat, subah and the slot words in the pattern files);
- contains any medicine, brand or generic name, taken from the patient's own regimen and the bundled drug list, compared after `vocab.fold`; or
- is longer than 120 characters.

Because the filter is strict, it will drop some harmless lines (English "do" is a number word in the Hindi table, so "do you..." is rejected). That is the safe direction and costs nothing: the facts still arrive.

The product promise changes with this choice. Before: "No AI writes what the patient hears." Now: **"No AI says a medicine, a dose or a time."** See D19 in the decisions log.

### 5.2 Reading photos: on device or hosted

| Option | Reason for and against |
|---|---|
| On device small model (Gemma 4 E2B) | Works offline and keeps images on the phone. But the model is 2.7 to 3.8 GB to download, read 20 of 45 handwritten medicines in one study, and took about 61 s per image. |
| Hosted model | Best verified benchmark (RF-OCRv2 86.7%, JSON validity 93.6%), about $0.009 and 13 s per image, no download. Images leave the phone. |

**Chosen: hosted for the prototype, behind one interface** so an on device model can replace it later without touching the callers. The interface is `read_image(kind, image_bytes, mime) -> dict` where `kind` is `prescription` or `pack`. Providers:

- `openrouter`: every hosted model call goes through OpenRouter (`POST {OPENROUTER_BASE_URL}/chat/completions`, OpenAI compatible, bearer key). One user message holds the instruction text and one `image_url` part carrying the photo as a base64 data URL. `response_format` is `json_schema` with `strict` true and our schema, and `provider.require_parameters` is true so the request only reaches providers that honour it. The model is `OCR_MODEL`, default `google/gemini-4-hydrogen`; a different vision model is a config change. The schema stays inside the strict `json_schema` subset (types, enums, items, properties, required, anyOf, additionalProperties); no regex patterns. Calls use `httpx`; there is no Google or Anthropic SDK.
- `fixture`: returns canned JSON found by image hash or file name, from `app/fixtures/ocr/` (inside the Docker image) and then `tests/fixtures/ocr/*.json`. Used in tests and on emulators with no keys. With `OCR_FIXTURE_DEFAULT=1` (off by default, only for trying the app with no key), an image that matches no fixture reads as the sample `demo_prescription.json` or `demo_pack.json`, so a phone or emulator camera photo still works without a key.

`OCR_PROVIDER` is `auto`, `openrouter` or `fixture`. With `auto`: openrouter if `OPENROUTER_API_KEY` is set, else fixture. No fine tuning is done now; the reason is cost and the lack of labelled Indian slips. The photo is sent for reading and is not stored. Only the dictation audio is kept (as a recording, for the doctor's later review).

### 5.3 Expo Go or a development build

**Development build, not Expo Go.** `expo-speech-recognition` needs native code that Expo Go does not ship, remote push needs a native build, and Expo Go supports only the latest SDK while SDK 59 is still in prerelease. The cost is one native build per platform (one at a time, disk is tight). The app is Expo SDK 58 with `expo-dev-client`. `expo-dev-launcher` 58.1.1 uses an iOS 27.1 toolbar API that fails to compile on Xcode 27.0, so `mobile/patches/` carries a `patch-package` patch (applied by `postinstall`) that switches that block off; drop the patch once a fixed release ships.

### 5.4 Identity

**No accounts.** A device registers and receives a random secret token (stored hashed on the server). A patient device creates a patient. A guardian links by a 6 digit pairing code shown on the patient phone, valid 10 minutes, usable once. Requests carry the token as a bearer token. Reason: logins and phone numbers are friction and personal data, and the existing product promise is "no personal identifier". The cost: a lost phone loses its identity. A new patient device starts a new patient, and a guardian re-pairs with a fresh code. This is a known limit.

### 5.5 Spoken yes for every state change

A new regimen, added stock and a dose logged by answering a "did you take it?" question are each read back by a fixed pattern and need a spoken yes. Yes and no are recognised first by deterministic word lists in all four languages. If the answer is neither, or is both, the app asks again. Pending confirmations are stored on the server per patient and expire after 5 minutes (15 minutes for the add-medicine steps, D61). The "did you take it?" question for an unconfirmed dose is itself the readback, so a yes to it is the confirmation. A dose the patient volunteers ("I took the morning tablet") is read back as a question and needs a yes too, so there is one rule, not two (decision D24).

### 5.6 Reminders are in, photo reading is in

Two earlier "Never" items are reversed (see D20 and D21). Reminders: the guardian needs them. Photo reading: pack photos are the only practical way for a family to add stock, and a prescription photo cross checks the dictation. Both reversals come with the checks in this document.

## 6. Architecture

```mermaid
flowchart TD
    A[Phone: voice button, camera] -->|POST /api/v2/turn multipart| B[Auth: bearer token to device and patient]
    B --> C{Audio and Sarvam key?}
    C -->|yes| D[Sarvam STT saaras:v4]
    C -->|no| E[Device transcript]
    D --> F[Transcript]
    E --> F
    F --> G{Pending action for this patient?}
    G -->|yes| H[Resolve: yes or no, dictation text, or image]
    G -->|no| I{OpenRouter key?}
    I -->|yes| J[Structured model answer: one action and fact ids, but urgent words and short plain requests use the rules D52 D55]
    I -->|no| K[Rules router: keyword intents]
    J --> L[Deterministic handler]
    K --> L
    H --> L
    L --> M[Fixed pattern fact lines]
    L --> N[Optional chat line, filtered]
    M --> O[TurnResponse: lines, action, state_version, debug]
    N --> O
    O -->|audio_url when hosted voice| P[GET /api/v2/audio/key from spoken_lines only]
    O -->|else| Q[Device voice, expo-speech]
```

### 6.1 Backend layout

| Path | Role |
|---|---|
| `app/domain/` | Pure functions: `schedule`, `doses`, `stock`, `escalation`. No I/O. Every function that needs time takes `now` as an argument. |
| `app/ocr/` | OCR providers behind `read_image`, and fusion of voice and photo results. |
| `app/agent/` | Reply builder (`replies`), chat line filter (`chatfilter`), rules router and yes/no and number parsing (`rules`), structured model answer (`answer`), answer checks (`verify`), turn orchestrator (`turn`). |
| `app/stt.py` | Speech to text. Sarvam `saaras:v4` when `SARVAM_API_KEY` is set. |
| `app/push.py` | Expo push client. |
| `app/api_v2.py` | The `/api/v2` router, mounted in `app/main.py`. |
| `app/store.py` | Extended with the new tables, same SQLite and Postgres dual support. |
| `app/patterns/agent/{hi,en,mr,bn}.json` | Agent reply templates, keyed by reply id. Marathi and Bengali are marked "not yet reviewed". |

### 6.2 Speech in

When audio and `SARVAM_API_KEY` are both present, the server calls Sarvam `saaras:v4` with mode `codemix` (keeps Hinglish and brand names in Latin script) and sends the patient's medicine names as `keyterms` (the API accepts up to 50 terms of at most 64 characters). The REST endpoint accepts 30 seconds of audio per request. A dictation can be longer, so the server splits longer audio into consecutive pieces of at most 29 seconds, transcribes each and joins the text; if any piece fails, the transcript sent by the device is used instead. Without a key, or without audio, the device's own speech recognition transcript is used. The response says which one was used in `debug.stt`.

### 6.3 Understanding the request

With `OPENROUTER_API_KEY`, `answer.answer` makes one OpenRouter chat completions call to the model in `AGENT_MODEL` (default `anthropic/claude-haiku-5.5`). The request sets `response_format` to a strict `json_schema`, `provider.require_parameters` true, `reasoning.enabled` false and `max_tokens` 300, with a 4 s timeout (2 s to connect). The reply is one JSON object: an optional action (a tool name from the table below plus opaque `medicine_ids`, a closed slot enumeration, time, taken and kind), fact ids, medicine references, a `clinical` flag and an optional short free text. Because `require_parameters` does not guarantee the schema is enforced, the reply is checked locally. A timeout, an error, a cut-off reply (`finish_reason` length) or bad JSON falls back to the rules router (D52, D58). A patient's urgent words skip the call and send `notify_guardian` with that kind at once (D52). A short sentence (8 tokens or fewer, no negation or correction word, no day-shift word such as kal or tomorrow, no phrase of any other intent) whose rules answer is `start_prescription`, `start_add_stock`, `stock_status`, `day_schedule`, `help`, `adherence_summary` or `what_now` is answered by the rules with no call (D55). `verify.verify` then replaces the medicine ids, slot, time and taken with values read from the transcript by the rules, keeps fact ids only from the patient's own medicines, and passes the free text through the chat filter. The chosen action runs through the same deterministic handlers. The prompt asks for free text in the device language as a short acknowledgement only, never stating what was done, said, sent or found. Design: `docs/architecture/ai-assistant.md`.

| Tool | Who may use it | What it does |
|---|---|---|
| `what_now` | patient, guardian | Doses due in the current window, else the next one. |
| `day_schedule` | patient, guardian | Today's four slots and what is in each. |
| `log_dose(slot, medicine_ids optional, taken)` | patient | Starts a confirmed dose log. |
| `start_prescription` | patient, guardian | Begins the dictation then photo flow. |
| `start_add_stock` | patient, guardian | Opens the stock step that sets what is at home (see D61 in docs/architecture/decisions.md). |
| `stock_status` | patient, guardian | Days left per medicine, or "no stock added yet" until a pack adds stock. |
| `adherence_summary` | guardian | Taken, missed and unconfirmed counts for the last days. |
| `notify_guardian(kind)` | patient | Tells the guardian one of four things: `doing_well`, `medicine_out`, `unwell`, `need_help` (D51). Creates an alert of that kind and pushes it right after the reply (before it on Vercel, D53). A bare "tell my family" asks what to say (`notify.ask_what`). Urgent words are sent even over an open question (not dictation). Limits: 2 `doing_well` per local day, the same urgent kind once per 10 minutes. |
| `set_slot_time(slot, hh:mm)` | patient, guardian | Reads the new time back (`slot.confirm_prompt`) and holds a `confirm_slot_time` pending action; a spoken yes applies it. Only when the transcript itself says the slot and the time (the model's values are checked against the rules parse); otherwise `not_understood`. |
| `stop_medicine(medicine_id)` | patient, guardian | Reads back one medicine by its fixed pattern and needs a spoken yes. On yes the medicine becomes inactive, its end date is today and its future pending doses become skipped. |
| `help` | all | Says what can be asked. |
| `not_understood` | all | Fallback reply. |

The tool list sent to the model is filtered by the caller's role, so a guardian cannot log a patient's dose and a patient cannot read the adherence summary (decision D33). Without the key, `app/agent/rules.py` maps keywords in the four languages to the same tools, so the whole app still works.

### 6.4 The turn response

`POST /api/v2/turn` takes multipart form data: optional `audio` (WAV), optional `transcript` (from the device), optional `image` or repeated `images`, and a JSON `context` field with `event` (`press`, `app_open`, `notification`, `image`) and an optional `pending_id`. The response has:

- `lines`: items of `{key, kind (fact or chat), language, text, audio_url optional}`;
- `action`: `{type (none, confirm, start_dictation, open_camera, ask_photo, ask_stock), camera_kind (prescription or pack), pending_id}`;
- `state_version`: an integer that rises on every state change, so the phone knows when to refresh its day strip;
- `debug`: `{intent, router (llm or rules), stt (sarvam, device or none), ocr (provider), reply_ids}`. `reply_ids` lists the template ids used, which the scenario tests check.

Limits: audio up to 6 MB, up to 6 images of 8 MB each (JPEG or PNG), at most 8 files and 40 MB for the whole request. A larger upload gets 413 `too_large`.

The exact schemas are in `docs/api/openapi.yaml`, which is the contract; the mobile client types are written from it.

### 6.5 Audio route

`GET /api/v2/audio/{key}` rebuilds sound only from the `spoken_lines` table, which the server fills when it builds a reply. It never accepts text from a client. It reuses `tts.Voice`, so the per line cache and the daily character budget (`TTS_DAILY_CHARS`) apply. If hosted voice is off, over budget or failing, the route returns an error and the phone speaks the same text with `expo-speech`.

### 6.6 Reply patterns

Reply text lives in `app/patterns/agent/{lang}.json`, keyed by reply id (for example "what now, due", "what now, nothing due", "dose logged", "ask about a missed dose", "read back this stock change", "say yes or no"). A medicine's name, amount and unit inside a reply reuse the existing sentence patterns (`app/sentences.py`), through a small new helper that returns a dose phrase such as "one tablet". The same ids are used in all four languages, and a test checks that every id exists in every language file.

## 7. Data model

All new tables live in `app/store.py` and are created the same way the current ones are (SQLite and Postgres).

| Table | Columns | Notes |
|---|---|---|
| `patients` | `id`, `language`, `tz` (default `Asia/Kolkata`), `slot_times` (json) | One per patient device. |
| `devices` | `id`, `token_hash`, `role` (patient or guardian), `patient_id`, `push_token`, `language`, `created_at` | The token is shown once and stored hashed. A guardian device links to one patient. |
| `pairing_codes` | `code`, `patient_id`, `expires_at`, `used_at` | 6 digits, 10 minutes, single use. |
| `medicines` | `id`, `patient_id`, `item` (json, the existing reader item shape), `brand`, `generic`, `start_date`, `end_date` (null when ongoing), `active`, `schedulable`, `source` (voice, photo or both), `created_at` | The item gains two optional keys: `provenance` (field to source) and `conflicts` (field to both values; stored as a list of `{field, voice, photo}`, served by `GET /medicines` as an object keyed by field). |
| `dose_events` | `id`, `patient_id`, `medicine_id`, `dose_date`, `slot`, `status` (pending, taken, missed, skipped), `answered_at`, `source` | One row per medicine, date and slot, created when the day is first needed. |
| `stock` | `medicine_id` (key), `units`, `updated_at` | Units are numeric so half tablets work. |
| `stock_events` | `id`, `medicine_id`, `delta`, `reason`, `created_at` | Every change, including each taken dose. |
| `pending_actions` | `patient_id` (key), `kind`, `payload` (json), `expires_at` | At most one open question per patient. |
| `alerts` | `id`, `patient_id`, `kind` (missed_doses, low_stock, doing_well, medicine_out, unwell, need_help; older rows may say patient_request), `payload` (json), `created_at`, `delivered_at` | Payload holds ids and counts. A patient message adds `urgent` and the patient's own `words` (at most 200 characters), and `medicine_out` may add `medicine_id`. |
| `recordings` | `id`, `patient_id`, `path`, `transcript`, `created_at` | Dictation audio kept for review. |
| `spoken_lines` | `key` (key), `language`, `text` | Written by the server; the only source for the audio route. |

Pending action kinds: `dictation`, `photo_prescription`, `confirm_regimen`, `stock_entry`, `stock_units`, `confirm_stock`, `confirm_dose`, `confirm_stop`, `confirm_slot_time`, `retro` (`photo_pack` and `units` are no longer opened; see D61 in docs/architecture/decisions.md). Only one is open at a time, and it belongs to the device that opened it: only that device can answer it, and other devices never see its `pending_id`; a yes or no from another device gets `not_allowed`, and any other request from it routes normally (but cannot open a new question while one is open). While one is open, only its answer (yes, no, the dictation, the image, a number) or a cancel word is accepted; any other speech gets the same question again. Expired ones are removed when next looked at.

## 8. Flows

### 8.1 Recording a prescription

1. The user says they want to record a prescription. The `start_prescription` tool opens a `dictation` pending action. The reply says "speak the medicines" and the action is `start_dictation`, so the phone starts listening on its own.
2. The next turn carries the dictation. The transcript goes through the existing reader and matching (`app/pipeline.read_text`). The audio is stored as a recording. The pending action becomes `photo_prescription` and the action is `ask_photo`: the app asks whether there is a photo of the slip. A yes opens the camera, the phone also shows Camera and Upload buttons, and a no or "skip" goes on with the voice alone (D60).
3. An image turn runs OCR, then fusion (below). Fields that are still empty are asked for one at a time (D62). The reply reads back every medicine through the sentence patterns, plus any flags, and opens `confirm_regimen`.
4. A spoken yes saves the medicines with start date today, and the stock step (8.3) opens. A spoken correction is applied and read back again. A bare no asks what to change when the agent model is on, and cancels when it is not. While the flow is open nothing else reaches the assistant until it is saved or cancelled (D61).

### 8.2 Fusion of dictation and photo

The rules are deterministic and follow the spirit of D9: never resolve silently.

- Pair a voice medicine with a photo medicine when `matching.match_item` gives the same matched brand, or when the folded names are equal.
- A field both sources agree on is kept.
- A field only one source has is kept, marked with its source, and read back.
- A field with two different values is left empty and flagged, showing both values.
- A medicine only on the photo is included and flagged "from photo only".
- A photo unit is one of tablet, capsule, ml, spoon, drops, puff, application or null (a schema enum). Any incoming unit is normalised through `vocab.UNIT_WORDS` (case, plural, tab, cap); an unknown one becomes empty and raises `unit_missing`, so the medicine is not scheduled. Units compare case-insensitively.
- A photo medicine with a null or blank name is dropped.
- A medicine with a blocking gap or conflict, or a special schedule, is saved as not schedulable (no reminders, no stock math) and read back as "ask your doctor".

Blocking gaps are the existing flags `amount_missing`, `unit_missing`, `timing_missing` and `name_ambiguous`. An unmatched name is not blocking (it is spelled as heard). As needed medicines have no daily doses, are saved as not schedulable, and are read back normally.

A missing duration (`duration_missing`) is not blocking. The medicine is saved as ongoing (no end date), keeps the flag, and its readback adds the fixed line `rx.duration_not_said`, which says the number of days was not said and asks the patient to ask the doctor how long. Doctors often leave the days out for ongoing medicines, so blocking them would silence reminders for the patients who need them most. The line is spoken only when no source said a duration: when the voice and the photo gave different days, the conflict line already covers it and `rx.duration_not_said` is skipped. After fusion the medicines are numbered 1 to N in readback order. The gap is spoken, never filled (decision D35).

### 8.3 Adding stock from a pack photo

`start_add_stock` opens the stock step (`stock_entry`) and the action is `ask_stock` with the pack camera. The patient says or photographs what is at home, the app reads the counts back, and a yes sets the stock to that total and records a stock event. When the patient asked to add stock, the count is added to what is there instead (D67). OCR returns brand, strength, units per pack and expiry; the expiry is read back, not stored, and no expiry logic is built. See D61 in docs/architecture/decisions.md.

### 8.4 Doses and the day

- **Slot times.** Defaults are morning 08:00, afternoon 13:00, evening 18:00, night 21:00 in the patient's time zone. They can be changed per patient.
- **Dose instances.** One per schedulable medicine, per day, per slot, from `start_date` to `end_date`. The end date is start plus `duration_days` minus 1; with `continue`, or with no duration said, there is no end. On the start date, slots that had already passed when the medicine was saved are not created, so no dose is owed that the patient was never told to take. Status is pending until answered.
- **What now.** The doses whose slot time lies from 1 hour before to 3 hours after now. If there are none, the next upcoming slot.
- **Unconfirmed.** A pending dose more than 3 hours past its slot. On any patient turn or `app_open`, the agent first asks about the oldest unconfirmed slot within the last 24 hours, one question per turn, grouped by slot. Yes means taken, no means missed. Unconfirmed past 24 hours becomes missed by the sweep.
- **Stock.** A taken dose decrements stock by the amount, only when the unit is countable (tablet or capsule). Liquids are not counted. `days_left` is stock divided by daily units, rounded down. Stock never goes below zero. A countable medicine has no day count until a pack or top-up adds stock: `GET /medicines` returns `stock_added` (false until then) and a null `days_left`, and the guardian list shows "no stock added yet" (D50).
- **Skipped** is set by the system, not the patient: when a medicine is replaced or stopped, its future pending doses become skipped and do not count as missed. A patient who says they did not take a dose is logged as missed.
- **Stop.** `stop_medicine` reads the medicine back by its fixed pattern (`stop.confirm_prompt`) and holds a `confirm_stop` pending action. On a spoken yes the medicine becomes inactive, its end date becomes today, its future pending doses become skipped, and the reply is `stop.done`. A no leaves everything unchanged.
- **As needed medicines** have no doses and no run out estimate.

### 8.5 Escalation and the sweep

- **Missed doses.** Alert the guardian when the doses in a rolling 48 hours that are either missed or not confirmed reach `MISSED_ALERT_THRESHOLD` (default 2). A dose is not confirmed when it is still pending more than 3 hours past its slot (see Unconfirmed in 8.4). A patient who never opens the app therefore triggers the alert the same day. The alert payload gives the two counts separately (`missed_count` and `not_confirmed_count`), and the guardian text (reply id `alert.missed_doses`) says "not confirmed" for the second. At most one such alert per patient per calendar day (patient time zone). The rule is decision D36.
- **Low stock.** Alert when `days_left` is at most `LOW_STOCK_DAYS` (default 3). Once per medicine until its stock rises. A medicine whose stock was never entered raises no alert.
- **Sweep.** `run_sweep(now)` auto marks stale pending doses as missed, evaluates both alert rules and sends pushes. It is called by `POST /api/v2/internal/sweep` (header `X-Sweep-Secret` equal to `SWEEP_SECRET`), and by an in process asyncio loop every `SWEEP_INTERVAL_S` seconds (default 300) when `RUN_SWEEPER=1`. A serverless host uses the endpoint with an external scheduler.
- **Delivery.** Every undelivered alert of the last 48 hours (including a patient's "tell my family" request) goes out by Expo push when the guardian device has a push token (the Expo service takes up to 100 messages per request), and are always available by polling `GET /api/v2/alerts?since=`. Missed-dose and low-stock text never contains a medicine name. Patient message text (D51) quotes the patient's words and, for `medicine_out`, names the medicine. The patient's own turn pushes that patient's undelivered alerts through the same `send_pushes` helper the sweep uses, right after the reply on a long-running host and before it on Vercel (D53); a failed push stays undelivered and the next sweep retries it. Urgent patient messages are sent with priority `high`.

## 9. Mobile app

Expo SDK 58 with a development build and `expo-router`, in `mobile/`. Android package and iOS bundle id are both `com.bolparchi.app`. The API address comes from `EXPO_PUBLIC_API_URL` (Android emulator `http://10.0.2.2:8000`, iOS simulator `http://localhost:8000`). Cleartext HTTP is enabled so a development build can reach a server on the local network: `mobile/app.config.ts` allows it on iOS and Android unless `APP_ENV` is `production`. A production build must set `APP_ENV=production` and use HTTPS. Pinned versions are in `mobile/package.json`; add packages with `npx expo install` so Expo resolves the compatible versions. Node 22.18 or newer is required, because the mobile check scripts run `.ts` files directly (type stripping is on by default from 22.18; older 22.x needs `--experimental-strip-types`).

Screens:

- **Onboarding**: choose the language. Every phone starts as a patient device (D61).
- **Home**: one big Speak button. Tap to start, tap again to send; it also sends after 2 seconds of quiet once speech was heard, and a tap while the app is speaking stops the voice and listens. Above it: a large next-dose card with the other periods as small chips (reloads `GET /today` whenever `state_version` changes), a banner for each new alert, and the conversation as large text bubbles (the last 50 exchanges, kept while the app is open). Camera and Upload buttons appear when the app asks for a photo, and pack photos can be queued and sent together. A "Type instead" box serves emulators and accessibility. When the home becomes active (launch or return to the foreground) the phone sends one turn with event `app_open`, at most once per 10 minutes, so the agent can ask about unconfirmed doses.
- **Medicines** (pop-up from the header): each medicine with strength, dose, food, days left, units at home, course end and family alerts, plus period chips that set its own time (D64).
- **Pair**: the patient phone shows the 6 digit code; the guardian speaks or types it. The screen is still in the code but nothing links to it for now (D65).
- **Settings**: language, medicine times, and the server address in development builds (it must be an `http://` or `https://` address; a bare host gets `http://`). Sign out asks first, because the medicines and history on this phone are no longer reachable afterwards. Sign out and a rejected token cancel the daily reminders, and sign out also clears the device's push token on the server, best effort.

Modules under `mobile/src/`: `api` (client and types written from the OpenAPI file), `voice` (the voice button hook and `speak(lines)`, which plays `audio_url` with `expo-audio` and otherwise uses `expo-speech` with `hi-IN`, `en-IN`, `mr-IN` or `bn-IN`, one line after another), `camera` (`capture(kind)` returning a JPEG with the long edge at 1600 px), `notify`, `state`.

The `action` in every response drives the screen: `start_dictation` starts listening, `open_camera` opens the camera (gallery on emulators), `confirm` starts listening for yes or no. The `pending_id` of the last response is sent with the next turn, and a photo is sent as an image turn with that `pending_id`; cancelling the camera sends nothing and the question stays open.

Reminders: the phone schedules a daily local notification for each slot that has medicines, with generic text, using `expo-notifications` daily triggers. Tapping one opens Home and sends a turn with event `notification`. Local reminders do not need a server or push. On Android, exact timing needs the exact alarm permission; without it delivery is best effort, which is acceptable. Guardian phones register an Expo push token if one is available (it needs a development build, an EAS project id and FCM, so it is optional), poll alerts when the app is in the foreground and every 15 minutes while it is open, and show a local notification for each new alert, with per-kind text and no medicine names (the first poll on a device only records a cursor, the newest alert or the epoch when there are none, so old alerts do not appear at once but the next new alert does). If push is not available, polling still works.

## 10. Reader fixes

Three reader bugs were found in review and fixed (D30 to D32):

- Two medicines in one sentence merge ("Pan 40 ek goli subah, Pan D ek goli raat" gives one item). A segment is now split at a comma when both sides carry a name plus a schedule field or a strength. This narrows D2.
- Generic names in the drug list are not matched ("Losartan 50"). Matching now also considers the generic column.
- Leading verbs and fillers glue onto names ("Take paracetamol 500", "mujhe Pan 40"). A closed list of leading words is stripped.

## 11. Safety rules

1. Medicine names, strengths, amounts, times, counts and stock days come only from fixed patterns.
2. The chat line filter drops, never repairs.
3. Every saved change needs a spoken yes. Pending actions expire (5 minutes, or 15 in the add-medicine steps) and cannot be applied twice.
4. Yes or no is decided by per language word lists first. A yes is only a short answer: the whole reply is yes words, or a one or two word yes opens it and no denial, wrong word or question word follows. Questions, mixed and unclear answers ask again.
5. Fusion never resolves a conflict silently, and a medicine with a gap is never scheduled.
6. Notifications carry no medicine names. Audio is never shared as a file.
7. The audio route takes only a key that the server wrote.
8. There is no diagnosis, advice, dose checking or "is this safe" answer. The agent has no tool for it, and the `not_understood` reply is used.
9. Images are sent only to the OCR provider the operator configured, and are not stored.

## 12. Testing

Backend tests are functional only: real behaviour through real code paths, with fake STT, language model, OCR, TTS and push clients. A config driven scenario harness runs `tests/scenarios/*.json`. A scenario is a sequence of turns (role, transcript or fixture image, clock time) with the expected reply ids and expected state facts. Adding a case is a data change. The format is kept general so a repro or verify flag can be added later. The harness sets the clock through an injectable clock, so time based rules are tested without waiting.

Mobile: `npx tsc --noEmit`, `npx expo-doctor`, `node scripts/logic-check.ts`, `node scripts/contract-check.ts` against a running backend, and runs on the iOS simulator and an Android emulator with a backend in no key mode.

## 13. Known limits and open points

- Missed-dose alerts can fire for a dose the patient did take but did not confirm, because the app was not opened. The guardian sees "not confirmed" rather than "missed" to make this clear. Whether a shorter or longer grace period is right is a product choice for later.
- The reply and chat filters are strict and may drop a harmless chat line.
- A long dictation is split into pieces for Sarvam; a split inside a word may cost accuracy. The device transcript is the fallback.
- Hosted OCR sends images off the phone. This must be said to users in the consent text before real use.
- Marathi and Bengali agent replies await native speaker review.
- A lost phone means a new identity; there is no recovery by design.
- Not tested with real patients, guardians or doctors.

## 14. Decisions recorded (full log in `docs/architecture/decisions.md`)

| # | Decision |
|---|---|
| D19 | Agent voice option B. The promise becomes "No AI says a medicine, a dose or a time". |
| D20 | Reminders are in. Reverses the earlier "not doing reminders" scope line and the product brief "Never" list. |
| D21 | Photo reading is in. Reverses the product brief "Never" list. |
| D22 | OCR is hosted behind one interface, with OpenRouter and fixture providers (the original Gemini and Claude direct providers were replaced by D37). |
| D23 | Identity by device token. No accounts. Guardian pairs by a 10 minute code. |
| D24 | Every state change is read back and needs a spoken yes. 5 minute server side expiry. |
| D25 | No key mode must fully work. Each keyed feature switches on independently. |
| D26 | Expo development build, not Expo Go. |
| D27 | Fusion never resolves silently. Extends D9. |
| D28 | Dose engine rules: windows, 24 hour retro, 48 hour rolling alert. |
| D29 | Notification text never contains medicine names. |
| D30 | Reader splits a segment at a comma when both sides carry a name and a schedule field or strength. Narrows D2. |
| D31 | Reader matches generic names as well as brands. A generic counts only when the whole generic equals the heard name; one part of a combination never sets a match, so an unsaid ingredient is never filled in. |
| D32 | Reader strips a closed list of leading words. |
| D33 | Tools are filtered by role. A guardian cannot log doses. |
| D34 | Sweep is an endpoint plus an optional in process loop. |
| D35 | A medicine with no duration said is scheduled as ongoing, not blocked. The gap is read back (`rx.duration_not_said`) and never filled, and `stop_medicine` ends a medicine by voice with a spoken yes. Reason: doctors often omit days for ongoing medicines, so blocking them would silence reminders for the very patients who need them. |
| D36 | Missed-dose alerts count doses that are missed or not confirmed (pending more than 3 hours past the slot) in the rolling 48 hours. Threshold and once per local day are unchanged. Reason: the guardian needs to know the same day, not only after the patient opens the app or a day passes. |
| D37 | Every hosted model call (image reading and the agent) goes through OpenRouter, not the Google or Anthropic SDKs. Models are picked by name (`OCR_MODEL`, `AGENT_MODEL`). Reason: one key and one bill for every model; models are picked by name. |
| D48 | The phone sends `app_open` once when the patient home becomes active (at most once per 10 minutes); sign out asks first and cleans up reminders and the push token; a failed session check shows the retry screen. |
