# BolParchi — the prescription that speaks

A voice-first prototype for the Scaler x Wispr hackathon "India Runs on Voice", theme **Healthcare access**.

In Indian clinics, medicine instructions are given once, quickly, on a slip written in English shorthand and brand names. Patients who cannot read it, elderly patients on many medicines, and migrants who do not share the doctor's language often leave without knowing how to take their medicines. In one rural study about one in four patients left without knowing the correct dosage.

**BolParchi:** the doctor tells the patient the medicines once, aloud, while Wispr Flow types the words into the app. The app turns those words into a numbered card. The doctor checks it, including every line the patient will hear with English beside it, and confirms. The device then speaks the card in the patient's language, and a QR code gives the patient the same card on their own phone, with no app, login or phone number. A family member can make the same card by repeating the medicines back to the doctor or chemist; the card always says where it came from.

## Start

```
docker compose up --build
```

Open http://localhost:8000. No keys or `.env` file are needed; the whole flow works without them.

## Try it

1. Choose **I am the doctor / clinic**.
2. Speak (with Wispr Flow) or type: `Pan 40 ek goli subah khali pet 5 din. Azee 500 ek goli raat khane ke baad 3 din.`
3. Press **Make card**, check the rows, choose a language, press **Confirm and speak**.
4. Open the patient page from the QR code, the 6-digit code, or **Open patient page**. Try **Check yourself** and **For doctor**. **Print slip** gives a black-and-white picture slip for patients without a smartphone.

Speak each medicine in this order: name and strength → how much → when → food → days.

## Using Wispr Flow

- In Flow, pick Hinglish, Hindi or English, click into the big text box, and dictate. The box is a plain text field, so Flow types straight into it.
- For better recognition of brand names, import `app/data/flow-dictionary.csv` into Flow's dictionary on the desktop app. Its effect on Indian brand names has not been measured.

## What works with and without keys

| Feature | Without keys (default) | With keys |
|---|---|---|
| Reading the dictated text | Built-in rule-based reader | Language-model reader — not built in this prototype; shows "key not set" |
| Speech output | The device's own voices | Natural Indian voices from Sarvam (Bulbul v3) for every line, cached so each sentence is paid for once; the phone's voice is still the fallback. Sarvam gives ₹100 free credit at sign-up |
| Speech input | Wispr Flow, typing, or the browser's microphone where available | Same |

Optional settings are listed in `.env.example`. Set `PUBLIC_BASE_URL` (and `TRUSTED_PROXY=1`) when hosting a live link so QR codes point to it.

## Other features

- **Same medicines as last time:** enter an earlier card's 6-digit code or link, change only what is different, confirm a new card. Private cards cannot be copied (they keep no names).
- **Clinic name:** typed once on a doctor's device; shown on its cards, print slip and doctor view. Never spoken, never on family cards.
- **WhatsApp:** the hand-over screen and the patient page send the card link with a neutral line in the patient's language. No medicine names in the message; audio files are never shared.

## Live link on Vercel + Neon (free, no sleep)

1. On vercel.com (sign in with GitHub), **Add New → Project**, import this repository. Vercel detects the FastAPI app in `app/main.py`; no settings needed.
2. In the project, **Storage → Create Database → Neon** (free plan, permanent, no card). It adds `DATABASE_URL` / `POSTGRES_URL` to the project.
3. Optional: **Settings → Environment Variables → `SARVAM_API_KEY`** for natural Indian voices. Redeploy.

QR codes use the project's production address automatically. Vercel functions start in about a second, so there is no one-minute wake-up.

## Live link on Render (free)

`render.yaml` is a Render Blueprint: a free Docker web service plus a free Postgres database.

1. On render.com, choose **New → Blueprint**, connect GitHub, pick this repository, and apply.
2. Render builds the Docker image, creates the database and sets `DATABASE_URL` itself. QR codes use Render's own address (`RENDER_EXTERNAL_URL`) unless `PUBLIC_BASE_URL` is set.

Free limits: the service sleeps after 15 minutes idle and takes about a minute to wake; the free database expires 30 days after creation. Cards are kept in Postgres, so they survive sleep and restarts.

## Safety design

- **Relay only.** No diagnosis, advice, dose checking or chatbot.
- **A human confirms every card.** The server rejects cards with unresolved gaps.
- **Fixed sentences.** Everything a patient hears comes from fixed sentence patterns in `app/patterns/`. No model writes patient text.
- **Nothing guessed.** Missing or conflicting details are flagged; unused words are shown to the speaker.
- **No personal data.** No name, phone number, age or diagnosis is collected. A private card discards medicine names entirely.

## Known limits

- The medicine name must come first in each sentence; only the word lists in `app/vocab.py` are understood. Input is Hindi, Hinglish or English.
- Device voices vary. Many desktop browsers have no Marathi or Bengali voice; the card then stays readable and printable.
- Hindi, Marathi and Bengali sentences and patient-page button labels (`app/patterns/*.json`) are drafts awaiting native-speaker review; Bengali is marked "unreviewed" in the app.
- The bundled drug list (37 brands) was written for the prototype and must be checked against product labels before real use.
- Not tested with real doctors or patients yet.

## Development

```
python -m venv .venv
.venv/Scripts/python -m pip install -r requirements-dev.txt
.venv/Scripts/python -m pytest
.venv/Scripts/python -m uvicorn app.main:app --reload
```

Design documents are in `docs/`; start with `docs/README.md`. Decisions made during the build are in `docs/DECISIONS.md`.
