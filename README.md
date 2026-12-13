<div align="center">

<img src="app/static/icons/logo.svg" width="88" alt="BolParchi logo">

# BolParchi

**The prescription that speaks.**<br>
Said once by the doctor. Heard again at home, in the patient's own language.

[Watch the demo](https://youtu.be/SVXOBmFOVbw) &nbsp;·&nbsp; [Try it live](https://bolparchi.vercel.app) &nbsp;·&nbsp; [Pitch deck (PDF)](docs/BolParchi_Pitch_Deck.pdf) &nbsp;·&nbsp; [Run it locally](#run-it-in-one-command)

<sub>Built for the Scaler x Wispr hackathon "India Runs on Voice" · Theme: Healthcare access</sub>

</div>

---

<p align="center">
  <a href="https://youtu.be/SVXOBmFOVbw">
    <img src="https://img.youtube.com/vi/SVXOBmFOVbw/maxresdefault.jpg" width="720" alt="BolParchi demo video: click to watch on YouTube">
  </a>
  <br>
  <sub>Three-minute demo: a doctor dictates with Wispr Flow, checks the card, and the patient replays it in Hindi on their phone.</sub>
</p>

## The voice app (finale)

Beside the web card, BolParchi is now a phone app with one big voice button, for the days after the clinic visit.

- **The patient** presses the button and asks "which medicine now?", says "I took it", or says "I want to record a prescription". The app answers aloud. If an earlier dose was never confirmed, the app asks about it ("did you take it?") and logs the answer.
- **One screen, one phone.** The app always starts as the patient's phone. The patient screen shows alerts as an in-app banner. Family options are not offered in the app for now (D65), so a second phone cannot be paired from inside the app. Push notifications still go only to paired guardian phones.
- **The guardian** is a family member on another phone. They pair with a 6-digit code from the patient's phone (when the app offers pairing again, D65) and get an alert when doses are missed or a medicine is about to run out.
- **A prescription** is recorded by speaking it, then photographing the slip. The photo is read by OCR (software that reads text from an image) and the two are checked against each other. A value that differs is left empty and flagged, never guessed.
- **The add-medicine flow is locked until it is saved.** From the first spoken medicine to the last stock count, a question or another request gets a short "let us finish this first" line and the open step is asked again; cancel leaves the flow, and urgent words ("I feel sick") still go out to the family.
- **Stock comes next.** After a prescription is saved, the app asks how much of each medicine the patient has at home. They can say it ("Pan 30 tablets, Dolo 2 strips"), or photograph one or several packs at once (one pack per photo, expiry read back but not stored). If a strip size is on neither the pack nor in the answer, the app asks for it and never guesses. The app reads the counts back and a spoken yes saves them: right after a new prescription the count is what is at home, and when the patient asks to add stock it is added to what is already there. "Add stock" works the same way: it sets the total at home, it does not add a pack to what is there.
- **A medicine can have its own time.** By default doses follow the patient's morning, afternoon, evening and night times, and reminders say only the period. A patient or family member can give one medicine its own clock time ("Pan 40 subah 8:30 baje", or from the medicine in the app); only then does that medicine show and speak a time. The app never asks for one, and the next pending medicine is highlighted on the day strip.
- **Every change needs a spoken yes.** The app reads back what it will save and waits.

**No AI says a medicine, a dose or a time.** Medicine names, doses, times and stock counts are built by the server from fixed sentences. A model reads what the patient said and picks an action and vetted fact ids. Code checks every field against the records and speaks only stored facts and fixed sentences. A short free text from the model is spoken only beside a fact, after a filter drops digits, number words and medicine names (see [Where the AI is going next](#where-the-ai-is-going-next)). Notifications show no medicine name, except a "medicine ran out" alert, which names that one medicine.

Design: [`docs/superpowers/specs/2026-12-12-agentic-voice-app-design.md`](docs/superpowers/specs/2026-12-12-agentic-voice-app-design.md). API contract: [`docs/api/openapi.yaml`](docs/api/openapi.yaml). Decisions: [`docs/DECISIONS.md`](docs/DECISIONS.md).

### Run the backend

```
python -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

`--host 0.0.0.0` lets a phone on the same Wi-Fi reach it. Settings are in [`.env.example`](.env.example):

| Variable | What it turns on |
|---|---|
| `OPENROUTER_API_KEY` | The model agent (`AGENT_MODEL`) and photo reading (`OCR_MODEL`), both through OpenRouter |
| `SARVAM_API_KEY` | Hosted speech to text and Indian voices |
| `RUN_SWEEPER=1`, `SWEEP_SECRET` | Missed-dose and low-stock alerts. The sweeper is the job that checks doses and stock every few minutes; it runs inside the server, or you call its endpoint on a schedule |

With **no keys at all** the app still works: the phone's own speech recognition and voice, a keyword router for what the patient says, and canned photo results. For a demo with no key, set `OCR_FIXTURE_DEFAULT=1` so any photo reads as a sample prescription or pack. Leave it off otherwise, or a real photo gets a canned answer.

### Run the app on Android

The app is a development build (your own copy of the app with the Expo dev tools inside, not Expo Go). Needs Node 22.18 or newer (the mobile check scripts run `.ts` files directly; older 22.x needs `--experimental-strip-types`).

```
cd mobile
npm install
export JAVA_HOME=/opt/homebrew/opt/openjdk@17
export ANDROID_HOME=~/Library/Android/sdk
npx expo run:android
npx expo start --dev-client
```

The first command builds and installs the app on an emulator or a connected phone. The last starts the dev server the app loads from. The Android emulator reaches the backend at `http://10.0.2.2:8000` without any setting.

### Run the app on iOS

```
cd mobile
LANG=en_US.UTF-8 npx expo run:ios
npx expo start --dev-client
```

The simulator reaches the backend at `http://localhost:8000`. Push notifications on a real iPhone need a paid Apple developer account; reminders and polling for alerts work without one.

### On a real phone

1. Install the development build once (the Android or iOS command above, with the phone connected).
2. Start the dev server and scan its QR code with the phone.
3. In the app, open **Settings** and set the server address to the laptop's address on your Wi-Fi, for example `http://192.168.1.20:8000`. The phone and laptop must be on the same network.

The web card below still works as before.

---

## How the AI works today

The rule is simple: **the AI picks, the code speaks.** A model decides what the patient wants. It never says a medicine, a dose or a time. Code builds every such word from the database and fixed sentence patterns.

What happens on one press of the voice button:

1. **Hear.** The phone's recognizer, or Sarvam, turns speech into text.
2. **Pending question first.** If the app just asked something (a yes or no, a dictation, a photo), the answer goes to that question. No AI is involved.
3. **Rules first.** Urgent words ("I feel unwell", "help me") and simple requests ("which medicine now?", "how much stock is left?") are answered by rules in about 5 ms. Saying a dose was taken still goes to the AI, because a negation or a day word can flip its meaning.
4. **Otherwise one AI answer.** One call to Claude Haiku 5.5 (through OpenRouter, reasoning off, 4 second cap) returns a structured answer: an optional tool, such as "next dose" or "stock", and the ids of stored drug facts to speak. Code checks it (see below). It takes about 1.0 to 2.4 s. If the call fails or the answer is malformed, the rules answer instead.
5. **Code runs the tool.** Handlers read the records and do the work. Anything that saves still needs a spoken yes.
6. **Code speaks.** The reply is made from fixed sentence patterns in English, Hindi, Marathi and Bengali, plus stored drug facts in the patient's language. The AI's own short text is spoken only beside a fact, and code drops it if it holds a digit, a number word, a medicine name, a dose or a time word. A clinical question with no stored fact gets "please ask your doctor" and an offer to tell the family; a yes sends the guardian an alert with the patient's words.
7. **Urgent alerts.** If the patient says they are unwell, a medicine ran out, they need help or they have side effects, the guardian gets a push with the patient's own words right after the reply. Doing-well check-ins are limited to 2 a day.

Photos work the same way: Gemini 4 Hydrogen (through OpenRouter) reads the slip or pack, and the result is fused with the dictation. A value that differs is left empty and flagged.

**Memory and interrupts.** The last 6 exchanges (30 minutes) are passed to the AI, so "and the evening one?" works. A question asked while the app waits for a yes or no is answered, then the question is asked again. Requests that would save something are held with "please say yes or no".

## Measured impact

All numbers are from live runs of the built app.

| Request | Before | Now |
|---|---|---|
| Simple request ("which medicine now?") | 930 ms | 4 ms |
| Urgent request ("I feel unwell") | 1854 ms | 5 ms |
| Anything else (AI picks a tool) | 1779 ms | about 1436 ms (most turns 1.0 to 1.4 s) |

- **Why faster.** Rules answer first, and the AI call has reasoning off and a hard 4 second cap.
- **Tests.** 998 automated tests pass (`.venv/bin/python -m pytest -q`).
- **Keyed test spend.** Every live OpenRouter run so far (AI routing, photo reading of a test prescription, and the latency measurements) cost about 3.5 US cents in total. One AI-routed turn costs about $0.0003; one photo read costs under one cent.

## Where the AI is going next

**Status: approved design (13 Dec 2026). Built: the drug facts table with Hindi, Marathi and Bengali translations, signals and short memory, and the AI answer mode with its checks and the ask-the-doctor line (decision D58). Still planned: language auto-detect.** The details are in [`docs/superpowers/specs/2026-12-13-ai-assistant-design.md`](docs/superpowers/specs/2026-12-13-ai-assistant-design.md) and the build plan is [`docs/superpowers/plans/2026-12-13-ai-assistant.md`](docs/superpowers/plans/2026-12-13-ai-assistant.md).

**The goal.** Let the patient talk to BolParchi like a real assistant. Follow-ups ("and the evening one?") and questions ("what is Pan for?", "can I take it with milk?", "I missed my morning dose, what now?") should work, and the AI must never invent a medicine, a dose, a time or a medical fact. Helpful like a chatbot, safe like a pharmacist's leaflet.

**How it works (language auto-detect is the only part not built yet).**

- **Vetted drug facts.** A table (`app/data/drug_facts.json`) covers the 32 generic medicines already in `app/data/drugs.csv`, including the tricky ones (methotrexate once a week, levothyroxine on an empty stomach). Each medicine has six fields: uses, how to take, missed dose, side effects, "see a doctor now if", and what to avoid. Each fact has a **fact id** (a stable name such as `metformin.missed_dose`), one short sentence paraphrased in our own words, a source link, and a checked date.
- **Trusted sources only.** NHS Medicines A to Z (UK Open Government Licence) and DailyMed (US National Library of Medicine, public domain). Manufacturer leaflets are used only to cross-check. No text is copied.
- **Translated once, not live.** Sarvam Translate turns each fact into Hindi, Marathi and Bengali at build time. The results are stored, so demos cost nothing and the AI never translates on the fly. Spend is capped at 75 rupees of the 80 rupee credit, and the script stops at the cap. Each translation is marked "machine translated, not reviewed" until a native speaker checks it. The one-time run cost 71.62 rupees for 564 translations.
- **Strong and weak signals.** The rules layer reads the transcript for signals. A **strong signal** is a clear match, such as an exact intent phrase or an urgent word. A **weak signal** is a hint, such as a medicine name, a time word, a negation, a correction, a day shift or a question word. A strong signal with no conflicting weak signal gets a rules-only answer (about 5 ms). Everything else goes to the AI with all the signals attached.
- **Conversation memory.** The last 6 turns are kept per device and expire after 30 minutes, so follow-ups make sense.
- **Replies in the language you speak (built).** Sarvam detects the spoken language (Hindi, Marathi, Bengali or English) and the assistant answers in it; typed text is detected by its script. A stability guard stops one stray word from flipping the language: it switches only when confident (probability 0.9 or more with at least three words) or after the same language twice in a row, never on one-word answers like "OK". The phone's recognizer and voice follow the switch.
- **Structured answers, checked against the patient's records.** One AI call returns an optional action and reply parts: a short free text, fact ids and medicine references. The AI sees the transcript, memory, signals, the patient's medicines, today's schedule, stock days, and the fact ids with English text for the patient's medicines.
- **The system verifies, then speaks.** Critical fields (tool, medicine ids, slot, time, taken) are checked against the database and replaced by system values. Medicine names and doses come from the database. Facts are read from the stored translation in the patient's language. The free text may not hold digits, number words, medicine names, doses or time words. Anything that saves still needs a spoken yes.
- **Ask-the-doctor fallback.** A clinical question the table does not cover gets a fixed "please ask your doctor" line and an offer to tell the family. This replaced the old blind chat line, which is removed.

**Why it raises credibility.** Every sentence about a medicine can be traced to a named public source and a fact id, and to a record in the patient's own data. A reviewer can read the table. The AI cannot add a fact, only choose one.

**Not doing.** Open-ended AI medical knowledge (rejected: confident wrong advice) and live AI translation (rejected: cannot be checked).

**Build phases.** P1 drug facts and translation (built). P2 signals and memory (built). P3 the AI answer mode, verifier and ask-the-doctor line (built, with a live check of 19 calls). P4 review, live check on the Android emulator and iOS simulator, and doc updates.

## Pitch points

- **Today:** the prescription speaks in the patient's own language (Hindi, Marathi, Bengali, English) from one QR code, with no app, login or phone number needed for the web card.
- **Today:** the AI picks, the code speaks. No model says a medicine, dose or time, so it cannot invent one.
- **Today:** urgent and simple requests are answered in about 5 ms (down from 0.9 to 1.9 s), and the rest in about 1.0 to 1.4 s (down from 1.8 s).
- **Today:** a guardian on another phone is alerted to missed doses, low stock and urgent words, with the patient's own words attached.
- **Today:** 998 automated tests pass. Still unproven: use with real doctors and patients, and native-speaker review of the Hindi, Marathi and Bengali sentences.
- **Today:** a talking assistant that answers medicine questions only from vetted NHS and DailyMed facts, translated once with Sarvam and traceable by fact id.
- **Today:** when the table has no answer, it says "please ask your doctor" and offers to tell the family, instead of guessing.
- **Today:** answers in whichever of Hindi, Marathi, Bengali or English the patient speaks, detected automatically, with a guard so a stray English word does not flip the language.

---

## The problem

In an Indian clinic, medicine instructions are said once, in a hurry, on a slip written in English shorthand and brand names. Then they are gone.

<table>
  <tr>
    <td align="center" width="33%"><h2>1 in 4</h2>patients at a rural Puducherry health centre left <b>without knowing the correct dose</b>. Dispensing took about 20 seconds.</td>
    <td align="center" width="33%"><h2>40%</h2>of <b>literate</b> patients in a Kolkata study understood how often to take their medicine.</td>
    <td align="center" width="33%"><h2>16%</h2>of patients in a Mumbai hospital study got <b>any</b> medicine information from the doctor.</td>
  </tr>
</table>

The people hit hardest: elderly patients on many medicines, people who cannot read the slip, and migrants treated in a language they do not speak.

<sub>Sources: rural Puducherry, n = 1,200 (2024); Kolkata, n = 380 (news report of the study); KEM Hospital Mumbai, n = 145 (2019). These are exit interviews; how much patients understand at home has not been measured.</sub>

## What BolParchi does

The doctor is already explaining the medicines to the patient. BolParchi turns those same spoken words into a numbered medicine card that **speaks in the patient's language** and opens from **one QR code**. The web card needs no app to install, no login and no phone number.

| | Step | What happens |
|---|---|---|
| **1** | **Speak** | The doctor tells the patient the medicines as usual. [Wispr Flow](https://wisprflow.ai) types the same words into BolParchi, in Hinglish, Hindi or English. |
| **2** | **Check** | A card appears. Brand names are matched to generic names. Anything missing is marked, never guessed. The doctor sees every line the patient will hear, with English beside it, and confirms. |
| **3** | **Hand over** | The phone speaks the card aloud. A QR code or 6-digit code gives the patient the same card to replay at home and share with family. |

### One sentence in, one card out

> **The doctor says:** *"Pan 40 ek goli subah khali pet 10 din."*
>
> **The patient hears, in Hindi:** दवा नंबर दो: Pan 40। एक गोली, सुबह। खाली पेट। 10 दिन तक।
>
> **The patient sees:** a numbered card with a sun-to-moon day strip, the food rule and the number of days, readable without reading.

## See it

<table>
  <tr>
    <td align="center" width="33%"><img src="docs/screenshots/01-start-mobile.png" width="240" alt="Start screen: choose doctor or family member"><br><sub><b>Start.</b> A doctor or a family member can make a card.</sub></td>
    <td align="center" width="33%"><img src="docs/screenshots/02-doctor-review-mobile.png" width="240" alt="Review screen with medicines read from the dictation"><br><sub><b>Check.</b> What was understood, with generic names.</sub></td>
    <td align="center" width="33%"><img src="docs/screenshots/03-doctor-missing-days-mobile.png" width="240" alt="A medicine with its duration marked as not said"><br><sub><b>Nothing guessed.</b> A missing duration is marked until the doctor fills it in.</sub></td>
  </tr>
  <tr>
    <td align="center"><img src="docs/screenshots/06-doctor-handoff-qr-mobile.png" width="240" alt="Card ready screen with QR code and 6-digit code"><br><sub><b>Hand over.</b> Play it in the clinic, then QR, code, WhatsApp or print.</sub></td>
    <td align="center"><img src="docs/screenshots/07-patient-card-mobile.png" width="240" alt="Patient page in Bengali with day strip"><br><sub><b>Patient page.</b> Play all or one medicine; day strip; self-check. (Bengali shown.)</sub></td>
    <td align="center"><img src="docs/screenshots/09-print-slip.png" width="240" alt="Black-and-white printed picture slip"><br><sub><b>Print slip.</b> For a patient with no smartphone.</sub></td>
  </tr>
</table>

<p align="center">
  <img src="docs/screenshots/05-doctor-bengali-check-desktop.png" width="820" alt="Desktop review screen with Bengali lines and English beside each one">
  <br>
  <sub>The doctor can check a language they do not read: every line the patient will hear is shown with its English meaning.</sub>
</p>

## Who it is for

<table>
  <tr>
    <td align="center" width="33%"><h2>43%</h2>of treated illnesses in India are handled by <b>private doctors and clinics</b>. Our first speakers.</td>
    <td align="center" width="33%"><h2>15 crore</h2>people in India are <b>over 60</b>, many on several medicines a day. Our first listeners.</td>
    <td align="center" width="33%"><h2>12 lakh</h2>registered <b>migrant workers</b> in Tamil Nadu alone, often treated in a language they don't speak.</td>
  </tr>
</table>

- **Speakers:** private GPs and small clinics first, where a consultation runs 6 to 13 minutes. Then family caregivers with a smartphone. Later, staff at charitable and migrant clinics.
- **Listeners:** elderly patients on several medicines, patients who cannot read the slip, and migrants.
- **Not targeted first:** government outpatient departments, where a doctor has about two minutes per patient.

<sub>Sources: National Sample Survey 75th round, 2017–18 (private doctors and clinics about 43%, private hospitals a further 23%); India Ageing Report 2023, UNFPA and IIPS (149 million aged 60+ in 2022); Tamil Nadu labour registry figures as reported, Nov 2025. No source gives a count of private clinic doctors or of patients who misunderstand instructions, so neither is claimed here.</sub>

## Why voice, and why the doctor

**Speaking costs the doctor nothing extra. Listening is the one channel every patient has.**

- **We started with the chemist, then dropped it.** Chemists are not paid to counsel, have about 20 seconds per customer, and would be creating a record that could be used against them.
- **So the doctor speaks.** The doctor is already explaining the medicines; the same words now write the card. The added work is checking it, about 15 to 20 seconds per patient (estimated, not yet measured with a practising doctor).
- **And family can too.** A son or daughter repeats the medicines back to the doctor or chemist and makes the same card. The card always says where it came from: confirmed by the doctor or chemist, or written from memory.

## Safety by design

BolParchi relays what the doctor said. It never adds, guesses or advises.

| | |
|---|---|
| **A person confirms** | Nothing reaches the patient until the speaker confirms. The server rechecks every card and rejects one with unresolved gaps. |
| **Fixed sentences** | Every medicine line a patient hears comes from fixed sentence patterns per language (`app/patterns/`). No AI model writes or translates a medicine, a dose or a time. |
| **Nothing guessed** | A missing dose, time or duration is marked, never filled in. Words that did not go into any medicine are shown to the speaker. |
| **No personal data** | No name, phone number, age or diagnosis is collected. A private card drops medicine names entirely. |
| **Clear source** | Each card says who made it: the clinic, family with the doctor's yes, or family from memory. |
| **No diagnosis** | No advice, no dose checking. Answers to patients come only from fixed patterns; the phone app may add one chat line that code filters and that never states a medicine, dose or time. |

## Reaching every patient

Over half of Indians aged 60 and above use basic phones, so clinic playback and the printed slip are the baseline, not an extra.

- **Played in the clinic.** The doctor's phone speaks the card before the patient leaves.
- **Printed picture slip.** Big numbers, a sun-to-moon day strip, words in the patient's language.
- **Family on WhatsApp.** One link a son or daughter in another city can replay. The message carries no medicine names.
- **Private card.** Names left out for sensitive medicines on a shared phone.
- **Play here only.** No link and no QR code; play and print on this device.
- **Four languages.** Hindi, Marathi, Bengali and English, chosen per patient.

## Features

**For the doctor**
- Dictate with Wispr Flow, type, or use the browser microphone.
- Reads name, strength, dose, timing, food rule and days; matches brands to generic names.
- Every patient line previewed with English beside it before confirming.
- **Same medicines as last time:** load an earlier card by its code, change only what differs.
- Clinic name shown on its cards, print slip and doctor view (never spoken, never on family cards).

**For the patient**
- Play all medicines, or one at a time.
- Day strip: morning, afternoon, evening and night, with the dose in each.
- **Check yourself:** "When do you take medicine number one?" A wrong answer replays that medicine.
- **For the doctor:** brand, generic name, dose, timing and the original dictation, for the next doctor they see.

## How it works

```
Doctor speaks ──► Wispr Flow types ──► Rule-based reader ──► Review card ──► Doctor confirms
                                        (no model, no key)    gaps marked         │
                                                                                  ▼
             Patient replays at home ◄── QR / 6-digit code ◄── Fixed sentences ──► Speech
                                                               per language       (Sarvam voices,
                                                                                   or phone voices)
```

- **Backend:** Python, FastAPI. Cards are stored in Postgres when `DATABASE_URL` is set, otherwise in a local SQLite file.
- **Frontend:** plain HTML, CSS and JavaScript. No build step, no CDN, strict Content Security Policy.
- **Reader:** rule-based (`app/reader.py`, `app/vocab.py`), with a 37-brand drug list (`app/data/drugs.csv`).
- **Speech:** natural Indian voices from Sarvam (Bulbul v3) when a key is set. Each line is made once and cached, so a repeated sentence costs nothing. Without a key, the phone's own voices speak.
- **Tests:** 998 automated tests (`pytest`).

## What it depends on

Every outside service has a fallback, so the core flow never stops.

| Dependency | Used for | If it gets costly or stops |
|---|---|---|
| Wispr Flow | The doctor's dictation | Typing and the browser microphone still work |
| Rule-based reader | Words into rows | Built in; no key or network needed |
| Sarvam Indian voices | Natural speech in every language | Phone voices take over line by line; lines already made stay cached |
| Phone voices | Fallback speech | The printed slip; text and day strip stay readable |
| Free hosting and Postgres | Keeping cards for the QR link | One container; runs on any host, or on a local SQLite file |

Voice cost is about ₹3 per 1,000 characters. Each line is made once, then reused for every card that says it.

## Launch plan

1. **First users.** Three to five private clinic doctors near us, reached in person, plus our own families using family mode.
2. **What we measure.** Seconds per card; self-check answers on dose, timing, duration and food; replays and family shares per card.
3. **Then grow.** Charitable and migrant clinics, then partnership with the clinic software doctors already use. Patients never pay.

Paid for by a small clinic subscription, health missions, CSR funds and NGOs. A new language is added only after a native speaker reviews its sentences.

## What is not proven yet

- **Will doctors use it?** It adds about 15 to 20 seconds per patient. It has not been tested with a practising doctor.
- **Do patients understand more?** The self-check records this, but no patient has used the card yet.
- **Are the sentences right?** Hindi, Marathi and Bengali lines await native-speaker review. Bengali is marked "not yet reviewed" in the app.

## Run it in one command

```
docker compose up --build
```

Open http://localhost:8000. No keys and no `.env` file are needed; the whole flow works without them.

### Try it

1. Choose **Doctor or clinic**.
2. Dictate with Wispr Flow, or type:
   ```
   Dolo 650 ek goli subah aur raat khane ke baad 5 din. Pan 40 ek goli subah khali pet 10 din. Azithromycin 500 ek goli raat ko. Aur paani zyada peena.
   ```
3. Press **Make card**. Azithromycin is marked "days not said": set the days with **+**. "Aur paani zyada peena" is shown as not used.
4. Choose a language and press **Confirm and speak**.
5. Open the patient page from the QR code, the 6-digit code, or **Open patient page**. Try **Check yourself** and **For the doctor**.

Say each medicine in this order: name and strength, how much, when, food, days.

### Using Wispr Flow

- In Flow, pick Hinglish, Hindi or English, click into the big text box, and dictate. The box is a plain text field, so Flow types straight into it.
- For better recognition of brand names, import `app/data/flow-dictionary.csv` into Flow's dictionary in the desktop app. Its effect on Indian brand names has not been measured.

### With and without keys

| Feature | Without keys (default) | With keys |
|---|---|---|
| Reading the dictated text | Built-in rule-based reader | Same. A language-model reader is not built in this prototype |
| Speech output | The device's own voices | Natural Indian voices from Sarvam (Bulbul v3), cached per line; the device voice is still the fallback |
| Speech input | Wispr Flow, typing, or the browser microphone | Same |

Optional settings are listed in [`.env.example`](.env.example). Set `PUBLIC_BASE_URL` (and `TRUSTED_PROXY=1`) when hosting, so QR codes point to the public address.

<details>
<summary><b>Deploy on Vercel + Neon (free, no sleep)</b></summary>

1. On vercel.com, sign in with GitHub, choose **Add New → Project**, and import this repository. Vercel detects the FastAPI app in `app/main.py`; no settings are needed.
2. In the project, choose **Storage → Create Database → Neon** (free plan). It adds `DATABASE_URL` / `POSTGRES_URL` to the project.
3. Optional: **Settings → Environment Variables → `SARVAM_API_KEY`** for natural Indian voices. Redeploy.
4. Recommended for the phone app: set `SWEEP_SECRET` and call `POST /api/v2/internal/sweep` (header `X-Sweep-Secret`) on a schedule, so missed-dose alerts are raised and a lost push is retried. Vercel sends the urgent push before the reply, since nothing may run after it there.

QR codes use the project's production address automatically.
</details>

<details>
<summary><b>Deploy on Render (free)</b></summary>

`render.yaml` is a Render Blueprint: a free Docker web service plus a free Postgres database.

1. On render.com, choose **New → Blueprint**, connect GitHub, pick this repository, and apply.
2. Render builds the Docker image, creates the database and sets `DATABASE_URL`. QR codes use `RENDER_EXTERNAL_URL` unless `PUBLIC_BASE_URL` is set.

Recommended: set `RUN_SWEEPER=1` so an urgent alert whose push was lost is retried (the push runs after the reply on this host).

Free limits: the service sleeps after 15 minutes idle and takes about a minute to wake; the free database expires 30 days after creation.
</details>

## Known limits

- The medicine name must come first in each sentence. Only the word lists in `app/vocab.py` are understood. Input is Hindi, Hinglish or English.
- Device voices vary. Many desktop browsers have no Marathi or Bengali voice; the card then stays readable and printable.
- The bundled drug list (37 brands) was written for the prototype and must be checked against product labels before real use.
- Not tested with real doctors or patients yet.

## Development

Commands use `.venv/bin/python` (macOS and Linux; on Windows use `.venv\Scripts\python`).

```
python -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m pytest
.venv/bin/python -m uvicorn app.main:app --reload
```

| Path | Contents |
|---|---|
| `app/main.py` | FastAPI app and API routes |
| `app/reader.py`, `app/vocab.py`, `app/matching.py` | Rule-based reader and brand matching |
| `app/sentences.py`, `app/patterns/` | Fixed patient sentences per language |
| `app/tts.py` | Sarvam speech with per-line cache |
| `app/store.py` | Card and voice app storage (Postgres or SQLite) |
| `app/api_v2.py`, `app/agent/` | Voice app API, turn pipeline and agent |
| `mobile/` | Expo phone app |
| `app/static/` | Doctor app, patient page, icons |
| `tests/` | Automated tests |
| `docs/` | Design documents; start with [`docs/README.md`](docs/README.md). Decisions: [`docs/DECISIONS.md`](docs/DECISIONS.md) |

<div align="center">
<br>
<b>BolParchi</b> · spoken once, understood at home.
</div>
