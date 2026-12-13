# 00. Agent guide

Read this file fully before writing code. Where this file and another document disagree, this file wins.

## 1. What you are building

One web app, one container, one core flow:

1. A doctor tells the patient the medicines aloud; Wispr Flow types the words into a text field.
2. App shows a numbered card built from the words.
3. Doctor fixes flagged gaps.
4. Doctor picks the patient's language and sees the exact lines the patient will hear, with English beside each.
5. Doctor confirms. The device speaks the card.
6. A QR code opens the patient page with play buttons, day strips, a self-check and a doctor view.

The main speaker is a private clinic doctor. A family caregiver can use the same screens by repeating the regimen back to the doctor or chemist; the card then states whether it was confirmed. This is a setting on one flow, not a second flow. The chemist is not a target user; do not build chemist-specific features.

This is a working prototype, not a full product. Do not build beyond `01-product-brief.md` section 4.

## 2. Hard rules from the hackathon

| Rule | What you must do |
|---|---|
| Starts with one command | `docker compose up --build` from the repository root starts everything |
| No secret keys needed | With no environment variables set, the main screen loads and the full core flow works |
| Missing key behaviour | A feature that needs a key degrades to its no-key path and shows a small "key not set" note. It never crashes and never blocks the flow |
| Own code | At least 300 lines written during the hackathon. No starter template with small changes |
| Public repository | No secrets, keys or `.env` files committed. Provide `.env.example` only |
| Voice-first | Entering the regimen by speaking is the main path. Typing is a fallback |

## 3. Hard rules from the product's safety design

These are not negotiable and must be visible in the code structure.

1. **Relay only.** The app restates what the speaker said. No diagnosis, no advice, no dose checking, no interaction checking. Answers to patient questions come only from fixed patterns. The phone app may add one chat line that code filters and that never states a medicine, dose or time (see D19 in `docs/DECISIONS.md`).
2. **Human sign-off.** No card, audio, QR code or patient page exists until the speaker presses Confirm.
3. **No model-written patient text.** Every sentence a patient hears or reads is assembled from the fixed patterns in `04-language-templates.md`. A language model may only produce structured fields for the speaker to review. (Phone app only: a model may add one short chat line that code filters; it never states a medicine, dose or time. See D19.)
4. **Never guess.** A missing amount, timing or duration stays empty and is flagged. No defaults are filled in.
5. **Show omissions.** Dictated words not used in any row are shown to the speaker as "not used".
6. **Special schedules pass through.** Anything the patterns cannot express is marked special; the patient hears the fixed "ask your doctor or chemist" sentence. No attempt is made to translate it.
7. **No personal data.** No patient name, phone number, age, sex, diagnosis or location is requested or stored. No analytics, trackers or third-party scripts.
8. **State the source.** Every card records who entered it and whether it was read back. A card entered by family from memory always says so, in text and as its first spoken line.
9. **Show the patient's lines to the speaker.** Before Confirm, the speaker sees every patient-language line with its English equivalent, both built from the same stored item.

## 4. Stack (locked)

| Layer | Choice | Reason |
|---|---|---|
| Backend | Python 3.12, FastAPI, Uvicorn | Small image, fast start, easy tests |
| Storage | SQLite through the standard library, one file in a Docker volume | No database server |
| Frontend | Static HTML, CSS and plain JavaScript served by the backend. No build step, no framework, no CDN | Nothing to compile; works with no outside network |
| QR code | `segno`, rendered server-side as SVG | Pure Python |
| Fuzzy matching | `difflib` from the standard library | No extra dependency |
| Tests | `pytest` with the FastAPI test client | |
| Speech out, no key | Browser `speechSynthesis` | Needs no key |
| Speech in, no key | Wispr Flow typing into the field; browser `SpeechRecognition` behind a microphone button where the browser offers it | Needs no key |
| Reading text, no key | Rule-based reader in `03-parser-spec.md` | Needs no key |
| Reading text, keyed | Not built for the web card. The phone app calls models through OpenRouter (`OPENROUTER_API_KEY`) | Optional upgrade |
| Speech out, keyed | Sarvam Bulbul text-to-speech | Optional upgrade |

**Scope of this lock.** It describes the web card. The repository now also holds a phone app in `mobile/`: Expo SDK 58 with a development build, `expo-router` and TypeScript, backed by the same FastAPI server under `/api/v2`. The Python backend stays the single backend. Details: `docs/superpowers/specs/2026-12-12-agentic-voice-app-design.md`; decisions D19 onward in `DECISIONS.md`. Hosted model calls (agent and photo reading) go through OpenRouter, not the Anthropic SDK.

The web card itself must stay free of a JavaScript framework. Do not add to it: a JavaScript framework, a bundler, a second container, Redis, an ORM, user accounts, or any dependency not needed by the core flow.

**VERIFY before writing keyed-mode code:** read the current OpenRouter and Sarvam API documentation. Do not write request shapes, parameter names or endpoints from memory. If documentation cannot be reached, leave the keyed path as a stub that reports "key not set" and finish the no-key flow.

## 5. Build order

Work in this order. Each step ends with its tests passing. Do not start a step before the previous one is green.

1. Repository skeleton, `Dockerfile`, `docker-compose.yml`, `/health`, static main screen. Check the clean start (`06-test-plan.md` section 4).
2. Rule-based reader with all fixtures from `03-parser-spec.md` passing.
3. Drug list loading and name matching.
4. Sentence assembly for English and Hindi with the fixture cards from `04-language-templates.md`.
5. Card creation, storage, retrieval, QR code, short code.
6. Speaker screens: who is speaking, dictate, review with patient-language check, hand-off. Card source recorded.
7. Patient page: play all, play each, day strips.
8. Marathi and Bengali patterns.
9. Self-check and doctor view. Then print slip, private card and play-here-only (`02-technical-design.md` section 4.5).
10. Keyed mode: language-model reading, then hosted speech. Only if steps 1 to 9 are done.
11. `README.md` at the repository root, `.env.example`, Flow dictionary file.

If time runs short, stop after step 9. Steps 1 to 7 are the minimum that satisfies the brief.

## 6. Working method

- Write the test before the code for the reader, name matching and sentence assembly. The fixtures in the specs are the tests.
- Keep functions small and pure in `reader`, `matching` and `sentences`. They take data in and return data out; no network, no database.
- Commit after each build-order step with a plain message.
- When a spec is unclear, choose the option that shows more to the speaker and says less to the patient. Then note the choice in `docs/DECISIONS.md`.
- Do not refactor or add features that no document asks for.

## 7. Definition of done

- `docker compose up --build` on a machine with no keys and no `.env` file serves the main screen at `http://localhost:8000`.
- The six-step core flow completes in no-key mode in Chrome on desktop and on Android.
- All tests in `06-test-plan.md` section 2 pass.
- The manual checks in `06-test-plan.md` section 3 pass.
- No patient-facing sentence can be traced to model output.
- The repository contains no secrets.

## 8. Note for the human teammate

The hackathon tracks Wispr Flow usage by the registered account email. Dictate prompts and instructions to the coding agent with Flow while building.
