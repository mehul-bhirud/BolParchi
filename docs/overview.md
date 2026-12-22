# BolParchi: project overview

What BolParchi is, how it is built and why, in one read. For more depth, follow the links at the end of each section. Counts were taken in December 2026.

## 1. What it is

BolParchi ("the slip that speaks") turns a doctor's spoken medicine instructions into a card that speaks to the patient in Hindi, Marathi, Bengali or English. A phone app then helps the patient through the days after the visit, and tells a family member when something goes wrong.

It has two parts that share one backend:

| Part | Who uses it | What it does |
|---|---|---|
| **Web card** | A doctor in a clinic, then the patient | The doctor dictates. The server reads the words into a numbered card and marks anything missing. The doctor checks and confirms it. The patient opens it from a QR code or a 6-digit code and plays it. No app, login or phone number. A printed picture slip covers patients with no phone. |
| **Phone app** | An older patient at home, and a family member (the "guardian") | One voice button. The patient asks what is due, logs doses, asks what a medicine is for, adds prescriptions and stock by voice or photo, and can ask the family for help. The guardian is alerted to missed doses, low stock and urgent words. |

**The problem behind it.** In one Kolkata hospital, 96% of prescriptions could be read, yet only 40% of patients understood how often to take the medicine. The slip could be read and still not be understood. Sources are in the [README](../README.md#the-problem).

## 2. The idea that shapes the code

**The AI picks, the code speaks.**

A language model decides what the patient wants. It never says a medicine, a dose, a time or a medical fact. Those words are built by ordinary code from the database, from fixed sentence patterns in four languages, and from a table of checked drug facts. So a model mistake can lead to the wrong kind of answer, but not to an invented dose.

Three rules follow from it:

1. **Never guess.** A missing or conflicting value is left empty and shown, never filled in.
2. **A person confirms.** The doctor confirms the card. In the app, every change is read back and needs a spoken yes.
3. **Every outside service is optional.** With no keys at all, the rule-based reader, the phone's own speech and the keyword rules keep the app working.

## 3. Technology

| Area | Used | Why |
|---|---|---|
| Backend | Python 3.12, FastAPI, Uvicorn | One small service for the web pages, the web card API and the phone app API |
| Storage | Postgres (`psycopg`) or SQLite, chosen by `DATABASE_URL` | Postgres when hosted, one local file with no setup otherwise |
| Web card | Plain HTML, CSS and JavaScript | No build step, nothing loaded from other sites, and a strict Content Security Policy |
| Phone app | Expo SDK 58, React Native 0.88, React 19, TypeScript 6, Expo Router | One codebase for Android and iOS, with native microphone, camera, notifications and secure storage |
| Doctor's dictation | Wispr Flow | Types Hinglish, Hindi or English into any text box, so no integration is needed |
| Speech to text, voices, language detection, translation | Sarvam (Saaras v4, Bulbul v3) | Built for Indian languages. Each spoken line is made once, then cached |
| Understanding free speech | Claude Haiku 5.5, through OpenRouter | One short structured answer per turn |
| Reading photos | Gemini 4 Hydrogen, through OpenRouter | Reads prescription slips and medicine packs |
| Push alerts | Expo push service | Missed-dose, low-stock and urgent alerts |
| QR codes | `segno` | Pure Python, draws SVG |
| Tests | `pytest`, `jsonschema`, TypeScript type checks | See section 6 |
| Hosting | Docker Compose, Render, or Vercel with Neon Postgres | One container, or free hosted tiers |

Models are set by environment variables (`AGENT_MODEL`, `OCR_MODEL`), so changing one needs no code change.

## 4. How it works

### From dictation to card

1. The doctor's words arrive as text: *"Pan 40 ek goli subah khali pet 10 din."*
2. A **rule-based reader** splits them into medicines and reads name, strength, dose, times, food rule and days from word tables. No model is involved.
3. A **fuzzy matcher** maps brand names to generic names from a list of 38 brands.
4. Gaps, conflicts and unused words are flagged for the doctor.
5. The server rebuilds and rechecks the card when the doctor confirms. It rejects a card with open gaps.
6. **Sentence patterns** turn each row into fixed lines in the chosen language, which are spoken and cached.

More: [reader spec](architecture/reader-spec.md), [language templates](product/language-templates.md).

### One press of the voice button

```mermaid
flowchart LR
    A["Speech<br>to text"] --> B{"Was a question<br>pending?"}
    B -->|yes| F["Fixed sentences<br>and checked facts"]
    B -->|no| C{"Do the rules<br>recognise it?"}
    C -->|"yes, about 5 ms"| F
    C -->|no| D["One AI answer:<br>an action and fact ids"]
    D --> E["Code checks every field<br>against the records"]
    E --> F
    F --> G["Spoken reply"]
```

- Urgent words ("I feel sick", "help me") are caught by rules, so they never wait for a model.
- The AI call has a 4 second limit. If it fails, the rules answer instead.
- A spoken prescription and the photo of the slip are read separately and compared. Where they disagree, the value is left empty and the app asks.

More: [voice app](architecture/voice-app.md), [AI assistant](architecture/ai-assistant.md).

### Alerts

A background job, the **sweeper**, checks for missed doses and low stock every few minutes and sends alerts to the paired phone. It also retries alerts that failed to send. Alerts carry no medicine name, except when the patient reports that a medicine ran out.

More: [patient messages](architecture/patient-messages.md).

## 5. Engineering choices worth knowing

| Choice | What it solved |
|---|---|
| Rules first, then one AI call | A simple request fell from 930 ms to 4 ms, and an urgent one from 1,854 ms to 5 ms |
| The model returns ids, not text | Medical facts cannot be made up, and every one has a source link |
| Facts translated once, at build time | No live translation. 561 translations cost about ₹72 in total |
| One pending question at a time | A plain "yes" always answers the last question asked, even after a side question |
| Speech cached per sentence | A repeated line costs nothing and plays at once |
| Private links and no personal data | Cards use unguessable ids and the short code is rate limited. No name, phone number, age or login is collected |
| One storage layer for two databases | The same code runs on a laptop file and on hosted Postgres |

All 68 decisions, with reasons, are in the [decision log](architecture/decisions.md).

## 6. In numbers

| | |
|---|---|
| Automated tests | 999, all passing, in about 12 seconds with 6 workers |
| Backend code | about 7,300 lines of Python |
| Test code | about 6,500 lines of Python |
| Phone app code | about 3,800 lines of TypeScript |
| Phone app API | 14 routes, described in [OpenAPI](api/openapi.yaml) |
| Languages spoken | 4 |
| Medicines | 38 brands, 32 generics with checked facts |
| AI turn | 1.0 to 1.4 seconds for most, about 2.4 at the slowest |
| Cost of an AI turn | about $0.0003 |
| Running cost per patient | about ₹25 a month with every hosted service on (our estimate) |

## 7. Where it stands

Working today: the web card from dictation to print slip, and the phone app on Android and iOS as a development build.

Not done yet, and stated plainly:

- No practising doctor or real patient has used it.
- Hindi, Marathi and Bengali sentences and the translated facts still need a native speaker's review.
- The drug list and facts need a pharmacist's check before real use.
- Pairing a second phone works on the server, but the current app build does not show the screen for it.
- Whether it counts as a medical device in India is an open question.

## 8. Where to look in the code

| To understand | Start with |
|---|---|
| Reading dictated Hinglish | `app/reader.py`, `app/vocab.py`, `app/matching.py` |
| What the patient hears | `app/sentences.py`, `app/patterns/` |
| A voice turn from start to end | `app/agent/turn.py`, then `rules.py`, `answer.py`, `verify.py`, `replies.py` |
| Photo reading and comparison | `app/ocr/` |
| Missed-dose and stock alerts | `app/sweeper.py`, `app/push.py` |
| Storage | `app/store.py` |
| The phone app | `mobile/` |
| Drug facts | `app/data/drug_facts.json` |

Next: the [documentation index](README.md) or the [technical design](architecture/technical-design.md).
