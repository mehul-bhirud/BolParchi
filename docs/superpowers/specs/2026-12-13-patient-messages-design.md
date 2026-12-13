# Patient messages to the guardian: design

Status: approved, ready to build. Date: 13 December 2026. Branch: `patient-messages`.
Parent design: [`2026-12-12-agentic-voice-app-design.md`](2026-12-12-agentic-voice-app-design.md). Decision: D51 in [`docs/DECISIONS.md`](../../DECISIONS.md).

## 1. Intent and why

A patient can say "tell my family" and the app raises one alert kind, `patient_request`, with no detail. Its push reads "Someone you look after asked for your help." That text is wrong when the patient said they are fine, and too weak when the patient is unwell or out of medicine. The alert also waits for the sweeper, which runs every 300 seconds (`SWEEP_INTERVAL_S`), and there is no limit on repeats.

This change lets a patient send four kinds of message to the guardian by voice, each with its own text, urgency and limits. Urgent ones go out at once and loudly.

## 2. Goals, non-goals, anti-goals

Goals:

- The guardian sees what kind of message it is: doing well, medicine out, unwell, need help.
- Urgent kinds are sent immediately with high push priority.
- The patient is told truthfully what happened, including when nothing was sent.
- Works with no API keys: the rules router alone covers all four kinds.

Non-goals:

- No free text from the AI to the guardian. Every alert sentence is a fixed pattern; the patient's own words are quoted, never written by a model.
- No Apple critical alerts (they need an Apple entitlement).
- No Android notification channel.

Anti-goals (must be impossible):

- A "doing well" message that hides an urgent symptom in the same utterance.
- A cap or a repeat check that blocks an urgent alert the guardian has not yet seen.

## 3. Approaches

- A (chosen): the one `notify_guardian` tool gets a required `kind` argument, a closed list of four values.
- B (rejected): one tool per kind. It doubles the rule words and the role checks and splits one feature over four handlers.

## 4. Behaviour

1. Kinds. `doing_well` is a check-in. `medicine_out`, `unwell` and `need_help` are urgent.
2. Routing (rules router, no key needed). Urgent kinds trigger on their own words, with no "tell my family" needed: for example "mujhe chakkar aa raha hai", "I feel sick", "bukhar hai", "tabiyat kharab hai", "meri dawai khatam ho gayi", "medicine ran out", "dawai nahi mil rahi", "mujhe madad chahiye", "help me". Side-effect words (rash, itching, allergy, swelling, breathless, chest pain) are `unwell`, and stock-out words ("stock khatam", "out of stock") are `medicine_out`. `doing_well` needs a well phrase ("main theek hoon", "I am fine", "I'm doing well", "sab badhiya") together with a family or tell phrase, or the patient answers the ask-what question with "tell my family I am fine". Negations never read as well: "theek nahi" and "not well" are `unwell`. Words for Hindi (including romanised Hinglish), English, Marathi and Bengali live in `app/agent/rules_words.json`. A bare "tell my family" with no kind replies `notify.ask_what` and opens nothing; the next utterance routes normally. Urgent words are sent even when a question is open (any pending action except dictation, which stays open) and before the unconfirmed-dose question, so a symptom is never read as a yes or no. Accepted trade-off: "dard ki dawai kab leni hai" may raise an `unwell` alert. A false alarm is cheaper than a missed one.
3. LLM agent. The `notify_guardian` tool schema gains a strict, required `kind` enum, and its description says when to use each kind. If the rules find an urgent kind in a patient's transcript, that kind is sent whatever tool or kind the model chose, so urgent always beats `doing_well`. A model `doing_well` with no well phrase in the transcript is dropped to `notify.ask_what`, so the guardian is never told "doing well" on the model's guess. The model's `chat_line` is dropped for `notify_guardian` replies, because the fixed reply already says what happened and the model kept claiming content was passed on.
4. Caps. `doing_well`: at most 2 per patient per local calendar day (`patient.tz`, default Asia/Kolkata); a third is not stored and the reply is `notify.well_limit`. Urgent: no daily cap and no confirm step; the same urgent kind within 10 minutes of the last one of that kind is not stored or sent again, and the reply is `notify.already_sent`. Both checks use `created_at` of existing alerts, not time-bucket dedupe keys.
5. Payload. The stored alert kind is the kind itself. Payload holds `words` (the transcript with whitespace collapsed, control characters removed, cut to 200 characters), `urgent` (bool) and `medicine_id` (absent when none). `doing_well` stores no words. Old `patient_request` rows still render with the `need_help` text.
6. `medicine_out`. If the transcript names exactly one active medicine (reuse `rules._named_medicine`), the payload carries `medicine_id`, the push names the medicine from the stored medicine row using a fixed pattern, and that medicine's stock is set to 0 with stock event reason `patient_out`. The stock change happens only if the medicine is countable and has stock above 0.
7. Immediate send. After storing a patient message alert, the turn pushes that patient's undelivered alerts through a public sweeper helper, right after the reply on a long-running host and before it on Vercel (D53), (the current `_send_pushes` made public, same behaviour, also used by the sweep). A failed push stays undelivered so the 5 minute sweep retries it. The turn reply never fails because a push failed.
8. Push priority (checked against the Expo push docs via Context7). Message fields: `priority` is `default`, `normal` or `high`; `sound` (iOS) `default`; `interruptionLevel` (iOS) is `active`, `critical`, `passive` or `time-sensitive`. Urgent kinds send priority `high`, sound `default`, interruptionLevel `time-sensitive`. Never `critical`. Never set `channelId` (a missing channel hides the notification on Android). Other kinds keep today's fields. Android normal priority can be delayed on sleeping devices, which is why `high` matters.
9. Text. Fixed patterns in `app/patterns/agent/{en,hi,mr,bn}.json`, in the guardian's device language: `alert.doing_well` ("The person you look after says they are doing well."), `alert.unwell` ("The person you look after is feeling unwell."), `alert.medicine_out` ("The person you look after has run out of medicine."), `alert.medicine_out_named` ("... has run out of {name}."), `alert.need_help` (today's `patient_request` text). When words exist a localised "In their words" pattern appends them in quotes. Patient replies: `notify.well_sent` ("I told your family you are doing well."), `notify.urgent_sent` ("I have told your family right away."), `notify.well_limit` ("I already told your family twice today."), `notify.already_sent` ("I told your family a few minutes ago."), `notify.ask_what` ("What should I tell them? Say: I am well, I feel unwell, my medicine ran out, or I need help."). Every new key is registered in `app/agent/replies.py` with its fields, complete in all four languages.
10. Mobile guardian view. The alert kind type adds the four kinds and keeps `patient_request`. Each kind has text matching the backend wording, with the quoted words. Urgent alerts (payload `urgent`, kind in the urgent set, or `patient_request`) sort to the top and show in a red style. The polled local notification has per-kind text without medicine names, so a check-in does not read as a call for help. API types, the contract check and `docs/api/openapi.yaml` stay in step.
11. Docs. New decision D51 (13 December) covers the feature and the "urgent wins" and "false alarm is cheaper" choices. The parent design's notify and alert sections, `docs/02-technical-design.md` (alerts and sweeper delivery) and the README (test count, feature list if present) are updated in the same change.

