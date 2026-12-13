<div align="center">

<img src="app/static/icons/logo.svg" width="88" alt="BolParchi logo">

# BolParchi

**The prescription that speaks.**<br>
Said once by the doctor. Heard again at home, in the patient's own language, with the family in the loop.

[Watch the demo](https://youtu.be/SVXOBmFOVbw) &nbsp;·&nbsp; [Try the web card](https://bolparchi.vercel.app) &nbsp;·&nbsp; [Finale pitch deck](docs/pitch/BolParchi%20Round%201%20Finale%20Pitch%20Deck.pptx) &nbsp;·&nbsp; [First pitch deck (PDF)](docs/pitch/BolParchi_Pitch_Deck.pdf) &nbsp;·&nbsp; [Run it locally](#run-it-in-one-command)

[Docs index](docs/README.md) &nbsp;·&nbsp; [Product brief](docs/product/product-brief.md) &nbsp;·&nbsp; [Technical design](docs/architecture/technical-design.md) &nbsp;·&nbsp; [Voice app](docs/architecture/voice-app.md) &nbsp;·&nbsp; [AI assistant](docs/architecture/ai-assistant.md) &nbsp;·&nbsp; [Decisions](docs/architecture/decisions.md) &nbsp;·&nbsp; [API](docs/api/openapi.yaml) &nbsp;·&nbsp; [Test plan](docs/testing/test-plan.md)

<sub>Built for the Scaler x Wispr Flow hackathon "India Runs on Voice", theme Healthcare access</sub>

</div>

---

<p align="center">
  <a href="https://youtu.be/SVXOBmFOVbw">
    <img src="https://img.youtube.com/vi/SVXOBmFOVbw/maxresdefault.jpg" width="720" alt="BolParchi demo video: click to watch on YouTube">
  </a>
  <br>
  <sub>Three-minute demo: a doctor dictates with Wispr Flow, checks the card, and the patient replays it in Hindi on their phone.</sub>
</p>

> **About the video.** It shows the basic working of BolParchi: the spoken prescription card, from dictation to replay at home. Much more was built after it was recorded: the phone voice app, the medicine assistant, family alerts, stock tracking, photo reading and the rest of the features below.

## BolParchi in one minute

**The problem.** In an Indian clinic, medicine instructions are said once, in a hurry, on a slip written in English shorthand and brand names. A Kolkata hospital study found 96% of prescriptions legible, yet only 40% of patients understood how often to take them. The people hit hardest are over 60, take several medicines a day, often cannot read the slip, and have children living elsewhere.

**What we built.**

- **A spoken prescription card.** The doctor says the medicines as usual. [Wispr Flow](https://wisprflow.ai) types the words, BolParchi reads them into a numbered card, the doctor checks it, and the card speaks in Hindi, Marathi, Bengali or English. One QR code opens it on the patient's phone. No app, login or phone number is needed for the web card.
- **A phone voice app for the days after.** One big voice button. The patient asks "which medicine now?", says "I took it", asks what a medicine is for, or reports a problem. A family member (the **guardian**, our word for the relative who looks after the patient) is alerted to missed doses, low stock and urgent words.

**Why it is different.**

- It starts from the **doctor's own spoken words**, not from a photo or a typed list.
- The **family is in every loop**: missed-dose, low-stock and urgent alerts, with the patient's own words.
- It tracks **stock at home**, so alerts use real counts.
- It **never guesses**. No AI says a medicine, a dose, a time or a medical fact. A person confirms every change with a spoken yes.

## The problem

In the clinic the instruction is said once. At home it is gone. The numbers behind that, all from published studies (sources and caveats below the grid):

<table>
  <tr>
    <td align="center" width="25%"><h2>15 crore</h2>Indians were <b>60 or older</b> in 2022. About 35 crore by 2050.</td>
    <td align="center" width="25%"><h2>1 in 2</h2>older patients in hospital studies take <b>5 to 9 medicines</b> at once.</td>
    <td align="center" width="25%"><h2>64%</h2>of 310 patients aged 60+ at one North India hospital said they <b>forget doses</b>.</td>
    <td align="center" width="25%"><h2>56.5%</h2>of Indians aged 60+ <b>never went to school</b>.</td>
  </tr>
  <tr>
    <td align="center"><h2>96% vs 40%</h2>of prescriptions were legible, yet only 40% of patients understood how often to take them (one Kolkata hospital).</td>
    <td align="center"><h2>1 in 4</h2>patients at a rural Puducherry health centre left <b>without knowing the correct dose</b>. Dispensing took about 20 seconds.</td>
    <td align="center"><h2>16%</h2>of patients in a Mumbai hospital study got <b>any</b> medicine information from the doctor.</td>
    <td align="center"><h2>1 in 3</h2>older Indians have <b>no child living at home</b> (31.7%).</td>
  </tr>
</table>

In their own words, from published studies and news (not our interviews): a 75-year-old patient on oral medicines in Tamil Nadu said "None of my family members live with me now" (Cureus, 2024). A neurologist at Apollo Hospital, Hyderabad said patients who do not understand their prescriptions may skip doses (The South First, 2025).

<sub>Sources: UNFPA India Ageing Report 2023 (population, 2022); Frontiers in Pharmacology 2021 meta-analysis of 21 studies (5 to 9 medicines; mostly hospital studies); North India geriatric hospital study, PMC6967230, 2019 (64%, one hospital, a "sometimes forget" question, not national); LASI Wave 1, IIPS, fieldwork 2017 to 18 (schooling, living arrangements); Indian Journal of Pharmacology 2025, Kolkata public hospital (96% and 40%, patients of all ages and their caregivers, not only older patients); rural Puducherry health centre, n = 1,200 (published 2024); KEM Hospital Mumbai, n = 145 (2019); the two quotes are from Cureus 2024 and The South First 2025. These are mostly single-hospital exit interviews. How much patients understand at home days later has not been measured.</sub>

## Who it is for

**The person.** Someone over 60 on several daily medicines, who speaks Hindi, Marathi or Bengali, reads little or no English, and has a son or daughter who worries from another phone. About 1 in 10 Indians speaks any English (Census 2011), and 140 million Indians already use voice commands online, 55% of them rural (IAMAI-Kantar 2024; all ages, mostly search and maps). Speaking and listening need no reading.

**The market.** Our own arithmetic on public data, not a published market size:

| Step | Estimate | Built from |
|---|---|---|
| Indians aged 60+ on long-term medicines | **5 to 11 crore** | 14.9 crore aged 60+ (2022) times 35% (diagnosed cardiovascular disease) to 75% (a MoHFW press figure) |
| In our four languages, seeing private doctors | **1.1 to 2.5 crore** | The step above times 58.5% (four-language share), 59.2% (sought outpatient care in the past year) and 63.3% (went private) |

The doctor is the door: 63% of older Indians used a private clinic or hospital for their last outpatient visit (LASI Wave 1, 2017 to 18). Government outpatient departments, where a doctor has about two minutes per patient, are not the first target.

- **Speakers:** private GPs and small clinics first, where a consultation runs longer than in government outpatient departments (about 8 minutes in one Tamil Nadu private-clinic study). Then family caregivers with a smartphone. Later, charitable and migrant clinics.
- **Listeners:** elderly patients on several medicines, patients who cannot read the slip, and migrants treated in a language they do not speak (for example 12 lakh registered migrant workers in Tamil Nadu alone, Tamil Nadu labour registry figures as reported, Nov 2025).
- **Guardians:** the family member on another phone.

## What BolParchi does

The doctor is already explaining the medicines. BolParchi turns those same words into a numbered card that **speaks in the patient's language** and opens from **one QR code**. Then the phone voice app and the guardian's phone take over for the days after the visit.

```mermaid
flowchart LR
    A["Doctor speaks<br>(Wispr Flow types)"] --> B["Reader builds<br>a review card"]
    B --> C{"Doctor checks<br>and confirms"}
    C --> D["Spoken card<br>QR or 6-digit code"]
    D --> E["Patient phone app<br>one voice button"]
    E --> F["Reminders, dose log,<br>medicine questions"]
    F --> G["Guardian on<br>another phone"]
    E --> H["Stock at home<br>by voice or pack photo"]
    H --> G
    G -. "missed dose, low stock,<br>urgent words" .-> E

    classDef doctor fill:#dbeafe,stroke:#1d4ed8,stroke-width:2px,color:#0f172a
    classDef check fill:#fef3c7,stroke:#b45309,stroke-width:2px,color:#0f172a
    classDef patient fill:#dcfce7,stroke:#15803d,stroke-width:2px,color:#0f172a
    classDef family fill:#fce7f3,stroke:#be185d,stroke-width:2px,color:#0f172a
    class A,B doctor
    class C check
    class D,E,F,H patient
    class G family
```

| | Step | What happens |
|---|---|---|
| **1** | **Speak** | The doctor tells the patient the medicines as usual. Wispr Flow types the same words into BolParchi, in Hinglish, Hindi or English. |
| **2** | **Check** | A card appears. Brand names are matched to generic names. Anything missing is marked, never guessed. The doctor sees every line the patient will hear, with English beside it, and confirms. |
| **3** | **Hand over** | The phone speaks the card aloud. A QR code or 6-digit code gives the patient the same card to replay at home and share with family. |
| **4** | **Live with it** | In the phone app the patient asks what is due, logs doses, asks about a medicine, and stock is tracked so nothing runs out unnoticed. The guardian hears about trouble early. |

### One sentence in, one card out

> **The doctor says:** *"Pan 40 ek goli subah khali pet 10 din."*
>
> **The patient hears, in Hindi:** दवा नंबर दो: Pan 40। एक गोली, सुबह। खाली पेट। 10 दिन तक।
>
> **The patient sees:** a numbered card with a sun-to-moon day strip, the food rule and the number of days, readable without reading.

## See it

<table>
  <tr>
    <td align="center" width="33%"><img src="docs/screenshots/web/01-start-mobile.png" width="240" alt="Start screen: choose doctor or family member"><br><sub><b>Start.</b> A doctor or a family member can make a card.</sub></td>
    <td align="center" width="33%"><img src="docs/screenshots/web/02-doctor-review-mobile.png" width="240" alt="Review screen with medicines read from the dictation"><br><sub><b>Check.</b> What was understood, with generic names.</sub></td>
    <td align="center" width="33%"><img src="docs/screenshots/web/03-doctor-missing-days-mobile.png" width="240" alt="A medicine with its duration marked as not said"><br><sub><b>Nothing guessed.</b> A missing duration is marked until the doctor fills it in.</sub></td>
  </tr>
  <tr>
    <td align="center"><img src="docs/screenshots/web/06-doctor-handoff-qr-mobile.png" width="240" alt="Card ready screen with QR code and 6-digit code"><br><sub><b>Hand over.</b> Play it in the clinic, then QR, code, WhatsApp or print.</sub></td>
    <td align="center"><img src="docs/screenshots/web/07-patient-card-mobile.png" width="240" alt="Patient page in Bengali with day strip"><br><sub><b>Patient page.</b> Play all or one medicine; day strip; self-check. (Bengali shown.)</sub></td>
    <td align="center"><img src="docs/screenshots/web/09-print-slip.png" width="240" alt="Black-and-white printed picture slip"><br><sub><b>Print slip.</b> For a patient with no smartphone.</sub></td>
  </tr>
</table>

<p align="center">
  <img src="docs/screenshots/web/05-doctor-bengali-check-desktop.png" width="820" alt="Desktop review screen with Bengali lines and English beside each one">
  <br>
  <sub>The doctor can check a language they do not read: every line the patient will hear is shown with its English meaning.</sub>
</p>

<p align="center">
  <img src="docs/screenshots/web/04-doctor-review-desktop.png" width="820" alt="Desktop doctor review screen with the medicine card">
  <br>
  <sub>The doctor's review screen on a desktop.</sub>
</p>

## The voice app

Beside the web card, BolParchi is a phone app with one big voice button, for the days after the clinic visit. The app always starts as the patient's phone. Everything is spoken as well as shown, in large text.

**For the patient**

- Press the button and ask "which medicine now?", say "I took it", or ask for the next-dose schedule. If an earlier dose was never confirmed, the app asks "did you take it?" and logs the answer.
- Ask about a medicine ("what is Pan for?", "I missed my morning dose, what now?"). Answers come only from vetted drug facts (see [How the AI works](#how-the-ai-works)).
- Replies come in the language the patient speaks (Hindi, Marathi, Bengali or English).
- Compact medicine cards with a big next-dose card on top, a medicines pop-up, and chat history.
- The mic sends when the patient pauses. A tap while the app is speaking stops it and listens, and the app does not hear its own voice.
- "Twice a day" is read as morning and night, then confirmed.
- By default doses follow the patient's morning, afternoon, evening and night times, and reminders say only the period. A patient or family member can give one medicine its own clock time ("Pan 40 subah 8:30 baje"); only then does that medicine show and speak a time, in 12 hour form. The app never asks for one.
- The day has four fixed periods. A spoken or tapped time that falls outside the period it is for is refused with a clear reply, never saved as a guess.
- A tapped reminder says what to take. The next-dose card greys a dose whose time has passed, and answers also name the dose after the next one.
- Every change needs a spoken yes: the app reads back what it will save and waits.

**For the family (the guardian)**

- The patient's phone shows each new alert as a banner, and the **Medicines** pop-up lists the family alerts, so on one phone the family sees every alert the guardian would get.
- A guardian on a second phone pairs with a 6-digit code made on the patient's phone and gets push notifications. Pairing and push are built in the server and were checked on a real phone; the current app build does not offer the pairing screen, to keep the home screen simple.
- The guardian is alerted when doses are missed or a medicine is about to run out.
- The patient can message the family by voice, in four kinds: **doing well** (a check-in, at most 2 a day), **medicine ran out**, **feeling unwell** and **need help**. Urgent words ("I feel sick", "help me") are sent at once with high push priority, with the patient's own words attached, even in the middle of another question. When a clinical question has no vetted answer, the app says "please ask your doctor" and offers to tell the family.
- Alerts show no medicine name, except a "medicine ran out" alert, which names that one medicine (and the patient's own words, if they said one).

**Prescriptions and stock**

- A prescription is recorded by speaking it (Hinglish is fine), then photographing the slip with the camera or by upload. The spoken text is read by the agent model; the photo is read by OCR (software that reads text from an image). The two are checked against each other. A value that differs is left empty and flagged, never guessed.
- Spoken corrections work at the read-back: "it's Pan 40, 5 days". For missing details the app asks guided questions. The strength is part of every medicine name.
- The add-medicine flow is **locked until it is saved**. A question or another request gets a short "let us finish this first" line and the open step is asked again. Cancel leaves the flow, and urgent words still go out to the family.
- **Stock comes next.** The patient says it ("Pan 30 tablets, Dolo 2 strips") or photographs one or several packs at once (one pack per photo, read in parallel, expiry read back but not stored). If a strip size is on neither the pack nor in the answer, the app asks and never guesses. A spoken yes saves the counts. Right after a new prescription the count is what is at home; when the patient asks to add stock ("Pan 40 ka stock daalna hai"), the app asks how many are being added, reads back "Pan 40: add 15" and adds them to what is there. If only some stock was given, the app follows up for the rest.

## How the AI works

The rule: **the AI picks, the code speaks.** A model decides what the patient wants. It never says a medicine, a dose, a time or a medical fact. Code builds every such word from the database, fixed sentence patterns and vetted facts.

What happens on one press of the voice button:

1. **Hear.** The phone's recognizer, or Sarvam, turns speech into text. Sarvam also detects the language.
2. **Pending question first.** If the app just asked something (a yes or no, a dictation, a photo), the answer goes to that question. No AI is involved.
3. **Rules first.** Urgent words and simple requests ("which medicine now?", "how much stock is left?") are answered by rules in milliseconds, with no AI call. Saying a dose was taken still goes to the AI, because a negation or a day word can flip its meaning.
4. **Otherwise one AI answer.** One call to Claude Haiku 5.5 (through OpenRouter, reasoning off, 4 second network timeout) returns a structured answer: an optional action, such as "next dose" or "stock", and the ids of stored drug facts to speak. Most turns take 1.0 to 1.4 s, the slowest about 2.4 s. If the call fails or the answer is malformed, the rules answer instead.
5. **Code checks.** Every medicine, slot, time and fact id is checked against the patient's records and replaced by system values.
6. **Code speaks.** The reply is built from fixed sentence patterns in four languages plus stored facts in the patient's language. The model's own short text is spoken only beside a fact, and code drops it if it holds a digit, a number word, a medicine name, a dose or a time word. Anything that saves still needs a spoken yes.
7. **Urgent alerts.** If the patient says they are unwell, a medicine ran out, they need help or they have side effects, the guardian gets a push with the patient's own words right after the reply.

**Vetted drug facts.** A table (`app/data/drug_facts.json`) covers 32 generic medicines, including the tricky ones (methotrexate once a week, levothyroxine on an empty stomach). Each medicine has six fields: uses, how to take, missed dose, side effects, "see a doctor now if", and what to avoid. Each fact has a **fact id** (a stable name such as `metformin.missed_dose`), one short sentence paraphrased in our own words, a source link and a checked date. Sources are NHS Medicines A to Z (UK Open Government Licence) and DailyMed (US National Library of Medicine, public domain); manufacturer leaflets only cross-check. Sarvam Translate turned each fact into Hindi, Marathi and Bengali once, at build time (561 translations, 71.62 rupees), so the AI never translates live. Each translation is marked "machine translated, not reviewed" until a native speaker checks it.

**Ask the doctor.** A clinical question the table does not cover gets a fixed "please ask your doctor" line and an offer to tell the family. The AI can choose a fact, never add one.

**Language.** Sarvam detects the spoken language, and typed text is detected by its script. A stability guard stops one stray word from flipping the language: it switches only when confident (probability 0.9 or more with at least three words) or after the same language twice in a row, never on one-word answers like "OK".

**Memory.** The last 6 turns are kept per device and expire after 30 minutes, so "and the evening one?" works. A question asked while the app waits for a yes or no is answered, then the pending question is asked again.

**Strong and weak signals.** The rules layer reads the transcript for signals. A **strong signal** is a clear match, such as an exact intent phrase or an urgent word. A **weak signal** is a hint, such as a medicine name, a time word, a negation, a correction or a question word. A strong signal with no conflicting weak signal gets a rules-only answer. Everything else goes to the AI with the signals attached.

Details: [`docs/architecture/voice-app.md`](docs/architecture/voice-app.md), [`docs/architecture/ai-assistant.md`](docs/architecture/ai-assistant.md) and [`docs/architecture/patient-messages.md`](docs/architecture/patient-messages.md).

## Why it is different

| | No reading needed | Speaks their language | Alerts family | Uses the doctor's own words |
|---|---|---|---|---|
| Family calls, phone alarms | Yes | Yes | If someone calls | No |
| Medisafe, MyTherapy (5M+ installs each) | No | MyTherapy: Hindi text only. Medisafe: no Indian language | Medisafe: yes, the friend installs the app and enters a code | No |
| Tata 1mg, Eka Care (10M+ installs each) | No | No (text reminders) | No | No (text reminders the patient sets up; photo upload) |
| Alexa, Gemini | Yes | Hindi and more | No family alert in India | No link to the prescription |
| Emoha (from ₹1,999 a month) | Yes | Yes | Yes | No |
| GoDavaii, KnowUrMedicine | Yes | Yes | No | From a pack or a photo |
| **BolParchi** | **Yes** | **Hindi, Marathi, Bengali, English** | **Yes** | **Yes** |

<sub>Store listings and company sites read in Dec 2026. Medisafe costs ₹299 to 499 a month in India after the trial. Census 2011 and IAMAI-Kantar 2024 for the voice figures above.</sub>

Other voice and medicine apps exist, and we do not claim nobody speaks medicine information. The claim is the **combination**, which we did not find in one product:

- The **doctor's own spoken instructions** become the card, so the patient hears the plan their own doctor gave.
- The **family loop**: missed-dose, low-stock and urgent alerts with the patient's own words.
- **Stock at home**, so alerts use real counts.
- **No-guess safety**: fixed sentences, vetted facts, a spoken yes before anything saves.

**Honest moat.** It is not the technology: a large app such as Tata 1mg could add Hindi voice quickly, and doctor-voice capture already exists in clinic software. Our moat is distribution through doctors (the way in for older patients), the family in every loop, and an assistant that never guesses.

## Safety by design

BolParchi relays what the doctor said. It never adds, guesses or advises.

| | |
|---|---|
| **A person confirms** | Nothing reaches the patient until the speaker confirms. The server rechecks every card and rejects one with unresolved gaps. In the app, every save needs a spoken yes. |
| **Fixed sentences** | Every medicine line a patient hears comes from fixed sentence patterns per language (`app/patterns/`). No AI model writes or translates a medicine, a dose or a time. |
| **Vetted facts only** | Medicine questions are answered only from the vetted facts table. No fact means "please ask your doctor". |
| **Nothing guessed** | A missing dose, time or duration is marked, never filled in. Words that did not go into any medicine are shown to the speaker. A photo that disagrees with the dictation is flagged, not merged. |
| **No personal data** | No name, phone number, age, login or diagnosis is collected. A private card drops medicine names entirely. A second phone pairs only by a code shown on the patient's phone. |
| **Clear source** | Each card says who made it: the clinic, family with the doctor's yes, or family from memory. |
| **No diagnosis** | No advice, no dose checking. The model's one short line is filtered and never states a medicine, dose or time. |

## Reaching every patient

More than half of Indians aged 60 and above rely fully or partly on basic or feature phones (CMS-T 2025), so clinic playback and the printed slip are the baseline, not an extra. For a patient with no smartphone there is also the guardian's phone.

- **Played in the clinic.** The doctor's phone speaks the card before the patient leaves.
- **Printed picture slip.** Big numbers, a sun-to-moon day strip, words in the patient's language.
- **Family on WhatsApp.** One link a son or daughter in another city can replay. The message carries no medicine names.
- **Private card.** Names left out for sensitive medicines on a shared phone.
- **Play here only.** No link and no QR code; play and print on this device.
- **Four languages.** Hindi, Marathi, Bengali and English, chosen per patient.

## Measured results

All numbers are from live runs of the built app, December 2026.

| Request | Before rules-first | Now |
|---|---|---|
| Simple request ("which medicine now?") | 930 ms | 4 ms |
| Urgent request ("I feel unwell") | 1854 ms | 5 ms |
| Anything else (AI picks an action) | 1779 ms | about 1436 ms (most turns 1.0 to 1.4 s) |

- **Why faster.** Rules answer first, and the AI call has reasoning off and a 4 second network timeout.
- **Tests.** 999 automated tests pass (`.venv/bin/python -m pytest -q`), plus phone type checks, logic checks and API contract checks.
- **Cost per AI turn:** about $0.0003. **Per photo read:** under one cent. Every live run so far (routing, photo reading, latency tests) cost about 3.5 US cents in total.
- **Cost per patient per month:** about ₹25 in API costs (our estimate from Sarvam and OpenRouter price pages, Dec 2026; range about ₹0 when everything runs on phone fallbacks, to about ₹66 at the high end).
- **Speech accuracy.** Sarvam's own test gets about 1 word in 5 wrong on Indian speech (word error rate about 19%, the vendor's figure). That is why every change is read back and the slip photo is checked against the dictation.

## Features of the web card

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

## How it works and what it depends on

The web card pipeline:

```
Doctor speaks ──► Wispr Flow types ──► Rule-based reader ──► Review card ──► Doctor confirms
                                        (no model, no key)    gaps marked         │
                                                                                  ▼
             Patient replays at home ◄── QR / 6-digit code ◄── Fixed sentences ──► Speech
                                                               per language       (Sarvam voices,
                                                                                   or phone voices)
```

- **Backend:** Python, FastAPI. Cards and voice app data are stored in Postgres when `DATABASE_URL` is set, otherwise in a local SQLite file.
- **Web card:** plain HTML, CSS and JavaScript. No build step, no CDN, strict Content Security Policy.
- **Phone app:** Expo (React Native) in `mobile/`, talking to the `/api/v2` API.
- **Reader:** rule-based (`app/reader.py`, `app/vocab.py`), with a 37-brand drug list (`app/data/drugs.csv`).
- **Speech:** natural Indian voices from Sarvam (Bulbul v3) when a key is set. Each line is made once and cached, so a repeated sentence costs nothing. Without a key, the phone's own voices speak.
- **Agent and photos:** Claude Haiku 5.5 reads what the patient says and Gemini 4 Hydrogen reads photos, both through OpenRouter (`AGENT_MODEL`, `OCR_MODEL`).

Every outside service has a fallback, so the core flow never stops.

| Dependency | Used for | If it gets costly or stops |
|---|---|---|
| Wispr Flow | The doctor's dictation | Typing and the browser microphone still work |
| Rule-based reader | Words into rows | Built in; no key or network needed |
| Sarvam (speech, voices, language detection, translation) | Natural speech in every language | Phone voices take over line by line; lines already made stay cached |
| OpenRouter (Claude Haiku, Gemini) | Free-speech understanding, photo reading | Rules answer urgent and simple requests; a stuck AI call times out and the rules answer; photos fall back to the dictation |
| Phone voices | Fallback speech | The printed slip; text and day strip stay readable |
| Free hosting and Postgres | Keeping cards for the QR link | One container; runs on any host, or on a local SQLite file |

Sarvam voice cost is about ₹3 per 1,000 characters. Each line is made once, then reused for every card that says it.

## Risks and what is not proven yet

| Risk | What we do about it |
|---|---|
| A wrong medicine, dose or fact is spoken | No AI says a medicine, dose or time. Medicine answers come only from vetted facts; if none, "please ask your doctor". Unclear values are flagged. Every change needs a spoken yes. |
| The AI or a voice service fails, or costs rise | Urgent and simple requests need no API. A stuck AI call times out and the rules answer. Phone voices replace Sarvam. About $0.0003 per AI turn. |
| Speech is misheard (about 1 word in 5 on Sarvam's own test) | Every change is read back first. The slip photo is checked against the dictation. |
| Consent and privacy on a shared phone | No name, phone number or login. A second phone can pair only by a code shown on the patient's phone. Alerts name no medicine, except an out-of-stock alert. |
| The patient has no smartphone | The guardian's phone, playback in the clinic, a printed picture slip. |

**What we do not know yet**

- **Will doctors use it?** It adds about 15 to 20 seconds per patient (our estimate, not measured). No practising doctor has used it yet.
- **Do patients understand more?** The self-check records this, but no real patient has used the card yet.
- **Are the sentences right?** Hindi, Marathi and Bengali sentences and fact translations await native-speaker review. Bengali is marked "not yet reviewed" in the app.
- **Does it change behaviour?** In 22 Indian trials (Front Public Health 2023), reminders alone had unclear effects; education plus follow-up worked. We bring the doctor's own words and a known family member, not reminders alone, but this is untested.
- **Is it a medical device?** Whether CDSCO (India's drug and device regulator) counts it as one is an open question. We relay what the doctor said and never prescribe or counsel.
- **How many will adopt it?** The adoption figures below are our assumptions, to test in a pilot.

## Launch plan and adoption estimate

1. **First users.** Three to five private clinic doctors near us, reached in person, plus our own families using family mode.
2. **What we measure.** Seconds per card; self-check answers on dose, timing, duration and food; replays and family shares per card; doses logged and alerts raised in the phone app.
3. **Then grow.** Charitable and migrant clinics, then partnership with the clinic software doctors already use. Patients never pay.

Paid for by a small clinic subscription, health missions, CSR funds and NGOs. A new language is added only after a native speaker reviews its sentences.

**Adoption, our estimate.** Per clinic: 25 patients a day, 20% over 60, about 4 visits a year, the app used for half of those, and 25% opting in gives about 47 patients a year, of whom about 37 are still active at 3 months. At 1,000 clinics that is about 47,000 patients a year, or about 94,000 if the doctor uses it for every older patient. These are our assumptions, to test in the pilot.

## Run it in one command

```
docker compose up --build
```

Open http://localhost:8000. No keys and no `.env` file are needed; the whole web flow works without them.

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
| Reading the dictated text | Built-in rule-based reader | Same |
| Speech output | The device's own voices | Natural Indian voices from Sarvam (Bulbul v3), cached per line; the device voice is still the fallback |
| Speech input | Wispr Flow, typing, or the browser microphone | Same; the phone app can use Sarvam |
| Phone app understanding | Phone speech recognition and a keyword router | A model agent through OpenRouter (`OPENROUTER_API_KEY`) |
| Photo reading | Canned sample results | A model reads the slip or pack |

Optional settings are listed in [`.env.example`](.env.example). Set `PUBLIC_BASE_URL` (and `TRUSTED_PROXY=1`) when hosting, so QR codes point to the public address.

### Run the backend for the phone app

```
python -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m uvicorn app.main:app --host 0.0.0.0 --port 8000
```

`--host 0.0.0.0` lets a phone on the same Wi-Fi reach it.

| Variable | What it turns on |
|---|---|
| `OPENROUTER_API_KEY` | The model agent (`AGENT_MODEL`) and photo reading (`OCR_MODEL`), both through OpenRouter |
| `SARVAM_API_KEY` | Hosted speech to text and Indian voices |
| `RUN_SWEEPER=1`, `SWEEP_SECRET` | Missed-dose and low-stock alerts. The **sweeper** is the job that checks doses and stock every few minutes; it runs inside the server, or you call its endpoint on a schedule |

With **no keys at all** the app still works: the phone's own speech recognition and voice, a keyword router for what the patient says, and canned photo results. For a demo with no key, set `OCR_FIXTURE_DEFAULT=1` so any photo reads as a sample prescription or pack. Leave it off otherwise, or a real photo gets a canned answer.

### Run the app on Android

The app is a development build (your own copy of the app with the Expo dev tools inside, not Expo Go). It needs Node 22.18 or newer (the mobile check scripts run `.ts` files directly; older 22.x needs `--experimental-strip-types`).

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

- The medicine name must come first in each sentence of a web dictation. Only the word lists in `app/vocab.py` are understood. Input is Hindi, Hinglish or English.
- Device voices vary. Many desktop browsers have no Marathi or Bengali voice; the card then stays readable and printable.
- The bundled drug list (37 brands) and the vetted facts table (32 generics) were written for the prototype and must be checked against product labels and by a pharmacist before real use.
- Machine-translated facts and sentences await native-speaker review.
- Push notifications on a real iPhone need a paid Apple developer account.
- Not tested with real doctors or patients yet.

## Development and repository layout

Commands use `.venv/bin/python` (macOS and Linux; on Windows use `.venv\Scripts\python`).

```
python -m venv .venv
.venv/bin/python -m pip install -r requirements-dev.txt
.venv/bin/python -m pytest
.venv/bin/python -m uvicorn app.main:app --reload
```

| Path | Contents |
|---|---|
| `app/` | FastAPI app: `main.py` (web card routes), `api_v2.py` (voice app API), the reader, speech, storage and the sweeper |
| `app/agent/` | The voice turn pipeline: rules, signals, the model agent, the answer checker and the reply builder |
| `app/patterns/` | Fixed patient sentences per language |
| `app/data/` | Brand list, vetted drug facts, Wispr Flow dictionary |
| `app/static/` | Doctor app, patient page, icons |
| `mobile/` | Expo phone app |
| `tests/` | Automated tests |
| `scripts/` | One-off tools, such as the fact translation script |
| `docs/product/` | Product brief, UX spec, language templates |
| `docs/architecture/` | Technical design, voice app, AI assistant, decisions, interfaces |
| `docs/testing/` | Test plan and manual checks |
| `docs/api/` | OpenAPI contract |
| `docs/pitch/` | Pitch decks |
| `docs/screenshots/` | App screenshots |

Start with [`docs/README.md`](docs/README.md).

<div align="center">
<br>
<b>BolParchi</b> · spoken once, understood at home.
</div>
