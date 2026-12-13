# Product brief

## 1. Problem

In Indian clinics, medicine instructions are given once, quickly, and the slip uses English shorthand and brand names. Nothing the patient can consult again goes home. In one rural study about one in four patients left without knowing the correct dosage. Low-literate patients, the elderly and migrants who do not share the doctor's language are affected most.

## 2. Who uses it

The design was first built around the chemist. A social audit showed that fails: the chemist gains nothing, has about 20 seconds per customer, is often unlicensed, and would be creating a record that can be used against them. The main user is now the **private clinic doctor**, with the **family caregiver** as a second way in.

| Role | Who | Device | Why they would do it |
|---|---|---|---|
| Doctor (main speaker) | Private GP or small-clinic doctor | Clinic PC or own phone, with Wispr Flow | Has 6 to 13 minutes per patient; is the prescriber, so a record is normal; gains repeat patients and fewer confused return visits |
| Family caregiver (second speaker) | Adult son, daughter or daughter-in-law who manages the medicines | Own Android phone, with Wispr Flow | Worry for a parent; already photographs prescriptions |
| Listener | The patient | Any phone with a browser; possibly none | May not read any script; may be elderly with low vision |
| Next clinician | Doctor or chemist at a later visit | Any phone or PC | Wants brand, generic, strength and schedule at a glance |

Not targeted: government outpatient departments (1.5 to 2.6 minutes per patient) and chemist counters.

## 3. The one core flow (doctor)

1. **Say it once.** The doctor tells the patient the regimen aloud, in a fixed order per medicine, while Wispr Flow types it into the app. Speaking to the patient and entering the card are the same act. Example: `Pan 40 ek goli subah khali pet 5 din. Azee 500 ek goli raat khane ke baad 3 din.`
2. **Review.** Numbered rows appear under the original words. Gaps and doubts are flagged. Unused words are listed.
3. **Fix.** The doctor taps to fix or dictates again.
4. **Language and check.** The doctor picks the patient's language. The exact lines the patient will hear are shown, each with its English equivalent beside it, so a doctor who does not read that language can still check them.
5. **Confirm.** One button. Nothing exists for the patient before this.
6. **Speak and hand over.** The device reads the card aloud. A QR code and a 6-digit code open the patient page.

### The same flow for a caregiver

The screens are the same. Three things differ:

- The caregiver repeats back what they were told, in front of the doctor or chemist, who only listens and says yes or corrects.
- At step 5 the caregiver chooses one of two buttons: "Doctor or chemist heard this and said yes", or "I wrote this from memory".
- The card carries that choice as a visible label and as its spoken opening line.

This is one flow with a setting, not a second product. The demo shows the doctor flow.

## 4. How the card states its source

| Source | Who entered it | Opening line the patient hears | Label on the doctor view |
|---|---|---|---|
| `clinician` | Doctor or clinic staff | "Your medicines, as told by your doctor." | Entered at the clinic |
| `family_confirmed` | Caregiver, read back and agreed | "Your family wrote this down and checked it with the doctor or chemist." | Family, confirmed by read-back |
| `family_unconfirmed` | Caregiver, from memory | "Your family wrote this from memory. Please check once with your doctor or chemist." | Family, not confirmed |

The app has no accounts and cannot prove who is a doctor. The source is what the person holding the device declared. State this limit openly.

## 5. Scope

### In the prototype

- Choice of "I am the doctor" or "I am family", remembered on the device.
- Dictation field that accepts Flow, typing, and a browser microphone button.
- Rule-based reader; flags for missing fields; unused-word list.
- Drug-name matching against a bundled list, with generic name shown.
- Review screen with editable rows.
- Patient-language preview with English beside each line.
- Confirm gate, with the source recorded.
- Four output languages: Hindi, Marathi, English, and Bengali labelled "unreviewed".
- Spoken playback through device voices.
- Patient page: play all, play each medicine, number, day strip, food icon, duration, source line.
- Self-check: one tap question per medicine, with replay on a wrong answer.
- Doctor view.
- QR code and 6-digit code.
- **Printed picture slip:** a print layout of the card for patients with no smartphone, printed on the clinic's own printer through the browser.
- **Private card:** a switch that leaves medicine names off the patient page, audio and slip, for sensitive medicines on shared phones.
- **Play here only:** a switch that makes no QR code or short code, for patients who want nothing on a phone.
- Optional keyed upgrades: language-model reading, hosted voices.

### Not in the prototype

