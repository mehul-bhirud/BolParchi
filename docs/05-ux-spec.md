# 05. UX specification

Two front ends: the **speaker app** (`/`) and the **patient page** (`/c/{id}`). Both are mobile-first, single column, usable at 360 px width and on a clinic desktop PC.

## 1. Principles

| Principle | Rule |
|---|---|
| Speaker has 30 to 40 seconds | Three screens, one primary button each, no menus, no settings |
| Listener may not read | Every patient action is an icon with a spoken result. Text is secondary |
| Listener may have low vision | Minimum touch target 56 px; body text 18 px or larger; contrast ratio at least 7:1 for text and icons |
| Low-end phones, slow networks | No web fonts, no images other than inline SVG, no animation beyond a play-state change |
| Nothing hidden | The original dictated words are always visible to the speaker and to the doctor view |
| Calm | No red for ordinary gaps; amber for "needs your attention"; red only for failure to save |

Colours, exact spacing and typography are the builder's choice within these rules. Use system fonts so that Devanagari and Bengali render with the device's own fonts.

## 2. Speaker app

Speaker-facing text is in plain English with a Hindi line beneath the main prompts. The speaker is literate. The speaker is a doctor (main case) or a family caregiver.

### S0. Who is speaking (first visit on a device only)

| Element | Detail |
|---|---|
| Two large buttons | "I am the doctor / clinic" and "I am family" |
| Behaviour | The choice is remembered on the device and can be changed from a small link on S1. It sets the wording on S1 and the confirm buttons on S2. It stores nothing else |

### S1. Dictate

| Element | Detail |
|---|---|
| Title | "BolParchi" and one line. Doctor: "Tell the patient the medicines. Say it once; this writes the card." Family: "Repeat the medicines back to the doctor or chemist. They only need to listen." |
| Family helper line | Family mode only, small text: a polite line to say, "Doctor sahab, ek baar dohra deta hoon, sahi hai na?" |
| Text field | Large `textarea`, focused on load, at least 5 lines tall. Placeholder: `Pan 40 ek goli subah khali pet 5 din.` |
| Speaking-order hint | One line above the field: "Name and strength → how much → when → food → days". Hindi beneath: "नाम → कितनी → कब → खाने से पहले या बाद → कितने दिन" |
| Privacy hint | Small line: "Do not say the patient's name." |
| Microphone button | Shown only when the browser supports speech recognition. Label "Use browser mic". Flow users do not need it |
| Primary button | "Make card". Disabled while the field is empty |
| Mode note | Small footer text listing any keyed feature that is off: "Smart reading: key not set. Hosted voices: key not set." |

Behaviour:

- Do not alter the field's contents while the speaker or Flow is typing.
- Keyboard shortcut on desktop: Ctrl+Enter triggers "Make card".
- Start the seconds-to-confirm timer at the first input event.

### S2. Review

| Element | Detail |
|---|---|
| Original text | Shown at the top in a quiet box, labelled "You said". Words in the unused list are underlined in amber |
| Unused list | If any: "Not used: …" with each run as a chip. Tapping a chip offers "Ignore" |
| Rows | One card per medicine, numbered 1, 2, 3 in a large numeral |
| Row: name | Brand as heard. Beneath it the generic name when matched. "Spelled as heard" tag when unmatched. A chooser when ambiguous |
| Row: amount | Stepper with 0.5 steps and a unit picker. A unit filled from the drug list carries a small "from list" tag until the speaker touches it |
| Row: times | Four toggle buttons with the same icons as the patient page: sun, noon, sunset, moon |
| Row: food | Four-way picker: empty stomach, before, after, with; plus none |
| Row: duration | Number field for days, and a "continue" toggle |
| Row: as needed | Toggle, reason picker, daily limit |
| Row: special | Tag "Special schedule: patient will be told to ask their doctor or chemist" |
| Flags | An amber outline and a short label on the field, for example "Days not said". Each blocking flag offers two actions: fill the field, or tap "Not said" |
| Add or remove | "Add medicine" at the bottom; a remove control on each row |
| Re-dictate | "Speak again" returns to S1 with the text kept |
| Language picker | Row of buttons in native script: हिन्दी, मराठी, English, বাংলা. Bengali carries a small "unreviewed" tag |
| Patient-language check | Appears once a language is chosen and no blocking flag remains. Lists the opening line and every medicine's lines exactly as the patient will hear them, each with its English equivalent beside it in smaller type. Heading: "The patient will hear this". Refreshes after any edit. When the language is English, show one column |
| Two switches | Above the confirm buttons, both off by default. "Private card: leave medicine names out" with the hint "For medicines the patient may not want others to see. The patient matches by the number on the strip." And "Play here only: no link, no QR code". Turning on Private refreshes the patient-language check so the speaker sees the nameless lines |
| Primary button, doctor | "Confirm and speak". Disabled until no blocking flag remains and a language is chosen |
| Primary buttons, family | Two buttons in place of one: "Doctor or chemist heard this and said yes" and "I wrote this from memory". Same disabling rule. The second is styled as the lesser choice |

Behaviour:

- Every change by the speaker increments the edit counter.
- Editing a field clears its flag.
- "Not said" clears the flag and records the field name in `not_said`.

### S3. Hand-off

