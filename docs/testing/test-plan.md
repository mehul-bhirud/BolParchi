# Test plan

## 1. Approach

- The reader, name matching and sentence assembly are pure and are tested from the fixture tables in the specs. Write these tests first.
- The API is tested through the FastAPI test client against a temporary database.
- The front end is checked by hand with the list in section 3. There is no browser automation in the prototype.
- No test may need a secret key or the network.

Run all automated tests with `pytest` from the repository root.

## 2. Automated tests

### 2.1 Reader (`tests/test_reader.py`)

| Test | Source |
|---|---|
| One test per fixture F1 to F25. Fixtures marked "after matching" run reader and matching together | `docs/architecture/reader-spec.md` section 7 |
| Every fixture's unused list matches exactly | Same |
| Reader never sets a field absent from the input | Property check: for each fixture, each non-empty output field maps to consumed words |
| Devanagari digits and words read the same as Latin | F11 plus one mixed-script case |
| Decimal point is not a segment end | `Syrup 2.5 ml subah 3 din.` gives one item |
| Twelve-medicine limit | Thirteen segments return twelve items and the rest as unused |

### 2.2 Name matching (`tests/test_matching.py`)

| Test | Source |
|---|---|
| M1 to M6 | `docs/architecture/reader-spec.md` section 7 |
| Exact brand match is case- and space-insensitive | `pan40`, `PAN 40`, `Pan-40` |
| Devanagari alias matches | `पैन 40` |
| Empty or very short name is unmatched | |

### 2.3 Sentences (`tests/test_sentences.py`)

| Test | Source |
|---|---|
| S1 to S8 for every language listed in each fixture | `docs/product/language-templates.md` section 7 |
| Opening line for every language and every source, including S9 | `docs/product/language-templates.md` section 6 |
| Slot joining for one, two, three and four slots, each language | Section 5.3 join rule |
| Special item yields exactly two lines | S7 |
| `not_said` field yields no line | S8 |
| No output line contains text outside the pattern files, the name, and digits | Guard for the "no model-written patient text" rule |
| Unknown language code raises a clear error | |

### 2.4 API (`tests/test_api.py`)

| Test | Expectation |
|---|---|
| `GET /health` | 200, `ok` true |
| `GET /` with no environment variables | 200, HTML |
| `GET /api/config` with no keys | Both keyed features false; four languages; Bengali `reviewed` false |
| `POST /api/parse` with fixture F3 | Two items, no flags |
| `POST /api/cards` without `confirmed: true` | 4xx; nothing stored |
| `POST /api/cards` with an unresolved blocking flag | 422 |
| `POST /api/cards` with a flag resolved through `not_said` | 200 |
| `POST /api/cards` valid | Returns id of 22 characters, 6-digit code, URL |
| `POST /api/cards` with missing or unknown `source` | 4xx; nothing stored |
| `POST /api/preview` for Hindi | Each line has `text` equal to the Hindi assembly and `english` equal to the English assembly of the same item; nothing is stored |
| `GET /api/cards/{id}` for each of the three sources | `opening` equals the template line for that source and language |
| `POST /api/cards` with `private: true` | Stored row holds no name, generic, strength or dictated text; the API response and the patient page HTML contain none of the dictated medicine names |
| Private card sentences | First line of each medicine is the "number only" line (fixture S10) |
| `POST /api/cards` with `handoff: play_only` | `short_code` null; QR endpoint 404; `GET /api/cards/{id}` still 200 |
| `GET /c/{id}/print` | 200; contains each medicine number; contains the QR code only when the card is not play-only |
| Patient page title for any card | Exactly "BolParchi"; no medicine name in title or link-preview tags |
| `GET /api/cards/{id}` | Sentences equal those from `sentences.py` for the stored items |
| `GET /k/{short_code}` | Redirects to the card |
| `GET /api/cards/{unknown}` | 404 |
| `GET /api/cards/{id}/qr.svg` | 200, SVG |
| `GET /api/cards/{id}/audio` with no key | 503, code `key_not_set` |
| `POST /api/cards/{id}/events` check event | Stored; visible in the database |
| Speaker text containing HTML | Returned as text; never interpreted |
| Oversized body | Rejected |

### 2.5 Keyed paths

Tested only with fake clients injected in place of the real ones (speech to text, agent model, photo reading, hosted voice, push):

| Test | Files |
|---|---|
| Hosted voice: cache, daily character cap, fallback to the phone voice | `tests/test_tts.py` |
| Speech to text: long audio in pieces, language detection, fallback to the device transcript | `tests/test_stt.py`, `tests/test_language.py` |
| The one structured model answer and the checks on it | `tests/test_answer.py`, `tests/test_verify.py`, `tests/test_chatfilter.py` |
| Photo reading and its fusion with the dictation | `tests/test_ocr_providers.py`, `tests/test_ocr_fixture.py`, `tests/test_fusion.py` |
| Push delivery and the sweeper | `tests/test_push.py`, `tests/test_sweeper.py` |