- Repeat visit by scanning an old card.
- Double confirmation for weekly medicines.
- Strip photos, call-in phone line.
- Cards saved on the patient's phone, expiry controls.
- Languages beyond the four above.
- Any ABHA or health-record link.
- Printing a legal prescription. The card is not a prescription.

### Never

These hold for the web card. The phone app (section 9) lifts the three marked items, with its own checks.

- Diagnosis, advice, dose or interaction checking. (Also never in the phone app.)
- Reading prescription photos or handwriting. (The phone app reads photos of prescriptions and medicine packs.)
- Reminders or outbound messages. (The phone app sends reminders and guardian alerts.)
- Patient-facing sentences written by a model. (In the phone app a model may add one short friendly line, which code drops if it holds a digit, a number word or a medicine name. Medicines, doses and times are still only from fixed sentences.)
- Collecting any personal identifier. (The phone app has no name, phone number or login either; a phone gets a random secret token so a family member can pair with it.)

## 6. Acceptance criteria

| # | Criterion |
|---|---|
| A1 | With no keys, the main screen loads within 5 seconds of the container being ready |
| A2 | Dictating the two-medicine example in section 3 yields two rows with every field correct and no flags |
| A3 | Removing "5 din" from the first medicine yields a duration flag on row 1. Confirm is allowed only after the speaker fills it or marks it "not said" |
| A4 | Text that fits no rule appears in the "not used" list |
| A5 | No patient page or audio exists for a card before Confirm |
| A6 | After Confirm, choosing Hindi and pressing Play speaks the fixed Hindi sentences for each medicine in order |
| A7 | The QR code and the 6-digit code both open the same patient page |
| A8 | The patient page works with no login and shows no personal data |
| A9 | A wrong self-check answer replays that medicine; the result is stored |
| A10 | The doctor view shows brand, generic, strength, schedule, duration, date, source and the original dictated text |
| A11 | A medicine marked special is spoken only as the fixed "ask your doctor or chemist" sentence |
| A12 | With a key missing, each keyed feature shows "key not set" and the flow still completes |
| A13 | Before Confirm, every patient-language line is shown with its English equivalent, and both come from the same stored item |
| A14 | A card made in family mode cannot be confirmed until one of the two source buttons is chosen; the spoken opening line and the doctor-view label match the choice |

| A15 | The print view fits one page for up to six medicines, shows numbers, day strips, food and duration, and prints legibly in black and white |
| A16 | A private card's patient page, audio, slip and API response contain no medicine name, no generic name and no dictated text; the server does not store them |
| A17 | A "play here only" card has no QR code and no short code; it can still be played and printed from the doctor's device |
| A18 | No page title, link preview or share text ever contains a medicine name |

## 7. Measures the prototype must be able to record

- Self-check answers per card (correct or wrong per medicine).
- Number of speaker edits before Confirm.
- Seconds from first keystroke to Confirm.
- Plays per card.
- Source of each card.

These are stored against the card only. No identity is attached.

## 8. Social risks that remain

| Risk | Status |
|---|---|
| Doctor sees it as extra work | Reduced by "say it once": speaking to the patient is the entry. About 15 to 20 seconds still added. Untested |
| Caregiver hesitates to repeat back to a doctor | The family screen offers one polite line to say. Untested |
| Caregiver enters wrong details from memory | Labelled and spoken as unconfirmed. Not prevented |
| Patient with no caregiver and no smartphone | Playback in the clinic, then a printed picture slip with numbers matching the strips. Pictures alone are weak without the spoken playback first. A call-in phone line is left for the full version |
| Sensitive medicines on a shared phone | Private card and "play here only". Anyone holding both the strips and the phone can still work it out |
| Existing clinic software adds the same feature | Possible, and not preventable. What is hard to copy quickly: reviewed sentence patterns per language, self-check data, and family mode, which needs no clinic software. Long-term route is to become the patient-understanding layer inside that software |

## 9. The phone app (added 12 December)

The web card above still works as described. Beside it there is now a phone app (Expo, in `mobile/`) with one big voice button, for the days after the clinic visit.

| Who | What they do |
|---|---|
| Patient | Asks "which medicine now?", says "I took it", answers when the app asks about a dose not yet confirmed, records a prescription by speaking it and then photographing the slip |
| Guardian (family member) | The patient's phone shows the family panel and a banner for missed doses, low stock and urgent alerts. Pairing a second phone with a 6-digit code exists in the backend API but the app does not offer it for now |

Safety line: **no AI says a medicine, a dose or a time.** Every fact is built by the server from fixed sentences; nothing is saved without a spoken yes; notifications never show a medicine name. Design: `docs/architecture/voice-app.md`. Decisions: `docs/architecture/decisions.md` from D19.
