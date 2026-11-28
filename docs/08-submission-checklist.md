# 08. Round 2 submission checklist

One submission per team. It can be made only once. Deadline: **30 Nov 2026, 11:59 pm IST**. Theme: **Healthcare access**.

## 1. What is submitted

| # | Item | Required | Rule from the dashboard |
|---|---|---|---|
| 1 | Code on GitHub | Yes | Public; `docker-compose.yml`; starts and shows the main screen with no secret keys; about 300 or more lines of own code |
| 2 | Demo video on YouTube | Yes | Public or unlisted; 3 minutes or less; shows the product working |
| 3 | Pitch deck as PDF | Yes | Organisers read the words, not the pictures. Four topics, below |
| 4 | Live link | Optional | Small bonus if it works; never counts against |

## 2. Repository checklist

- [ ] Repository is public.
- [ ] `docker-compose.yml` is at the repository root.
- [ ] Clean-start check passed on a fresh clone (`06-test-plan.md` section 4).
- [ ] No `.env`, key, token or password in the repository or its history.
- [ ] `.env.example` lists the optional variables with empty values.
- [ ] Root `README.md` covers: what it is, the one-command start, the two modes, what works without keys, known limits, where Wispr Flow fits.
- [ ] `app/data/flow-dictionary.csv` is present with import steps in the README.
- [ ] All automated tests pass.
- [ ] Commit history shows the work was done during the hackathon.

## 3. Root README outline

1. One-line description and the problem in two sentences.
2. Start: the single command and the address to open.
3. Try it: the example sentence to dictate or type.
4. Using Wispr Flow: select Hinglish, Hindi or English in Flow; focus the field; dictate. Import the dictionary file for brand names.
5. Modes: a table of what works with no keys and what each optional key adds.
6. Safety design: relay only, human confirmation, fixed sentences, no personal data.
7. Known limits: speaking order, input vocabulary, device voice coverage, review status of each language, unverified drug list.
8. Tests: how to run them.

## 4. Demo video script (3 minutes or less)

| Time | Shown | Said |
|---|---|---|
| 0:00 to 0:20 | Title, then two figures on screen | Medicine instructions are given once, in about 20 seconds. In one rural study about one in four patients left without knowing the dosage |
| 0:20 to 0:50 | Doctor screen; Flow typing as the doctor tells the patient three medicines in Hinglish | The doctor says it once, to the patient. Wispr Flow writes the card from the same words |
| 0:50 to 1:15 | Review screen; one amber flag fixed; one "not used" phrase visible | The app shows exactly what it understood and what it did not |
| 1:15 to 1:45 | Bengali chosen; each Bengali line shown with English beside it; Confirm; device speaks | The doctor can check a language they do not read. Nothing reaches the patient until the doctor confirms |
| 1:45 to 2:25 | Second phone scans the code; play one medicine; self-check answered wrong; replay | No app, no login, no phone number. The patient can listen again at home and check themselves |
| 2:25 to 2:35 | Doctor view | The next doctor sees the medicines with generic names |
| 2:35 to 2:48 | Family mode: the two confirm buttons; the amber "from memory" card | If the doctor does not use it, the family can. The card always says where it came from |
| 2:48 to 3:00 | Three short lines of text | It only relays what was said. A human confirms every card. Patient sentences are fixed and reviewed, never written by a model |

Recording notes:

- Record in a quiet room. Keep a typed run as a backup take.
- Use the hosted link so that the second phone can scan the code.
- Show Flow's own indicator on screen while dictating.
- Keep the cursor and taps visible.

## 5. Pitch deck: required words

Write these as text on the slides. Figures come from `../reports/BolParchi solution design.md`, which cites the research notes.

### 5.1 Problem and solution

- Who has the problem: patients who cannot follow a written prescription, the elderly on several medicines, and migrants treated outside their language.
- Evidence: about one in four patients in a rural Puducherry study did not know the dosage on leaving; only 40% of literate Kolkata patients understood frequency; in a Mumbai study only 16% got any medicine information from the doctor.
- Solution: the doctor tells the patient the medicines once; Wispr Flow writes the card from the same words; the doctor confirms; the patient gets a spoken, numbered, picture-backed card in their language from one QR code.
- Second way in: a family member repeats the medicines back to the doctor or chemist and makes the same card. The card always states where it came from.
- Why voice: the doctor is already speaking to the patient, so entry costs almost nothing extra; listening is the one channel every patient has.
- Why not the chemist: the first design targeted chemists. It was dropped after an audit: no payment, about 20 seconds per customer, and a record that could be used against them. Say this in the deck; it shows the idea was tested against how people behave.

### 5.2 Who it is for and how many

