# BolParchi documentation

BolParchi ("the slip that speaks") turns a doctor's spoken prescription into a medicine card that speaks to the patient in their own language. The doctor says the medicines once, the app reads them back as a numbered card for confirmation, and the patient hears the card in Hindi, Marathi, Bengali or English. A phone app adds a voice assistant for elderly patients and a family view for the people who look after them: dose check-ins, stock tracking, and alerts when a dose is missed or a medicine is running out. No AI model ever says a medicine, a dose or a time; those come from fixed sentence patterns built by code.

Start with the [project overview](overview.md): what it is, how it is built and why, in one read.

## Product

| File | What it settles |
|---|---|
| [product/product-brief.md](product/product-brief.md) | Problem, users, the one core flow, scope in and out, acceptance criteria |
| [product/ux-spec.md](product/ux-spec.md) | Screens, states, on-screen text, accessibility |
| [product/language-templates.md](product/language-templates.md) | Fixed patient sentences and word lists per language, and their review status |

## Architecture

| File | What it settles |
|---|---|
| [architecture/technical-design.md](architecture/technical-design.md) | System overview, modes, data model, API, storage, security, Docker |
| [architecture/reader-spec.md](architecture/reader-spec.md) | The rule-based reader: vocabulary, matching rules, flags, test fixtures |
| [architecture/module-interfaces.md](architecture/module-interfaces.md) | Inputs, outputs and field meanings of the core modules |
| [architecture/seed-data.md](architecture/seed-data.md) | The starter drug list and the dictionary export |
| [architecture/voice-app.md](architecture/voice-app.md) | The phone app: voice assistant, guardian view, reminders, photo reading |
| [architecture/ai-assistant.md](architecture/ai-assistant.md) | The AI answer mode with vetted drug facts and conversation memory |
| [architecture/patient-messages.md](architecture/patient-messages.md) | Patient messages to the guardian: kinds, urgency, delivery |
| [architecture/decisions.md](architecture/decisions.md) | The decision log: every choice that narrowed or changed a design, with its reason |

## Testing

| File | What it settles |
|---|---|
| [testing/test-plan.md](testing/test-plan.md) | Automated tests, manual checks, the clean-start check, accuracy measurements |
| [testing/manual-checks.md](testing/manual-checks.md) | Checks on real phones and PCs that automated tests cannot cover |

## API

| File | What it settles |
|---|---|
| [api/openapi.yaml](api/openapi.yaml) | The machine-readable contract for the `/api/v2` routes used by the mobile app |

## Pitch

| File | What it holds |
|---|---|
| [pitch/bolparchi-pitch-deck.pdf](pitch/bolparchi-pitch-deck.pdf) | The current pitch deck: market, competition, technical depth, risks |
| [pitch/bolparchi-first-pitch-deck.pdf](pitch/bolparchi-first-pitch-deck.pdf) | The first pitch deck: problem, solution and the spoken card |

## Screenshots

| Folder | What it holds |
|---|---|
| [screenshots/web/](screenshots/web/) | The web flow: start, doctor review, hand-off, patient card, print slip |
| [screenshots/mobile/](screenshots/mobile/) | The phone app: home, assistant answers, stock read-back |
