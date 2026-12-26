# Zippto Night Owl: Are Late-Night Orders Making or Losing Money?

**Date:** December 2026 | **Scope:** 16 weeks (3 Aug – 22 Nov 2026), 4 cities

## Abstract

Eight weeks ago, Zippto rolled out midnight-to-4 AM delivery across Bengaluru, Mumbai, Gurugram, and Hyderabad and ran a randomised experiment waiving the delivery fee for half of all users. Finance worried that night orders were burning cash; Growth argued they were building a habit. After cleaning 340,249 raw order rows into 316,981 delivered orders, linking 10,005 refunds, and reconstructing unit economics with full fixed store costs, the data settles both sides clearly:

- **Night delivery loses Rs. 29.98 per order** before refunds (**Rs. 32.82** after refunds), burning roughly **Rs. 1.20 lakh per week** in negative contribution margin. No city reaches break-even volume yet.
- **Free night delivery lifted night orders by +14.85%** ($p = 1.66 \times 10^{-10}$), but the effect faded from **+31.9%** in weeks 1–2 to **+3.7%** in weeks 7–8 (essentially zero by week 8) and reduced total margin per assigned user by **Rs. 8.92** ($p = 0.0022$).
- **Recommendation:** Pause night delivery until volume or unit economics change, and stop free night delivery immediately.

---

## 1. Data Cleaning and Quality Audit (M1)

We resolved five major issues in `orders.csv` (340,249 raw rows):

1. **Mixed UTC and IST timestamps (102,224 rows):** `legacy_pos` rows used ISO-8601 UTC (`Z`), while `app` rows were naive IST. Adding 330 minutes to `legacy_pos` prevented **15,602 delivered orders** from flipping between night and day. Pre-launch delivered night orders dropped to exactly 0, and timestamp conflicts across the 1,547 cross-system duplicate pairs dropped to 0.
2. **Duplicate rows (3,702 removed):** Deduplicated on `order_id + is_refund_row` keeping first in file order (3,579 sale duplicates, 123 refund duplicates; 0 conflicts on GMV, status, store, customer, or converted timestamp).
3. **Test orders (900 removed):** Flagged identically by both `is_test` and the `test|dummy|qa` regex (0 linked refunds).
4. **City spelling variants (13 → 4 canonical cities):** Fixed 100,969 rows (`Bangalore`, `BLR`, `Bombay`, `Gurgaon`, `Hyd`, etc.) to `Bengaluru`, `Mumbai`, `Gurugram`, and `Hyderabad` with 0 store-city mismatches.
5. **Refunds as negative GMV rows (10,005 separated):** Raw refund IDs carried a `-R` suffix (e.g., `O0316629-R`). Stripping `-R` matched 10,005/10,005 refunds to delivered orders (0 orphans). All refunds are attributed back to the original order's city, hour, and launch period.

| Step | Rows removed | Rows remaining |
| --- | ---: | ---: |
| Raw rows (`orders.csv`) | 0 | 340,249 |
| - Duplicates | 3,702 | 336,547 |
| - Test orders (incl. refunds) | 900 | 335,647 |
| - Non-delivered sales (`CANCELLED`) | 8,661 | 326,986 |
| - Orphan refunds | 0 | 326,986 |
| - Refund rows (moved to `refunds_clean`) | 10,005 | 316,981 |
| **Clean delivered orders (Q1)** | — | **316,981** |

---

## 2. Unit Economics (M2)

Using Formula A from `cost_sheet.json` (`gross_margin_on_goods = 22%`, packaging `Rs. 7/order`, night store cost `Rs. 2,300/store/night` across 16 stores × 56 nights = `Rs. 2,060,800`, hourly rider cost `Rs. 58` at night):

- **Night (29,343 orders):** AOV `Rs. 475.08`, CM before store `Rs. 40.25/order`, fixed store cost `Rs. 70.23/order` → **`-Rs. 29.98/order`** pre-refund (`-Rs. 879,615` total) and **`-Rs. 32.82/order`** after refunds (`-Rs. 962,995` total; `2.72%` refund rate).
- **Day (144,383 orders):** AOV `Rs. 575.30`, CM **`+Rs. 88.03/order`** pre-refund (`+Rs. 12.71M` total) and **`+Rs. 85.74/order`** after refunds (`1.81%` refund rate).

> *Note:* The `notes` string inside `cost_sheet.json` implies `22% of (GMV - discount) + delivery fee`, which shifts margin by `+Rs. 8.46/order` at night and `+Rs. 9.15/order` during the day. Both definitions reach the exact same verdict: every city loses money at night, and Hyderabad is worst.

### By City (Night, Post-Launch)