- Speakers: private GPs and small clinics first, where a consultation runs 6 to 13 minutes. Clinic software vendors report 14,000 to 90,000 doctors already using digital prescription tools (vendor figures), which shows doctors adopt tools that fit the consultation.
- Second speakers: family caregivers with a smartphone.
- Later: clinic staff at NGO and migrant clinics, and Community Health Officers.
- Listeners: the elderly on several medicines, low-literate patients, and migrants. Tamil Nadu alone has over 12 lakh registered migrant workers.
- Not targeted: government outpatient departments, where a doctor has about 2 minutes per patient.
- State plainly that no source gives a count of private clinic doctors or a national count of patients who misunderstand instructions. Size the slide by patients, using the sourced figures below.

**Sourced figures for this slide (searched 28 Nov 2026; search summaries, not full documents; open each link before use)**

| Figure | Value | Source | Caution |
|---|---|---|---|
| Share of treated ailments handled by private doctors and clinics | About 43% (41% rural, 44% urban) | National Sample Survey 75th round, 2017-18. [Ministry summary](https://mospi.gov.in/sites/default/files/announcements/Summary%20Analysis_Report_586_Health.pdf), [PIB release](https://pib.gov.in/PressReleasePage.aspx?PRID=1593246) | Data is from 2017-18. A later round reportedly shows a similar share |
| Share handled by private hospitals | About 23% (21% rural, 27% urban) | Same | Together with clinics, about two-thirds of treated ailments are in private care |
| People aged 60 and above | 149 million in 2022, about 10.5% of the population; projected 347 million by 2050 | [India Ageing Report 2023, UNFPA and IIPS](https://india.unfpa.org/sites/default/files/pub-pdf/iar_2023_rgb_web.pdf) | |
| Registered allopathic doctors | 13,88,185 | Rajya Sabha reply, December 2025, as reported by [Medical Dialogues](https://medicaldialogues.in/news/health/doctors/indias-doctor-population-ratio-1811-govt-tells-parliament-159970) | Counts all registered doctors, public and private, active or not. The government itself assumes 80% are available. State-council mismatches have been [reported](https://medicaldialogues.in/news/health/doctors/data-disaster-nmc-doctor-count-under-fire-after-massive-discrepancies-revealed-156739). A newer figure of 15,35,155 (July 2026) was found in one partisan outlet only; do not use it |

Wording that the evidence supports: "Private doctors and clinics handle about 43% of treated ailments in India. India has about 15 crore people over 60." Wording it does not support: any number of private clinic doctors, or any number of patients harmed.

### 5.3 What it depends on

| Dependency | If it gets costly or stops |
|---|---|
| Wispr Flow for dictation | Typing and the browser's own speech recognition still work |
| A small language model for reading the text | The built-in rule-based reader takes over |
| Hosted Indian-language voices | The phone's own voices take over |
| Hosting | One container; moves to any host |

- Cost with hosted services is about Rs 2 to 4 per card, mostly speech, and falls as repeated sentences are reused.
- No patient-facing sentence depends on any model.

### 5.4 Launch plan

- First users: three to five private clinic doctors near the team, reached in person, plus the team's own families using family mode.
- First measurements: seconds per card; self-check scores on dose, frequency, duration and special instructions; replays and shares; share of family cards that are confirmed.
- Reason for a doctor to adopt: patients who follow the treatment come back and recommend the clinic; fewer return visits and calls caused by confusion. Patients never pay.
- Next: charitable and migrant clinics, then partnership with clinic software vendors, who already reach doctors and lack a spoken patient card.
- Funding path: clinic subscription at a small fee, health missions, corporate social responsibility funds, NGOs.
- Growth rule: a new language is added only after a native speaker reviews its sentences.
- Unproven: doctor willingness, whether families will repeat back to a doctor, payer economics, comprehension gain.

### 5.5 Claims to avoid

- No claim of reduced harm, hospitalisation or antibiotic resistance.
- No "patients have no medical history" or "doctors start from zero".
- No claim that the tool is tested with real patients, unless it has been.
- No claim of ABHA integration.

## 6. Live link (optional)

- Host the same container anywhere that gives a public HTTPS address.
- Set `PUBLIC_BASE_URL` to that address so that QR codes point to it.
- Keep it running until at least 2 Dec, the shortlist date.
- Check that speech plays on a phone over HTTPS; browsers restrict some speech features on insecure pages.

## 7. Final hour before submitting

- [ ] Fresh clone, clean start, core flow completed.
- [ ] Video link opens in a private browser window.
- [ ] Deck PDF opens and its text can be selected (not images of text).
- [ ] Live link opens on mobile data, not only on the home network.
- [ ] Team lead submits. There is no second submission.