### 2.6 Phone app API and voice turns

| Test | Files |
|---|---|
| Devices, pairing, medicines, today, alerts | `tests/test_api_v2.py`, `tests/test_store_v2.py` |
| Rules router, yes and no, signals, memory | `tests/test_rules.py`, `tests/test_memory.py` |
| Whole turns: questions, dose log, prescription flow, stock flow | `tests/test_turn_core.py`, `tests/test_turn_answer.py`, `tests/test_turn_flows.py`, `tests/test_turn_stock.py` |
| Doses, schedule and stock maths | `tests/test_domain_*.py` |
| Config-driven conversations | `tests/test_scenarios.py` with `tests/scenarios/*.json` |
| Phone app logic and API contract | `mobile/scripts/logic-check.ts`, `mobile/scripts/contract-check.ts` |

## 3. Manual checks

Do these in Chrome on a desktop and on one Android phone.

| # | Check | Pass when |
|---|---|---|
| C1 | Dictate the two-medicine example with Wispr Flow | Text lands in the field unchanged; rows are right |
| C2 | Dictate with the browser microphone button | Text is appended; rows appear |
| C3 | Type the example | Same rows |
| C4 | Leave out the days for one medicine | Amber flag; Confirm disabled; "Not said" enables it |
| C5 | Add a stray sentence | It is shown as "Not used" |
| C6 | Confirm in Hindi | Card is spoken in order, slowly, in a Hindi voice |
| C7 | Confirm in English, Marathi, Bengali | Spoken, or the "no voice" line appears. Record which voices each device has |
| C8 | Scan the QR code with a second phone (hosted link only) | Patient page opens with no prompt |
| C9 | Enter the 6-digit code address | Same page |
| C10 | Play one medicine | Only that medicine is spoken; its card is highlighted |
| C11 | Self-check: answer one wrong | "Listen once more", replay, question repeats |
| C12 | Doctor view | Table, original words, notice |
| C13 | Share | Share sheet opens or link is copied |
| C14 | Patient page at 360 px width, large system font | Nothing overlaps; buttons stay at least 56 px |
| C15 | Turn off the network after the patient page loads | Card readable; browser voice still plays |
| C16 | View page source and network panel | No third-party requests; no personal data |
| C17 | First visit: choose doctor; reload | Choice remembered; S1 shows doctor wording |
| C18 | Doctor mode, Bengali chosen | "The patient will hear this" shows each Bengali line with English beside it |
| C19 | Family mode: confirm with "said yes", then make another with "from memory" | Opening line and doctor-view label differ as specified; the unconfirmed card shows the amber band and speaks the caution first |
| C20 | Print a three-medicine card on a black-and-white printer, or to PDF | One page; numbers and day strips clear; no buttons printed |
| C21 | Private card: open the patient page, play it, print it, view page source | No medicine name anywhere |
| C22 | Play here only | No QR code or short code on the hand-off screen; Play and Print work |

Record the outcome of C6 and C7 per device in `docs/architecture/decisions.md`. Voice availability is an unverified assumption of the design.

## 4. Clean-start check (do before every push, and last thing before release)

Anyone must be able to start the app from the repository with one command and no keys. A failure here blocks release.

1. Clone the public repository into a new empty folder on a machine or user account that has never run the project.
2. Confirm there is no `.env` file and no relevant environment variable set.
3. Run `docker compose up --build`.
4. Wait for the health check to pass.
5. Open `http://localhost:8000`. The dictation screen must appear.
6. Complete the core flow by typing the example. The card must be spoken and the patient page must open from the "Open patient page" button.
7. Stop and remove the containers and volume; repeat step 3 once to confirm a second clean start.

Common causes of failure to rule out: a compose file that requires a missing `.env`; a start-up call to an external service; a dependency fetched at run time; a hard-coded host path; a port already in use; line-ending problems in shell scripts written on Windows.

## 5. Accuracy checks (not pass or fail)

These are not pass or fail. They produce numbers for the product claims.

| Check | Method | Output |
|---|---|---|
| Flow on Indian brand names | Dictate 20 regimens using the seed list, with and without the Flow dictionary file | Names right out of 60 or so, both ways |
| Reader on real dictation | Same 20 regimens through the reader | Fields right; flags raised; anything silently wrong |
| Time to confirm | Stopwatch on 10 runs | Median seconds |

A "silently wrong" field, where the reader set a value the speaker did not say and raised no flag, is the one result that must be fixed before release.
