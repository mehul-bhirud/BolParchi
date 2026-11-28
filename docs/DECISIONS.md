# Decisions log

Choices made during the build where the specs were unclear or were narrowed.

| # | Date | Decision | Reason |
|---|---|---|---|
| D1 | 28 Nov | Keyed mode (language-model reader, hosted voices) is not built. `/api/config` reports both off; `/api/cards/{id}/audio` returns `key_not_set` | Deadline. Avoids writing third-party API calls without reading current docs |
| D2 | 28 Nov | Segmentation splits only at sentence punctuation and joining words (`phir`, `uske baad`, `then`, `and then`, `फिर`). It does not split on a second drug-list name | Keeps the reader independent of the drug list. Speakers are taught one sentence per medicine |
| D3 | 28 Nov | A segment becomes a medicine when it sets any schedule field or has a strength. The drug list is not consulted for this | Same as D2 |
| D4 | 28 Nov | Added `name_core` to the item: the name words without form word or strength | Matching needs the bare name |
| D5 | 28 Nov | Drug-name spoken forms are not used; names are spoken as written | Fixture lines in `04-language-templates.md` show names as written. Fewer moving parts |
| D6 | 28 Nov | Amounts with unit `ml` are spoken as digits | Fixture S4 shows `10 ml`; measures read better as digits |
| D7 | 28 Nov | `subah shaam` is treated as explicit slot words (morning and evening) | Matches parser spec 5.4 note and fixture F18 |
| D8 | 28 Nov | Request-size limit checks Content-Length only; chunked bodies are not capped. Uvicorn runs without proxy headers, so behind a hosting proxy set `PUBLIC_BASE_URL` for correct QR links | Low risk for a prototype; trusting forwarded headers made the rate limiter spoofable |
| D9 | 28 Nov | Conflicting values in one medicine are never resolved by the reader: two amounts mark it special; two durations or two food phrases leave the field empty and show the words as unused | Review finding: the first version kept the first value silently |
| D11 | 28 Nov | `TRUSTED_PROXY=1` makes rate limits use the first `X-Forwarded-For` address. Off by default. Set it for a hosted live link | Behind a proxy every visitor otherwise shares one rate-limit bucket |
| D12 | 28 Nov | Part-day durations ("1.5 din") are not read; the words are shown as unused | Never round a value the speaker said |
| D10 | 28 Nov | Brand and generic names on stored cards are re-derived from the drug list on the server; the client value is ignored | Review finding: client text could reach the patient |
| D13 | 28 Nov | Cards are stored in Postgres when `DATABASE_URL` is set; SQLite otherwise. `render.yaml` deploys the free Render web service with a free Render Postgres | Free Render web services lose their filesystem on every sleep, restart and redeploy |
| D14 | 29 Nov | D1 reversed for voices: hosted Indian voices (Sarvam Bulbul v3) are built. The audio route takes only a card id and a line index, rebuilds the line from the stored card, caches each line by hash (model, speaker, pace, language, text), caps new characters per day, and falls back to the phone voice on any failure. No key = unchanged behaviour | Most devices lack Marathi and Bengali voices; the user wants free services only, and Sarvam's sign-up credit is free |
| D15 | 29 Nov | Clinic label is display-only, set per device, kept only on doctor-mode cards, charset-checked, never in a spoken or patient sentence pattern | docs/02 §12: a card must not be presented as verified by a named doctor |
| D16 | 29 Nov | WhatsApp shares only the link with a neutral line; the audio file is never shared | Sarvam's terms forbid standalone distribution of generated audio |
| D17 | 29 Nov | Free hosting target is Vercel (Hobby) with Neon Postgres (free, permanent). Config reads VERCEL_PROJECT_PRODUCTION_URL, POSTGRES_URL and uses /tmp on Vercel | The user wants free services only; Render's free tier sleeps and its free database expires after 30 days |
| D18 | 29 Nov | Not built: smart reader (paid key), offline save, extra languages | Paid service, or time; see docs/11 |