| Element | Detail |
|---|---|
| Play button | Large. Reads the whole card in the chosen language. Starts automatically once after Confirm if the browser allows; otherwise waits for a tap |
| Card preview | The same numbered medicine cards the patient will see |
| QR code | At least 240 px square, with quiet zone, on a white background |
| Short code | Six digits in large type with the line "or open: `<host>/k/<code>`" |
| Open patient page | Button that opens `/c/{id}` in a new tab. Needed when the app runs on a local machine where a phone cannot reach the QR address |
| Print slip | Button that opens `/c/{id}/print` and the browser's print dialog. Shown for every card |
| Number reminder | One line: "Write 1, 2, 3 on the strips to match the card." Emphasised for private cards, where the number is the only link between card and medicine |
| Play-only state | When "Play here only" was chosen: no QR code, no short code, no "Open patient page" button. Play and Print remain |
| Next patient | Button returning to an empty S1 |

## 3. Patient page

All text in the card's language. Layout top to bottom.

### P1. Card

| Element | Detail |
|---|---|
| Source line | The card's opening line as text at the very top. For an unconfirmed family card it sits in an amber band with a caution icon |
| Play-all button | Full-width, at the top, at least 72 px tall, play icon. Becomes a stop icon while speaking. Speaks the opening line first |
| Medicine cards | One per medicine, in order |
| Card: number | Very large numeral in a filled circle, matching the number written on the strip |
| Card: name | Brand name, large. Generic name smaller beneath |
| Card: play | A play button for this medicine alone |
| Card: day strip | Four fixed positions: sun (morning), high sun (afternoon), setting sun (evening), moon (night). Active positions are filled and show the amount as dots or a numeral; inactive positions are faint outlines. Positions never move |
| Card: food icon | Plate icon with a marker for before, after, with, or empty plate for empty stomach. Omitted when not said |
| Card: duration | Calendar icon with the number of days, or a loop icon for continue |
| Card: as needed | Hand icon with the reason phrase; day strip hidden |
| Card: special | Question-mark icon with the fixed "ask your doctor or chemist" line; day strip hidden |
| Text lines | The assembled lines printed beneath the icons, for family members who read |
| Bottom actions | Three large icon buttons: Share, Check yourself, For doctor |

Behaviour:

- Speaking highlights the medicine card being read and scrolls it into view.
- Tapping any play button stops current speech before starting.
- Share uses the device's share sheet when available, else copies the link and says so.
- Record `play_all` and `play_item` events.

### P2. Check yourself

| Element | Detail |
|---|---|
| Question | Spoken aloud and shown: the self-check question for medicine `n`, with its large numeral |
| Answer icons | The four day-strip icons as large toggle buttons |
| Done | Large tick button |
| Feedback | Right: tick, the "right" line spoken, move to the next medicine. Wrong: the "wrong" line spoken, then that medicine is replayed, then the same question is asked once more |
| End | A plain summary of ticks; return to the card |

Behaviour:

- Skip medicines that are as-needed or special.
- Record one `check` event per first attempt with `correct` true or false.
- No scores are shown as numbers or grades. This is help, not a test.

### P3. For doctor

Always in English, plain text, compact.

| Element | Detail |
|---|---|
| Header | "Medicines as told on `<date>`", and the clinic name if configured and the card was entered at the clinic |
| Source | One of: "Entered at the clinic", "Entered by family, confirmed by read-back", "Entered by family from memory, not confirmed" |
| Table | Number, brand, generic, strength, amount and unit, times as M-A-E-N, food, duration |
| Original words | "Speaker said:" followed by the original dictated text |
| Notice | "This card relays what the patient was told. It is not a prescription." |
| Back | Return to the card |

### P4. Printed picture slip

For patients with no smartphone. It supports the spoken playback in the clinic; it does not replace it.

| Element | Detail |
|---|---|
| Size | One A5 or half-A4 page for up to six medicines; a second page beyond that |
| Ink | Black on white only. Day-strip positions differ by fill and dots, never by colour or grey shade |
| Per medicine | Very large number; name (left out on a private card); the four fixed day-strip positions with dots for doses; food icon; number of days or the continue icon |
| Text lines | The assembled lines in the patient's language beneath each medicine, at 14 pt or larger |
| Source line | The opening line at the top; the unconfirmed caution in a bordered box |
| Footer | QR code and 6-digit code, unless play-only; the date; the closing line |
| Not printed | Buttons, self-check, doctor view, any clinic name unless configured |

### Private card on the patient page

- No medicine or generic name anywhere. Each card shows its large number and schedule only.
- No "For doctor" button.
- Audio says "Medicine number one" and continues with the schedule.

## 4. States that must be designed

| State | Screen | What the user sees |
|---|---|---|
| Parsing | S1 | Button shows progress; field stays editable |
| Nothing recognised | S2 | Original text, everything in "Not used", and "Add medicine" |
| Save failed | S2 | Red banner: "Card not saved. Try again." No QR code |
| No voice installed | S3, P1 | Text and icons, with the "no voice" line from the templates |
| Card not found | Patient page | The "card not found" line in Hindi and English |
| Offline after load | P1 | Card stays readable; browser voices still work |

## 5. Accessibility

- All controls reachable by keyboard and labelled for screen readers in the page language.
- Set the `lang` attribute on the patient page and on each spoken-text block.
- Do not rely on colour alone: active day-strip positions differ by fill and by dots.
- Respect the reduced-motion setting.
- Never auto-play sound on the patient page; wait for a tap.
