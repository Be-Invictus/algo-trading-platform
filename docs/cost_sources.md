# Cost sources — Schedule A (standardized, primary)

_Provenance for `config/costs/standardized.yaml` (PLANNING §6.1, D13, D31). Status: **frozen** (C3, approved by the
student on 2026-11-14; values and labels as listed below, unchanged by the freeze). Schedule B (historical) is
Should-have and not started._

**Verification status (2026-11-14):** C2 approved — the student accepted `verified_by: claude_code_webfetch` for the
two Zerodha items (brokerage, DP charge), based on the official Zerodha charges page fetched that day. C1 is
**closed with recorded limitations** (next paragraph). **C3 approved (2026-11-14): Schedule A frozen** as it stood —
brokerage and DP charge `primary_verified` (C2), NSE transaction charge `primary_verified` with its later-circular and
GST/IPFT caveats, STT, stamp duty, SEBI fee and GST `secondary_only`, slippage 10 bps per side `modelling_assumption`.
Any later change needs the student's explicit approval and a dated amendment (CLAUDE.md).

**C1 closed (2026-11-14, student decision, option a).** Official NSE sources for STT (circular FATAX73524; NSE levies
page), stamp duty (NSE stamp-duty page), the SEBI fee and GST (NSE levies page) could not be opened by the student or
by Claude Code on 2026-11-14 (NSE site unreachable from both). These four components remain `secondary_only` and are
reported as limitations in every results table (§6.1). The NSE circular listing could not be checked; whether a
circular later than NSE/FA/73061 revised cash-market charges before 2026-11-14 is **not verified**. No value was
changed. Alternative official issuers (SEBI, CBIC) were not used.

Segment: NSE equity delivery, retail individual. Reference broker: **Zerodha** — brokerage and the DP charge are
reference-broker assumptions, not universal. Universal charges (STT, stamp duty, exchange transaction charge, SEBI
fee, GST) are taken from official NSE / government sources where they could be checked (D31).

## Current values and labels

