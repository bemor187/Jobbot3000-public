# Compliance checklist

The release checklist for Jobbot3000, built from the launch compliance review of 2026-12-14 (an AI research checklist, **not legal advice**). Check every release against it. `python3 tools/compliance_check.py` checks the code items automatically, and the test suite runs it on every pull request (`engine/tests/test_compliance_check.py`).

Status: **done**, **open** (still to do), **owner** (a step only the owner can take), **lawyer** (needs a licensed attorney), **n/a**.

## Launch scope (owner decision, recommended by the review)

| Item | Status |
| --- | --- |
| US residents only, 18 and over | done in code and templates; owner to confirm |
| No newsletter at launch | done (nothing sends marketing email) |
| Free and "You apply" only; "We apply" held until a lawyer clears it | done: shown as not yet available, checkout refuses it unless `JOBBOT_WE_APPLY_OPEN=1` (#177) |

## Before the first real charge

| Item | Rule | Status |
| --- | --- | --- |
| Online cancel through Stripe's Customer Portal | California auto-renewal law, ROSCA | done: Manage or cancel plan (#170); owner turns on the portal in Stripe (ops/PAYMENTS.md) |
| Renewal terms and an unticked consent box beside Pay | California auto-renewal law, ROSCA | done (#170) |
| Receipt email with price, renewal terms and how to cancel; renewal reminder; price-change notice 7 to 30 days ahead | California auto-renewal law | owner: Stripe customer emails (ops/PAYMENTS.md) and a notice before any price change |
| Sign-up box: 18 or older, agrees to Terms and Privacy, saved with date and versions | FTC COPPA plan, contract basics | done (#171) |
| Footer links to Terms, Privacy and Licenses on every page | Stripe and card-network site rules | done (#168, #175); Contact and Accessibility links open |
| Contact email plus a second contact method on the site | Stripe site rules | owner: fill the placeholders in the templates |
| Refund and cancellation policy published | Stripe site rules | open: in the terms template; publish once a lawyer has reviewed it |
| Sensitive answers (citizenship, work authorization, veteran, EEO) optional, consent, never sold | Texas TDPSA, CCPA when it applies | done (#172) |
| Unused `sms_consent` field removed | TCPA | done (#172) |
| Marketing true for hosted users ("never sent to an outside AI company") | FTC Operation AI Comply | done (#173); banned phrases checked automatically |
| Never promise interviews or "beating" an ATS | FTC | checked automatically |
| "Built with Llama" and third-party notices | Llama 3.1 license, open-source licenses | done (#175) |
| LICENSE in this repository | | done (#175) |
| Terms and privacy: 18+, US only, cancel online, Section 8 matches manual apply, We apply authorization clause, Florida law | | done as stand-in templates (#174); **lawyer** for final wording |
| Payment records kept for tax when an account is deleted | tax law | open: owner decision with an accountant, then a code change (privacy template flags it) |
| One-page breach response plan (30-day notice, Attorney General if 500+ Floridians) | Fla. Stat. 501.171 | open (owner) |
| Accessibility: automated WCAG 2.2 AA scan, keyboard-only pass, accessibility contact | DOJ ADA guidance | open |
| Fictitious name "Jobbot3000" on Sunbiz, or an LLC | Florida | owner |
| Sales tax with a Florida server; other states' thresholds | Florida DOR | owner, **accountant** |
| California and New York job-seeker fee laws for the paid plans | Cal. Civ. Code 1812.501, NY employment agency law | **lawyer** |
| Switch Stripe to live mode | | owner, only after everything above; the code refuses live keys until then |

## Before "We apply" opens

| Item | Status |
| --- | --- |
| Written customer authorization to apply in their name | **lawyer**: clause drafted in the terms template, section 5 |
| Rule that the customer owns every job-site account and ticks every certification | **lawyer** |
| Read LinkedIn's and Indeed's terms on account sharing | owner |
| Then set `JOBBOT_WE_APPLY_OPEN=1` | owner |

## Before any newsletter

| Item | Status |
| --- | --- |
| Sending domain with SPF, DKIM and DMARC through an email service | owner |
| Unsubscribe link and one-click unsubscribe header; opt-outs honored within 10 business days | open (no marketing email exists) |
| Postal address in the email footer | owner |

## Keeping it current

- **Automatic:** `tools/compliance_check.py` runs in the test suite. It fails when a required piece disappears (footer links, sign-up agreement, renewal consent, cancel button, We apply hold, live-key refusal, template wording), when a banned claim appears in user-facing text, or when a new profile field looks sensitive (race, gender, birth date and so on) without consent handling.
- **On these changes, re-read this file before merging:** a new data field, any email that isn't a receipt or confirmation, a new plan or price, any feature where a person acts for a customer, any launch outside the US.
- **Monthly:** re-read this checklist and the official pages listed in the review (FTC business guidance, California auto-renewal law, Stripe's checklist, Fla. Stat. 501.171, the Llama license). Rules that moved in 2025 and 2026 (the FTC subscription rule, Colorado's AI law, EU AI Act dates) are the ones to watch.