```mermaid
flowchart TD
  U[Patient utterance] --> R{Rules find a kind?}
  R -- urgent --> K[kind = urgent kind]
  R -- well + tell family --> W[kind = doing_well]
  R -- bare tell family --> Q[reply ask_what, store nothing]
  R -- none --> L[LLM picks kind]
  L --> G{Rules saw urgent?}
  G -- yes --> K
  G -- no --> V{Model kind}
  V -- urgent --> K
  V -- doing_well with a well phrase --> W
  V -- doing_well without one --> Q
  K --> C{Same kind in last 10 min?}
  W --> D{2 already today?}
  C -- yes --> X[reply already_sent]
  D -- yes --> Y[reply well_limit]
  C -- no --> S[Store alert, stock change if medicine_out]
  D -- no --> S
  S --> P[Push now, high priority if urgent]
  P --> Z[Reply sent]
```

## 5. Build tasks

Rules for every task: consult Context7 before using a library API not already used the same way in the project, and report what was checked. Comments are one or two short lines. No em-dashes. Keep only functional tests, one per behaviour.

### Phase 1: Backend (modules: `app/agent`, `app/sweeper.py` with `app/push.py`, `app/patterns`)

Entry: branch `patient-messages` at current head. Exit: `.venv/bin/python -m pytest -q` passes.

**Task B1. Words, routing, replies.**
- Files: `app/agent/rules_words.json`, `app/agent/rules.py`, `app/agent/replies.py`, `app/patterns/agent/{en,hi,mr,bn}.json`, tests in `tests/test_rules.py` and `tests/test_replies.py`.
- Interfaces: rules gain a function `message_kind(tokens, language) -> str | None` returning one of the four kinds or None; the intent result for a notify turn carries `kind`. Reply ids `notify.well_sent`, `notify.urgent_sent`, `notify.well_limit`, `notify.already_sent`, `notify.ask_what` and alert ids `alert.*` are registered with their fields (`name` and `words` where used).
- Behaviour: rules 2 and 9 above. Urgent wins when both urgent and well words appear. Negations are checked before well words.
- Tests: "mujhe chakkar aa raha hai" -> unwell; "medicine ran out" -> medicine_out; "help me" -> need_help; "main theek hoon, family ko bata do" -> doing_well; "theek nahi hoon" -> unwell; "I am fine but I feel sick, tell my family" -> unwell; bare "tell my family" -> ask_what and no alert; then "I am fine" next turn -> doing_well; every new reply id builds in all four languages with no missing field.

