# Walkthrough Notes

## 1. Duplicate key and number removed
- Key: `order_id + '|' + is_refund_row` (`keep='first'` in file order).
- Removed: **3,702** duplicate rows (`340249` -> `336547`).

## 2. How test orders were identified and how many per rule
- Detection rule: rule1(is_test)=900, rule2(regex)=900, rule3(test_customers)=0, union=900.
- Total removed (incl. linked refunds): **900** rows.

## 3. UTC conversion and how many orders would have changed bucket
- Raw UTC rows (**Q11**): **102,224** (`source_system == 'LEGACY_POS' (100% ISO-8601 UTC ending in 'Z')`).
- Fix: converted to IST by adding 330 minutes; 15,602 delivered orders would have been put in the wrong night/day bucket without conversion.

## 4. Margin formula and why empty store-nights are included
- Formula **A**: `gross_revenue = gmv * 0.2200000000000015`, `net_revenue = gross_revenue - discount + delivery_fee`, `cm_before_store = net_revenue - rider_cost - packaging`.
- Empty store-nights are included in `store_cost_hourly` (`16` night stores × `56` nights × `Rs 2,300` = `Rs 2,060,800`) because dark-store operating cost is incurred whether or not an order arrives.
- Overall break-even: **57.14** vs **32.75** actual orders/store-night.

## 5. Why all assigned users are the Q12 denominator
- Intent-to-treat (ITT): dropping non-converting users would introduce selection bias because the treatment itself can change whether a user orders at night.
- Q12 result: **free_delivery 0.7467 vs control 0.6501 (+14.85% lift)** (`n_treat=21,098`, `n_control=20,902`).

## 6. SRM, balance, novelty results and what they mean for the verdict
- SRM chi-square `p = 0.3389` (`srm_flag = False`), max `|SMD| = 0.0306` (`balance_flag = False`), `experiment_valid = True`.
- Novelty: early lift (weeks 1–2) = **31.90%** vs late lift (weeks 7–8) = **3.67%** (`novelty_p = 2.35e-14`, `novelty_flag = True`).
- Verdicts: `growth_verdict = UP`, `economic_verdict = LOSS`.

## 7. The two decisions and which rule triggered each
- Night delivery (Rule **3**): **Pause night delivery: no city covers its costs.**
- Free night delivery (Rule **4**): **Stop free night delivery.**
