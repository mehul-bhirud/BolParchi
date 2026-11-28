# Prompt for Claude Design: BolParchi pitch deck

Copy everything below the line into Claude Design. Attach the logo `app/static/icons/logo.svg` and these screenshots from `docs/screenshots/`: `02-doctor-review-mobile.png`, `06-doctor-handoff-qr-mobile.png`, `07-patient-card-mobile.png`, `09-print-slip.png` (optionally `05-doctor-bengali-check-desktop.png`).

---

Design a 12-slide, 16:9 pitch deck for **BolParchi** (logo and app screenshots attached), a hackathon entry (Scaler x Wispr "India Runs on Voice", theme: Healthcare access). It will be exported to PDF and read by judges who score the **words**, so every slide must stand on its own without a speaker. Text must stay real, selectable text, never baked into images.

## Who reads it and what they must take away

Judges skim the PDF. In under 2 minutes they must understand: the problem is real and measured; the doctor speaks once and the patient hears it again at home in their language; it is safe because a person confirms every card and no AI writes what the patient hears; it is built and live today; and the team knows what is not proven yet.

## Visual direction

- Feel: a warm, trustworthy Indian clinic slip ("parchi"), not a tech-startup deck. Calm, editorial, generous white space. One idea per slide.
- Colours (from the product):
  - paper `#f7f3ea` (background), sheet `#fffdf8` (cards), hairlines `#e2dccd`
  - ink `#14251e` (text), secondary ink `#4a5a53`
  - pharmacy green `#0f5b45` (primary; dark section slides), green-soft `#e3efe8`
  - marigold `#f2a516` (accent only: sound, listening, one highlight per slide), marigold-soft `#fdf0d2`
  - amber attention `#8a4b00` on `#fff1d9` (only for "missing" or "not proven")
- Logo (attached as `logo.svg`): a rounded green tile `#0f5b45` with a cream speech bubble shaped like a prescription slip ("parchi"), a folded marigold corner `#f2a516` and four green voice bars inside. Use the file as given; do not redraw, recolour or stretch it. Put it on the cover (large) and small beside the wordmark in each slide's footer.
- Wordmark: "BolParchi" set in Baloo 2 ExtraBold (800), two-tone: "Bol" in green `#0f5b45`, "Parchi" in ink `#14251e` (on green slides, "Bol" in marigold `#f2a516` and "Parchi" in cream `#fffdf8`). Always one word, capital B and P.
- Type: headlines and big numbers in **Baloo 2** (Google Fonts; Bold 700, ExtraBold 800 for the cover and stats), tight line height (about 1.15). Body and labels in **Noto Sans** (400/500). Indian-language lines: Baloo 2 for Hindi/Marathi (it covers Devanagari), Noto Sans Bengali for Bengali. Big confident headlines (one sentence each), body never below 18 pt in the PDF.
- Use simple line icons (sun-to-moon day strip, speaker, QR, printer, family, lock). No stock photos of doctors, no emoji, no gradients, no 3D, no clip art.
- Stats as large numerals with a one-line label. Sources in small text at the foot of the slide, still readable.
- Use the attached screenshots: the review card (02) on slide 4 or 10, the "Card ready" QR screen (06) on slide 4, the Bengali patient page (07) on slide 5, the print slip (09) on slide 8. Place phone shots in a plain phone frame, crop to the relevant part, never shrink them so small the text cannot be read. Do not redraw the app.
- Consistent grid: eyebrow label, headline, content, footnote. Slide number bottom-right.

## Do not

- Do not add claims, numbers, testimonials, partner names or any logo other than the attached BolParchi logo.
- Do not say "AI-powered". The reader is rule-based on purpose.
- Do not shrink text to fit; cut words or split instead. Nothing may overlap or run off the slide.

## Slide content (keep the meaning; you may tighten wording)

**1. Cover (green)**
- Eyebrow: INDIA RUNS ON VOICE · HEALTHCARE ACCESS
- Title: BolParchi
- Line: The prescription that speaks: said once by the doctor, heard again at home in the patient's own language.
- Footer: Try it: bolparchi.vercel.app · Code: github.com/mehul-bhirud/bolparchi

**2. The problem**
- Headline: Medicine instructions are said once, in a hurry, and then they are gone.
- 1 in 4: patients at a rural Puducherry health centre left without knowing the correct dose. Dispensing took about 20 seconds.
- 40%: of literate patients in a Kolkata study understood how often to take their medicine.
- 16%: of patients in a Mumbai hospital study got any medicine information from the doctor.
- Line: Hit hardest: elderly patients on many medicines, people who can't read the slip, and migrants.
- Source: Rural Puducherry, n = 1,200 (2024); Kolkata, n = 380 (news report of the study); KEM Hospital Mumbai, n = 145 (2019). Exit interviews; at-home understanding is not measured.

**3. Who it is for**
- Headline: Built for the private clinic, where most of India goes first.
- 43%: of treated illnesses in India are handled by private doctors and clinics. Our first speakers.
- 15 crore: people in India are over 60, many on several medicines a day. Our first listeners.
- 12 lakh: registered migrant workers in Tamil Nadu alone, often treated in a language they don't speak.
- Line: Not targeted first: government outpatient departments, where a doctor has about two minutes per patient.
- Source: NSS 75th round, 2017–18; India Ageing Report 2023 (UNFPA, IIPS): 149 million aged 60+ in 2022; Tamil Nadu labour registry figures as reported, Nov 2025.