**Task B2. Turn handling, caps, payload, stock.**
- Files: `app/agent/turn.py` (`_notify_guardian`), `app/store.py` only if a query helper is needed, `tests/test_turn_core.py`.
- Interfaces: `_notify_guardian(self, args, tool)` reads `args["kind"]`; helper that counts today's `doing_well` alerts in `patient.tz` and finds the last alert of a kind by `created_at`.
- Behaviour: rules 4, 5, 6. Words are cleaned and cut to 200 characters. `medicine_out` with one named countable medicine with stock above 0 sets stock to 0 with reason `patient_out`.
- Tests: third doing_well in a local day -> not stored, `notify.well_limit`; doing_well at 23:50 and 00:10 local -> both count to different days; same urgent kind twice within 10 minutes -> second not stored, `notify.already_sent`; after 11 minutes -> stored; a different urgent kind within 10 minutes -> stored; payload words collapse whitespace, strip control characters, cut at 200; doing_well stores no words; medicine_out naming one medicine -> payload `medicine_id`, stock 0, stock event `patient_out`; medicine with stock 0 or not countable -> no stock event.

**Task B3. LLM tool schema and grounding.**
- Files: `app/agent/llm_agent.py`, `tests/test_llm_agent.py`.
- Interfaces: the `notify_guardian` tool schema with strict required `kind` enum; description explaining each kind.
- Behaviour: rule 3. Chat line dropped for notify replies.
- Tests: model returns doing_well but transcript has "bukhar hai" -> stored kind unwell; model returns need_help with no urgent words -> need_help; model supplies a chat_line -> reply is the fixed pattern only.

**Task B4. Immediate send and push fields.**
- Files: `app/sweeper.py` (public `send_pushes(ctx, patient, now)`, replacing `_send_pushes`), `app/push.py`, `app/agent/turn.py`, `tests/test_sweeper.py`, `tests/test_push.py`, `tests/test_turn_core.py`.
- Interfaces: `send_pushes(ctx, patient, now) -> int` (count delivered); push messages carry `priority`, `sound`, `interruptionLevel` for urgent alerts only; text built per rule 9 in the guardian language, with the medicine name taken from the stored row. Old `patient_request` renders as `need_help`.
- Behaviour: rules 7 and 8. Push failure leaves the alert undelivered and the turn reply unchanged.
- Tests: urgent alert -> message has priority high, sound default, interruptionLevel time-sensitive, no channelId; doing_well -> none of those fields; push client raises -> turn still returns the reply and the alert is undelivered; next sweep delivers it; medicine_out_named text uses the stored medicine name; legacy `patient_request` row -> need_help text; the push body for words is quoted and localised.
- Commands: `.venv/bin/python -m pytest -q`.

### Phase 2: Mobile and contract (modules: `mobile/src`, `docs/api/openapi.yaml`)

Entry: phase 1 done. Exit: the three mobile checks pass.

**Task M1. Contract and types.**
- Files: `docs/api/openapi.yaml`, `mobile/src/api/types.ts`, `mobile/scripts/contract-check.ts`.
- Interfaces: `AlertKind` union gains `doing_well`, `medicine_out`, `unwell`, `need_help` and keeps `patient_request`; alert payload documents `words`, `urgent`, `medicine_id`.
- Tests: contract check passes against a live local backend returning one alert of each kind.

**Task M2. Guardian alert view.**
- Files: `mobile/src/notify/alerts.ts`, `mobile/src/home/view.ts`, `mobile/src/components/HomePanels.tsx`, `mobile/scripts/logic-check.ts`.
- Interfaces: an `isUrgent(alert)` helper; text builder per kind matching rule 9 with quoted words.
- Behaviour: rule 10.
- Tests: an urgent alert older than a newer doing_well sorts above it; `patient_request` counts as urgent; payload `urgent` true on an unknown kind sorts to the top; words are quoted in the text; doing_well has no quote.
- Commands, from `mobile`: `npx tsc --noEmit`; `node scripts/logic-check.ts`; start the backend with `.venv/bin/python -m uvicorn app.main:app --port 8000` from the repo root, then `API_URL=http://127.0.0.1:8000 node scripts/contract-check.ts`.

### Phase 3: Docs (same change as the code)

**Task D1.** Add D51 to `docs/DECISIONS.md`; update the notify and alert sections of the parent design, `docs/02-technical-design.md` (alerts, sweeper delivery, immediate send) and the README test count and feature list. Check: grep the docs for `patient_request` and for the old push text, and fix any statement that no longer holds.
