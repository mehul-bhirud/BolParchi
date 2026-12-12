# 11. From prototype to product: upgrade plan (28–30 Nov 2026)

> Note (12 Dec): reminders and photo reading, listed below as not doing, were later adopted in the phone app. See `docs/DECISIONS.md` D19 to D21 and `docs/superpowers/specs/2026-12-12-agentic-voice-app-design.md`. The web card plan below is unchanged.

Evidence: `research_notes/Prescription voice solution research/09_hosted_tts_build_details.md` and `10_product_upgrade_research.md`.

**Time really available:** one build day (29 Nov). 30 Nov is for real-phone tests, the video, the deck PDF and the single submission. Features freeze at the end of 29 Nov.

**Safety net:** tag the current commit `v1-submittable` before starting. After each item below: tests, layout checker, commit, deploy. If anything breaks late, submit the tag.

## What stops it being a product today

| Gap | Why it matters | Evidence |
|---|---|---|
| Voice depends on the phone | Many phones and most desktops have no Marathi or Bengali voice, so the core promise fails silently | Our checks; doc 10 §2 |
| The card is anonymous | Patients trust what their doctor recommends | 34.3% cite the doctor's recommendation as the adoption driver (2026 survey, doc 10 §5) |
| Refills mean re-dictating | Chronic patients get the same medicines every month | Product brief |
| Sharing is a bare link | Families forward on WhatsApp | doc 10 §1 |
| Reader expects a taught order | Flow writes free speech, turns spoken numbers into digits, removes fillers | doc 10 §3 |

## Tier 1: build on 29 Nov, in this order

| # | Upgrade | Rules it must keep | Effort |
|---|---|---|---|
| 1 | **Hosted Indian voices** (Sarvam Bulbul v3, MP3) | Audio endpoint takes only a card id and medicine number, rebuilds lines from the stored card, never accepts text; rate-limited; each line cached separately by hash of language, voice, pace and text; no key = behaves exactly as today; tests use a fake client; `/api/config` reports `hosted_tts` true only with a key; reverses DECISIONS D1 | 3 h |
| 2 | **Clinic label** | Display-only label on cards made in doctor mode ("Entered on this clinic's device: …"), from a one-time setting on that device; never in family mode; same name-charset check; never part of any spoken or patient sentence pattern | 1 h |
| 3 | **Same medicines again** | Doctor opens a previous card by code or QR and edits a copy; confirm creates a new card; private cards cannot prefill (they hold no names) | 2 h |
| 4 | **WhatsApp link** | `wa.me` with neutral text and the card link, no medicine names; hidden on play-here-only cards; the audio file itself is never shared (Sarvam terms forbid standalone distribution of audio) | 1 h |

About 7 h. Each item test-first.

## Depends on real Flow dictation (manual test A2)

| # | Upgrade | Note |
|---|---|---|
| 5 | **Flow-proofing** | Tolerate what Flow actually writes. Built only from the user's real samples, not guesses. Also an in-app Flow setup tip (pick Hinglish; Auto Cleanup = None on desktop) |
| 6 | **Smart reader** (Claude Haiku 5.5, structured output) | Only if the rule reader fails on real dictation. Rules reader still runs; disagreements become flags; patient sentences stay fixed; needs an Anthropic key with billing |

## Only if everything above is done

| # | Upgrade | Rules |
|---|---|---|
| 7 | **Save to this phone** (offline replay) | Opt-in button with a Remove control; never for private cards; caches only that card's JSON and audio, never `/static`; worker served from a route scoped to `/c/` |
| 8 | Tamil, Telugu, Kannada, Gujarati | Drafts labelled "not yet reviewed" |

## Decision for the user

- **Always-on live link:** Render Starter plan, about $7 for the month, so judges never wait a minute for a cold start. Pinging the free tier awake is discouraged by Render staff, so we will not do that.

## Not doing, and why

- Reminders: Indian trials of automated reminders showed no effect.
- Accounts and logins: friction and personal data for no gain in a pilot.
- ABHA: needs certification stages that take weeks.
- Sharing MP3 files: against the voice provider's terms.

## Risks

- Sarvam pronunciation of brand names and "mg" is untested: listen to 10 cards per language before recording. A pronunciation dictionary exists if needed.
- The free Render Postgres expires 30 days after creation (about 28 Dec 2026), after the finale.
- After shipping: update the "What is built today" slide, README and `docs/02` §8.2 to match what actually shipped.