**4. The solution (green)**
- Headline: The doctor speaks once. The patient hears it again at home.
- Lede: BolParchi turns what the doctor already tells the patient into a numbered medicine card, spoken in the patient's language, opened with one QR code. No app, no login.
- Three steps (show as a left-to-right flow): **Speak**: the doctor tells the patient the medicines as usual; Wispr Flow types the same words into BolParchi. **Check**: a card appears; anything missing is marked; the doctor sees every line the patient will hear, with English beside it. **Hand over**: the phone speaks the card; a QR code gives the patient the same card to replay at home and share with family.

**5. What the patient gets**
- Headline: From one spoken sentence to a card they can hear again.
- The doctor says: "Pan 40 ek goli subah khali pet 5 din."
- The patient hears (Hindi; also Marathi, Bengali, English): दवा नंबर एक: Pan 40। एक गोली, सुबह। खाली पेट। 5 दिन तक।
- Show this as a before/after: speech bubble, then the card.
- Day strip: morning, afternoon, evening, night, with the dose in each; readable without reading.
- Check yourself: "When do you take medicine number one?" The patient taps; a wrong answer replays that medicine.
- For the next doctor: brand, generic name, dose and timing, plus the doctor's own words.

**6. Why voice, why the doctor**
- Headline: Speaking costs the doctor nothing extra. Listening is the one channel every patient has.
- We started with the chemist, then dropped it: chemists aren't paid to counsel, have about 20 seconds per customer and are often unlicensed.
- So the doctor speaks: a private consultation runs 6 to 13 minutes; the doctor is already explaining, so the same words write the card.
- And family can too: a son or daughter repeats the medicines back to the doctor or chemist; the card says whether it was confirmed or written from memory.

**7. Safety by design (marigold-soft background)**
- Headline: It relays what the doctor said. It never adds, guesses or advises.
- Six tiles: **A person confirms**: nothing reaches the patient until the speaker confirms; the server rechecks every card. **Fixed sentences**: patient lines come from reviewed patterns per language; no AI model writes or translates what a patient hears. **Nothing guessed**: a missing dose, time or duration is marked, never filled in. **No personal data**: no name, phone, age or diagnosis collected; a private card drops medicine names. **Clear source**: each card says who made it: the clinic, family with the doctor's yes, or family from memory. **No diagnosis**: no advice, dose checking or chatbot.

**8. Reaching everyone**
- Headline: It works for the patient with no smartphone, too.
- Six tiles: Played in the clinic (the doctor's phone speaks it before the patient leaves). Printed picture slip (big numbers, sun-to-moon day strip, words in the patient's language). Family on WhatsApp (one link a son or daughter in another city can replay). Private card (names left out for sensitive medicines on a shared phone). Play here only (no link, no QR). Four languages (Hindi, Marathi, Bengali, English, chosen per patient).
- Footnote: Over half of Indians aged 60+ use basic phones, so clinic playback and the printed slip are the baseline, not an extra.

**9. What it depends on**
- Headline: Every outside service has a fallback, so the core flow never stops.
- Table (Dependency | Used for | If it gets costly or stops): Wispr Flow | the doctor's dictation | typing and the browser microphone still work. Rule-based reader | words into rows | built in, no key or network. Sarvam Indian voices | natural speech in every language | phone voices take over line by line; lines already made stay cached. Phone voices | fallback speech | printed slip; text and day strip stay readable. Free hosting and Postgres | keeping cards for the QR link | one container; runs on any host or a local SQLite file.
- Line: Voice cost: about ₹3 per 1,000 characters, and each line is made once, then reused for every card that says it.

**10. What is built today (green)**
- Headline: A working product, live now. Every feature here works end to end.
- Six tiles: Speak to enter (Wispr Flow types Hinglish, Hindi or English; typing and the browser mic also work). Reads it into a card (name, dose, time, food and days; gaps marked, unused words shown, brands matched to generic names). Natural Indian voices (Hindi, Marathi, Bengali, English; the doctor checks each line with English beside it). Patient page by QR (play all or one medicine, day strip, tap-to-answer self-check, view for the next doctor). For every patient (printed picture slip, private card, play-here-only, family mode with a clear source). Built for the clinic day (same medicines as last time in one step, the clinic's name on its cards, one-tap WhatsApp for family).
- Footer: Try it: bolparchi.vercel.app · Open source on GitHub.

**11. Launch plan**
- Headline: Start with five clinics we can walk into. Measure understanding, not downloads.
- Numbered steps: 1. First users: three to five private clinic doctors near us, reached in person, plus our own families using family mode. 2. What we measure: seconds per card; self-check answers on dose, timing, duration and food; replays and family shares per card. 3. Then grow: charitable and migrant clinics, then partner with the clinic software doctors already use. Patients never pay.
- Line: Paid for by a small clinic subscription, health missions, CSR funds and NGOs. A new language is added only after a native speaker reviews its sentences.

**12. What we have not proven yet (green, closing)**
- Headline: What the first pilot has to answer.
- Will doctors use it? It adds about 15 to 20 seconds per patient; not yet tested with a practising doctor.
- Do patients understand more? The self-check records it, but no patient has used the card yet.
- Are the sentences right? Hindi, Marathi and Bengali lines await native-speaker review.
- Closing line, large: BolParchi: spoken once, understood at home.
- Footer: bolparchi.vercel.app · github.com/mehul-bhirud/bolparchi

## Before you finish

Check every slide at export size: no overlapping or clipped text, nothing off the edge, Devanagari renders correctly, contrast at least 4.5:1, and the PDF text is selectable.