| Component | Value | Sides | Label | Evidence (checked 2026-11-14) |
|---|---|---|---|---|
| Brokerage | ₹0 (0% of turnover) | buy, sell | `primary_verified` (claude_code_webfetch; **verifier accepted by the student 2026-11-14, C2**) | [Zerodha charges](https://zerodha.com/charges): "Zero Brokerage" for equity delivery (retail individual), fetched by Claude Code on 2026-11-14. Zerodha is the designated primary source for this broker item (D31). |
| STT | 0.1% of turnover | buy, sell | `secondary_only` | Zerodha charges page "0.1% on buy & sell"; search results summarising the NSE STT circular of 31 Mar 2026 (delivery purchase and sale 0.1%, unchanged). NSE original not opened (server timed out for automated access). |
| Stamp duty | 0.015% of turnover | buy | `secondary_only` | Zerodha charges page "0.015% or ₹1500 / crore on buy side"; uniform stamp duty under the Indian Stamp Act amendments (Finance Act 2019), effective 1 Jul 2020. |
| NSE transaction charge | 0.00307% of turnover (₹307.00 per crore, each side) | buy, sell | `primary_verified` (student) | **NSE circular NSE/FA/73061** (Circular Ref. No. 1, Finance & Accounts), dated 27 Feb 2026, "Revision in Transaction Charges", effective 1 Mar 2026; opened by the student on 2026-11-14 (<https://nsearchives.nseindia.com/content/circulars/FA73061.pdf>; Claude Code could not fetch it). Cash Market: **transaction charge ₹306.99 per crore** of traded value, each side; **NSE IPFT contribution ₹0.01 per crore**, each side; **total ₹307.00 per crore**, each side. Schedule A records the **combined total** (306.99 + 0.01 = 307.00 → 0.0000307; student decision N1, option A), so IPFT is included in this component and is not a separate component. GST is computed on the combined figure; **whether GST applies to the IPFT contribution is not established** (maximum effect 18% × ₹0.01 = ₹0.0018 per crore per side). **Not verified:** that no later NSE circular revised cash-market charges before 2026-11-14 (NSE's circular list not checked; N3). The 0.00297% (1 Oct 2024) figure is superseded and kept for comparison only. |
| SEBI turnover fee | ₹10 per crore | buy, sell | `secondary_only` | Zerodha charges page "₹10 / crore". |
| GST | 18% of (brokerage + exchange charge + SEBI fee) | buy, sell | `secondary_only` | Zerodha charges page "18% on (brokerage + SEBI charges + transaction charges)". STT and stamp duty are not in the base; the DP charge is GST-inclusive. |
| DP charge | ₹15.34 per scrip per sell day (GST-inclusive) | sell | `primary_verified` (claude_code_webfetch; **verifier accepted by the student 2026-11-14, C2**) | [Zerodha charges](https://zerodha.com/charges): "₹15.34 per scrip (₹3.5 CDSL fee + ₹9.5 Zerodha fee + ₹2.34 GST)", charged when stocks are sold, irrespective of quantity; fetched by Claude Code on 2026-11-14. |
| Slippage | 10 bps per side | buy, sell | `modelling_assumption` | Approved by the student on 2026-11-14. Not measured; bracketed by the 0× and 2× sensitivity runs; reported separately from charges. |

**Comparison values recorded but not used:** NSE transaction charge 0.00297% (broker bulletins on the 1 Oct 2024
revision; PLANNING §6.1). Older third-party DP figures (₹13 + GST, ₹13.5 + GST) are out of date.

## Student verification checklist (D49 Q4)

A rate becomes `primary_verified` with `verified_by: student` only after the student has opened the official document
and confirmed the value. Record the URL, the circular / notification number and the verification date.

| Component | Official document to open | What to confirm |
|---|---|---|
| NSE transaction charge | NSE circular FA/73061 — <https://nsearchives.nseindia.com/content/circulars/FA73061.pdf> (and any later NSE circular revising cash-market charges) | **Done 2026-11-14 (FA/73061 verified by the student).** Still open: NSE circular list (Finance & Accounts) checked for any later cash-market revision before the freeze date |
| STT | NSE circular on STT rates (31 Mar 2026) — <https://nsearchives.nseindia.com/content/circulars/FATAX73524.pdf>; NSE investor page <https://www.nseindia.com/static/invest/first-time-investor-sebi-turnover-fees-stt-other-levies> | Delivery: purchase 0.1% (purchaser), sale 0.1% (seller) |
| Stamp duty | NSE investor page <https://www.nseindia.com/invest/first-time-investor-stamp-duty-charges-taxes> | Delivery: 0.015% on the buy side |
| SEBI fee | NSE investor page (levies) above | ₹10 per crore of turnover |
| GST | NSE investor page (levies) above | 18%, and that it applies to brokerage + exchange transaction charge + SEBI fee |

If a document cannot be found within the time box, the rate stays `secondary_only` and is reported as a limitation in
every results table (§6.1). No rate is invented.

Search results used to locate the documents (secondary): [Zerodha bulletin, 1 Oct 2024 revision](https://zerodha.com/marketintel/bulletin/391488/revision-in-transactions-charges-from-1st-october-2024),
[Zerodha support on IPFT](https://support.zerodha.com/category/account-opening/resident-individual/ri-charges/articles/why-am-i-being-charged-higher-transaction-charges),
[Business Standard, NSE IPFT change (2023)](https://www.business-standard.com/article/markets/nse-rolls-back-hike-in-transaction-charges-increases-contribution-to-ipft-123032400963_1.html),
[Zerodha bulletin, uniform stamp duty (1 Jul 2020)](https://zerodha.com/marketintel/bulletin/259741/uniform-stamp-duty-applicable-from-july-1-2020).
