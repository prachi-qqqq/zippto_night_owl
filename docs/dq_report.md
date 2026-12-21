# Data Quality Report (Phase 1 / M1)

## Summary

- Raw rows (`orders.csv`): **340,249**
- Clean delivered orders (**Q1**): **316,981**
- Clean refunds (`refunds_clean.parquet`): **10,005**
- Duplicate rows removed (**Q10**): **3,702**
- Raw UTC rows converted to IST (**Q11**): **102,224**
- Delivered UTC orders prevented from night/day bucket flip: **15,602**
- Test rows removed (incl. linked refunds): **900**
- City spelling variants: **13** -> **4** canonical cities

## Data Quality Log

| issue_id | issue | detection_rule | rows_affected | rows_before | rows_after | fix |
| --- | --- | --- | --- | --- | --- | --- |
| DQ01_UTC_TIMESTAMPS | Mixed UTC and IST timestamps across source_system | source_system == 'LEGACY_POS' (100% ISO-8601 UTC ending in 'Z') | 102224 | 340249 | 340249 | converted to IST by adding 330 minutes; 15,602 delivered orders would have been put in the wrong night/day bucket without conversion |
| DQ_MISSING_delivered_min | Missing (empty) values in delivered_min | raw string == '' after strip | 18921 | 340249 | 340249 | converted to NaN |
| DQ02_DUPLICATES | Duplicate order/refund rows | dup_key = order_id + '\|' + is_refund_row (keep='first' in file order) | 3702 | 340249 | 336547 | removed duplicates (exact_dups=1133, conflicting_groups=0, per_col={'gmv': 0, 'status': 0, 'store_id': 0, 'customer_id': 0, 'placed_at_ist': 0}) |
| DQ03_TEST_ORDERS | Test / dummy / QA orders (incl. linked refunds) | rule1(is_test)=900, rule2(regex)=900, rule3(test_customers)=0, union=900 | 900 | 336547 | 335647 | removed flagged rows and any linked refund rows matching base order_id |
| DQ04_CITY_SPELLINGS | Inconsistent city spellings / casing / whitespace | key = lower(city) keeping a-z mapped via CITY_ALIASES | 100969 | 335647 | 335647 | mapped 13 raw variants -> 4 canonical cities; store-city mismatch=0 (0.0000%) |
| DQ06_NON_DELIVERED | Non-delivered sale status: CANCELLED | is_refund_row == False AND status == 'CANCELLED' | 8661 | 335647 | 326986 | excluded; analysis is on delivered orders only |
| DQ05_REFUNDS_AS_NEGATIVE_ROWS | Refunds stored as negative GMV rows in orders.csv | is_refund_row == True (status == 'REFUNDED' & gmv < 0); order_id has '-R' suffix | 10005 | 326986 | 316981 | separated into refunds_clean, linked by base order_id (trailing '-R' stripped), attributed to original order |
| DQ08_INVALID_SLA_MINUTES | Delivered rows with missing or <=0 promised_min / delivered_min | promised_min <= 0 or NaN OR delivered_min <= 0 or NaN | 0 | 316981 | 316981 | kept row; set on_time = NULL |
| DQ09_NONPOSITIVE_GMV | Delivered rows with gmv <= 0 | gmv <= 0 in delivered orders | 0 | 316981 | 316981 | report only; kept row |
| DQ10_UNMATCHED_FOREIGN_KEYS | Delivered rows with customer_id/store_id missing from dimensions | missing customer_id=0, missing store_id=0 | 0 | 316981 | 316981 | report only; kept row |
| DQ11_WHITESPACE_CASE | Leading/trailing whitespace or casing differences in raw string columns | raw value != stripped (and uppercased for status/source_system/promo_code) | 340249 | 340249 | 340249 | stripped whitespace and normalized casing |

## Row Reconciliation Waterfall

| step | rows_removed | rows_remaining |
| --- | --- | --- |
| raw rows | 0 | 340249 |
| - duplicates | 3702 | 336547 |
| - test orders (incl. refunds) | 900 | 335647 |
| - non-delivered sales | 8661 | 326986 |
| - orphan refunds | 0 | 326986 |
| - refund rows (moved to refunds_clean) | 10005 | 316981 |
| = delivered orders | 0 | 316981 |

## Phase 1 Answers

| q_no | question | answer | method |
| --- | --- | --- | --- |
| Q1 | How many delivered orders are there after cleaning (all 16 weeks)? | 316981 | len(orders_clean) == orders_clean.order_id.nunique() after dedup, test removal, status=='DELIVERED' |
| Q10 | How many duplicate order rows did you remove? | 3702 | dup_key = order_id + '\|' + is_refund_row; duplicated(keep='first') in file order over raw orders.csv |
| Q11 | How many raw rows have timestamps stamped in UTC? | 102224 | source_system == 'LEGACY_POS' (100% ISO-8601 UTC ending in 'Z') over all 340249 raw rows before any filtering |
