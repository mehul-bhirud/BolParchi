# BolParchi build docs

BolParchi ("the slip that speaks") is a voice-first web app for the Scaler x Wispr hackathon, Round 2, theme **Healthcare access**. A private clinic doctor tells the patient the medicines once, aloud. The app turns those words into a confirmed, numbered card and speaks it to the patient in the patient's language. A family caregiver can make the same card by repeating the medicines back to the doctor or chemist.

The design first targeted chemists. A social audit dropped that: a chemist gains nothing, has about 20 seconds per customer, and would be creating a record that can be used against them.

These documents are written for the coding agent that builds the prototype. Read them in order.

| # | File | What it settles |
|---|---|---|
| 0 | `00-agent-guide.md` | Hard rules, stack, build order, definition of done. Read first |
| 1 | `01-product-brief.md` | Users, the one core flow, scope in and out, acceptance criteria |
| 2 | `02-technical-design.md` | Architecture, modes, data model, API, storage, Docker |
| 3 | `03-parser-spec.md` | Rule-based reader: vocabulary, rules, flags, test fixtures |
| 4 | `04-language-templates.md` | Fixed patient sentences and closed word lists per language |
| 5 | `05-ux-spec.md` | Screens, states, on-screen text, accessibility |
| 6 | `06-test-plan.md` | Automated tests, manual checks, clean-start check |
| 7 | `07-seed-data.md` | Starter drug list and Flow dictionary export |
| 8 | `08-submission-checklist.md` | Round 2 deliverables, demo video script, deck points |

The phone app added on 12 Dec has its own design in `superpowers/specs/2026-12-12-agentic-voice-app-design.md`, its API contract in `api/openapi.yaml` and decisions D19 onward in `DECISIONS.md`.

Background and evidence (not needed to build): `../reports/BolParchi solution design.md` and `../research_notes/Prescription voice solution research/`.

## Deadline

One submission only, by **30 Nov 2026, 11:59 pm IST**. A build that does not start from `docker-compose.yml` without secret keys cannot move ahead.

## Status of these documents

They are a design, not a tested system. Items marked **VERIFY** rest on assumptions or on vendor documentation that was not read in full; check them before relying on them.