| City | Night orders | CM/order (pre-ref) | CM/order (after ref) | Actual / store-night | Break-even / store-night |
| --- | ---: | ---: | ---: | ---: | ---: |
| Hyderabad | 5,061 | -Rs. 60.78 | -Rs. 63.31 | 22.6 | 56.1 |
| Gurugram | 5,239 | -Rs. 59.17 | -Rs. 62.01 | 23.4 | 58.7 |
| Mumbai | 8,973 | -Rs. 17.81 | -Rs. 20.74 | 40.1 | 58.1 |
| Bengaluru | 10,070 | -Rs. 10.15 | -Rs. 13.07 | 45.0 | 56.1 |
| **Overall** | **29,343** | **-Rs. 29.98** | **-Rs. 32.82** | **32.7** | **57.1** |

### Night Hour Bands
- `00-01`: 12,281 orders, **`-Rs. 1.44/order`** (almost break-even)
- `01-02`: 8,796 orders, **`-Rs. 18.90/order`**
- `02-03`: 5,303 orders, **`-Rs. 56.82/order`**
- `03-04`: 2,963 orders, **`-Rs. 133.10/order`**

![Night waterfall](figures/waterfall_night.png)

---

## 3. The 12 Business Questions (M3)

| Q | Answer | SQL |
| --- | --- | --- |
| Q1 | `316,981` | `sql/q01.sql` |
| Q2 | `#1 Bengaluru INR 32,123,771.74; #2 Mumbai INR 29,164,027.49; #3 Gurugram INR 17,017,372.66; #4 Hyderabad INR 16,815,852.52` | `sql/q02.sql` |
| Q3 | `16.89% (29,343 / 173,726)` | `sql/q03.sql` |
| Q4 | `Night INR 475.08 vs Day INR 575.30` | `sql/q04.sql` |
| Q5 | `Night 80.31% vs Day 66.58%` | `sql/q05.sql` |
| Q6 | `Night INR -29.98 vs Day INR 88.03` | `sql/q06.sql` |
| Q7 | `Hyderabad (INR -60.78 per night order)` | `sql/q07.sql` |
| Q8 | `85.72% (7,687 / 8,968)` | `sql/q08.sql` |
| Q9 | `Night 2.72% vs Day 1.81%` | `sql/q09.sql` |
| Q10 | `3,702` | `sql/q10.sql` |
| Q11 | `102,224` | `sql/q11.sql` |
| Q12 | `free_delivery 0.7467 vs control 0.6501 (+14.85% lift)` | `sql/q12.sql` |

---

## 4. Experiment Readout (M4)

- **Integrity:** `free_delivery = 21,098`, `control = 20,902`; SRM $p = 0.3389$; max $|\text{SMD}| = 0.0306$; night avg fee `Rs. 0.00` (treatment) vs `Rs. 25.00` (control, 0.0% leakage).
- **Primary outcomes (ITT, 10,000 bootstrap CIs):**
  - `night_orders`: `+0.0966` (`+14.85%`), 95% CI `[+0.0668, +0.1257]`, $p = 1.66 \times 10^{-10}$ (**UP**)
  - `total_cm_adj`: **`-Rs. 8.92/user`**, 95% CI `[-14.65, -3.28]`, $p = 0.0022$ (**LOSS**)
- **Secondary:** `night_converted` was flat (`+0.35 pp`, $p = 0.377$, $p_{\text{Holm}} = 0.550$); `day_orders` was flat (`+0.0326`, $p_{\text{Holm}} = 0.550$); `night_aov` was flat (`+Rs. 0.99`, CI `[-4.21, +6.24]`).
- **Novelty effect:** Lift fell from **`+31.9%`** (weeks 1–2) to **`+3.7%`** (weeks 7–8; week 8 alone was `-0.03%`), $p = 2.35 \times 10^{-14}$.

![Weekly lift](figures/lift_by_week.png)

---

## 5. Bonus Analyses

- **Day-order halo (associational, not causal):** Stratified across 20 city × pre-launch order-count buckets (7,775 adopters vs 28,469 non-adopters, 2,000 bootstrap iterations), estimate is **`-0.0037` day orders/week** (95% CI `[-0.0117, +0.0040]`). The randomised `day_orders` result (`+0.0326`, $p_{\text{Holm}} = 0.55$) is the causal evidence, and only for free delivery.
- **4-week night demand forecast (23 Nov – 20 Dec 2026):** Same-weekday 4-week moving average backtested at **7.95% WAPE** (Bengaluru 5.94%, Gurugram 7.38%, Hyderabad 8.77%, Mumbai 9.98%), projecting **14,280 night orders** (Bengaluru 4,844; Mumbai 4,418; Gurugram 2,567; Hyderabad 2,451). *No trend or holiday effects are modelled.*

---

## 6. Decision, Risks & Next Step

- **Decision:** Pause night delivery (no city covers its costs) and stop free night delivery (margin-negative, fading lift).
- **Risks:** Only 8 weeks post-launch; unaudited cost sheet (and discount-formula wording discrepancy noted above); possible household/device contamination across arms; city experiment results are exploratory.
- **Next step:** Review city-level night margin weekly for 4 weeks. If testing a narrower relaunch later, pilot `00:00–01:00` only in Bengaluru and Mumbai with standard `Rs. 25` delivery fees.

---

_Full compilable LaTeX source saved at [`report/project_report.tex`](project_report.tex)._
