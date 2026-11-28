# 10. Manual tests before submitting

Things the automated tests and the layout checker cannot cover. Do them on a real Android phone and the clinic-style PC, on the live link (https://bolparchi.onrender.com). Open the link once a minute before you start: the free host sleeps after 15 minutes.

## A. Must do (blocks the demo video)

| # | Test | How | Pass when |
|---|---|---|---|
| A1 | Wispr Flow dictation | On the PC or Android, choose Doctor, click into the big box, dictate with Flow: `Pan 40 ek goli subah khali pet 5 din. Azee 500 ek goli raat khane ke baad 3 din.` Press Make card | Text lands in the box unchanged; two medicines appear with no amber flags |
| A2 | Flow with your own wording | Dictate 10 regimens the way a doctor would, varying order and words | Note every row that is wrong or flagged. Send me the exact text Flow typed for any that failed, so I can extend the word lists |
| A3 | Phone voices | Android: Settings → Text-to-speech → Google → install Hindi, Marathi and Bengali voice data. Make a card in each language and press Play | The card is spoken in that language at a slow pace. If a language has no voice, use Hindi in the video |
| A4 | QR scan from a second phone | Make a card on one device, scan the QR with another phone's camera | The patient page opens with no login; Play all speaks it |
| A5 | 6-digit code | On the second phone open `bolparchi.onrender.com/k/<code>` | Same patient page opens |
| A6 | Print slip | Press Print picture slip, print to PDF or a black-and-white printer | One A5 page for up to six medicines; numbers and day strips clear; no buttons printed |

## B. Should do (quality)

| # | Test | Pass when |
|---|---|---|
| B1 | Self-check on the phone: answer one wrong | Wrong answer replays that medicine, then asks again |
| B2 | Family mode: confirm with "from memory" | Patient page starts with the amber "written from memory" line, spoken first |
| B3 | Private card on a phone | No medicine name anywhere on the page, print slip or audio |
| B4 | Share button on the phone | Phone share sheet opens; shared text has no medicine name |
| B5 | Phone keyboard on the Speak screen | Typing does not zoom the page; the Make card button stays reachable |
| B6 | Phone with a notch, landscape too | Nothing hidden under the notch or home bar |
| B7 | Dark mode on the phone | Text readable everywhere |
| B8 | Slow network (Chrome DevTools → Slow 3G, or mobile data) | Patient page usable within a few seconds |

## C. People (cannot be done by software)

| # | Test | Why |
|---|---|---|
| C1 | A fluent Hindi, Marathi and Bengali speaker reads every line in `app/patterns/*.json` | All non-English text is a draft |
| C2 | Check the 37 rows in `app/data/drugs.csv` against real labels | The generic names shown to the next doctor must be right |
| C3 | Two or three real people try it (a doctor if possible, and an older relative as the listener) | The deck says this is unproven; even 3 users give you a quote and a number |
| C4 | Time a real card from first word to Confirm | The deck claims about 15–20 seconds added; replace with your measured number |

## D. Submission

| # | Check |
|---|---|
| D1 | Fresh clone of the GitHub repo, `docker compose up --build`, open http://localhost:8000 — main screen loads with no `.env` |
| D2 | Deck exported as PDF; open it and confirm the text can be selected (judges read the words) |
| D3 | YouTube video public or unlisted, 3 minutes or less, opens in a private window |
| D4 | Live link opens on mobile data, not only home Wi-Fi |
| D5 | Team lead submits once, before 30 Nov, 11:59 pm IST |
