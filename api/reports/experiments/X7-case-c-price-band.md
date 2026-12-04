# X7 · Case C — is 149 €/mo + 490 € setup inside the band a small hotel already pays?

| | |
| :--- | :--- |
| **Serves** | `reports/MONETIZATION_OPTIONS.md` (project `codx-junior-it`) · case **C** ★, and decision **ODR4** (default 149 €/mo + 490 € setup, due 22 Dec 2026) |
| **Date** | 2026-12-03 |
| **Shift** | MoneyScout #1 |
| **Status** | **Thin evidence — 1 usable price point, 4 `not found`.** Do not decide ODR4 on this file. |

---

## Question

Does the default price of case C — **149 €/mo + 490 € setup for one boring tourism job** — sit inside
the band a small hotel / DMC / travel SME already pays monthly for one comparable infrastructure job
(rate-parity / price-drift alarm, connection-health monitor, content or review automation)?

Second question, cheaper to answer: **is the 490 € setup fee itself defensible**, or is it the part of
the price that has no market reference at all?

## Method

Desk research only. No contact, no registration, no spend.

**Search queries attempted** (`web_search`, DuckDuckGo backend):

1. `rate parity monitoring tool pricing per hotel per month hotel rate shopping software price`
2. `AI review response tool hotel pricing per month per property OTA reviews software`
3. `paritybooster pricing hotel rate parity`
4. `hotel rate parity tool subscription cost per month small hotel`
5. `rate parity hotel` (sanity check of the search backend)

**Direct page fetches attempted** (`fetch_webpage`), chosen because they are the vendors that
publish a list price for the job:

| Target | Why |
| :--- | :--- |
| `roompricegenie.com/pricing/` | closest comparable: automated pricing product sold per room to small hotels |
| `littlehotelier.com/pricing/` | PMS + channel manager for small properties, publishes plans |
| `hotelrunner.com/en/pricing/` | PMS / channel manager / review centre for small hotels |
| `beds24.com/en/pricing` | same job family, explicitly advertises a low "from" price |
| `paritybooster.com/pricing` | rate-parity monitoring, the exact job named in case C |
| plus Google and DuckDuckGo HTML endpoints | search fallback when `web_search` returned nothing |

**Method failure to report.** `web_search` answered every query with only a bare count
("Found 8 results") and **no snippets or URLs** — zero usable search evidence this shift. The
engine-level fallbacks were equally unusable: Google served a consent interstitial, DuckDuckGo HTML
served a bot captcha, Mojeek returned HTTP 403, Bing ignored the query and returned unrelated
Chinese-language pages. All findings below come from direct page reads, not from search.

## Findings

| Source (URL) | What it says | Confidence |
| :--- | :--- | :--- |
| `https://beds24.com/en/pricing` | "Scalable monthly fee — regardless of how many bookings you receive **from €17.90 per month**… no contract, no minimum term, **no set-up fees**." Scope advertised: channel manager + property management + online booking system for small/vacation properties. | **High** — vendor price page read directly, figure in plain text. |
| `https://roompricegenie.com/pricing/` | A per-property price exists, but the amount is rendered by an interactive room-count selector ("How many rooms does your property have? < 20 … 51+"). **No number readable from the static page.** | Medium — right source, number **not found**. |
| `https://hotelrunner.com/en/pricing/` | Page reached; content dominated by navigation and truncated before any price block. **No number extracted.** | Low — reached, not read to the prices. |
| `https://www.littlehotelier.com/pricing/` | **HTTP 403 Forbidden** to the fetch agent (bot protection). | High that it is blocked; price **not found**. |
| `https://paritybooster.com/pricing` | **DNS resolution failure** — host did not resolve from this environment. | — price **not found**, domain must be verified by hand. |
| `reports/MONETIZATION_OPTIONS.md` §4 case C, §11 ODR4 | Our own default: 149 €/mo + 490 € setup, range 99–299 €; verdict "the wedge"; ten customers ≈ 1.5 k€/mo. | High (internal document). |
| `reports/MONETIZATION_OPTIONS.md` §10 X3 | "List what the last 3 conversations actually paid for" — willingness to pay for the specific job is **not** in this repository. | High that the datum does not exist yet. |

## Numbers

| Datum | Value | Note |
| :--- | ---: | :--- |
| Lowest published monthly fee, small-property channel manager + PMS + booking engine (Beds24) | **17.90 €/mo** | Vendor list price, no setup fee, no contract. |
| Our monthly default (case C / ODR4) | **149 €/mo** | From the doc. |
| Ratio monthly vs that floor | **≈ 8.3×** | **Estimate** — arithmetic on the two numbers above (149 ÷ 17.90), not a market measurement. |
| Setup fee, Beds24 | **0 €** | "no set-up fees". |
| Our setup fee (ODR4) | **490 €** | From the doc. Market reference for a setup fee: **not found**. |
| List price of the exact job (rate-parity / price-drift, connection-health, review automation) | **not found** | What would find it: the gated pages above read in a **real browser** (JS rendered, bot protection passed), plus the vendors' "talk to sales" pages where price-on-request is itself the answer (enterprise band). |
| What an SME currently pays for this job (willingness to pay) | **not found** | What would find it: X2/X3 — 10 named SMEs and 3 prior conversations. Requires **external contact** → CEO task, not a desk task. |
| Founder minutes per job at 149 €/mo | **not found** | Not measurable before a customer; the doc's own guard is "≤ 2 founder hours per 1 k€". |

## So what

One real, checkable price point shows the **floor of hotel software is ~18 €/mo with no setup fee**.
That does not kill 149 €/mo — a different job can be worth eight times more, and a channel manager is
sold at a loss to capture bookings — but it does mean case C cannot be sold or defended as *"a tool
for hotels"*: at 149 €/mo + 490 € the buyer compares us with his channel manager and sees 8×. The
price only holds if the offer is framed as **a job delivered** (labour replaced, revenue recovered,
errors prevented), where the comparison is a salary or a lost booking, not a subscription. The weaker
half of ODR4 is the **490 € setup**: the only comparable I could read charges nothing to start, and I
found **no** market reference for a setup fee at all. On this evidence the monthly price is *plausible
but unproven* and the setup fee is *unsupported*; with 4 of 6 comparables unreadable there is not
enough here to raise the price, and not enough to kill the case either. Confidence: **low**.

## Next action

**One browser pass, 30 minutes, owner: analyst (browser profile), then re-run this card.**
Open `roompricegenie.com/pricing/` (set rooms < 20), `littlehotelier.com/pricing/`,
`hotelrunner.com/en/pricing/` and the rate-parity vendor pages verified by hand (Parity Booster,
RoomCloud, Lighthouse/OTA Insight) in the shared Chromium session and record the **published euro
amount per property per month and whether a setup fee exists**. Acceptance: ≥ 3 real numbers, or a
documented "price on request" per vendor with the sales-contact path named.
That is the only missing input for ODR4; the willingness-to-pay input is X2/X3 and belongs to the CEO
(it needs external contact, which this desk may not do).
