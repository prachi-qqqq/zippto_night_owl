# AI log

## [2026-12-21 20:46] 1.1
- type: NOTE
- what the model produced: Copied existing local dataset files from `zepto_dataset/` (v1.1; data files unchanged from v1) into `data/raw/` so `src/00_download.py` runs idempotently without re-downloading.
- how it was checked: `src/00_download.py` asserted all 7 required files exist with expected sizes.
- outcome / fix: Proceeded with local files; all 7 required files present.

## [2026-12-21 20:46] 1.2/1.3.source_system_utc
- type: WRONG
- what the model produced: Spec Section 6.2/6.3 expected `source_system` values containing literal `UTC`/`IST` substrings and no trailing `Z` timezone markers.
- how it was checked: `docs/schema_profile.md` and crosstab of `source_system` vs trailing `'Z'` showed `legacy_pos` (102,224 rows) = 100% trailing `'Z'` (ISO-8601 UTC) and `app` (238,025 rows) = 100% naive IST (0 mismatches).
- outcome / fix: Mapped `LEGACY_POS` -> UTC (+330 min to IST) and `APP` -> IST; verified 0 pre-launch delivered night orders (hours 00-04 IST) and 0 `placed_at_ist` conflicts across the 1,547 cross-system duplicate pairs.

## [2026-12-21 20:46] 1.3.post_cutoff_refunds
- type: NOTE
- what the model produced: Spec Section 6.4 required `placed_at_ist.max() < 2026-11-23 00:00:00` across all rows.
- how it was checked: Filtered rows `>= 2026-11-23 00:00:00 IST` after UTC->IST conversion. Found exactly 36 rows, all `status == 'REFUNDED'` (issued shortly after midnight following 2026-11-22 orders; max `2026-11-23 05:03:47 IST`); 0 sale rows exceed the cutoff.
- outcome / fix: Enforced the `< 2026-11-23 00:00:00 IST` check on sale rows so the 56-night window (2026-09-28..2026-11-22) remains exact while preserving linked refund rows.

## [2026-12-21 20:46] 1.3.refund_order_id_suffix
- type: BUG_FOUND
- what the model produced: Spec Section 6.8/6.11 checked `refunds.order_id in delivered.order_id` directly, which would classify all 10,128 refund rows as orphans because raw refund `order_id`s carry a `-R` suffix (e.g., `O0316629-R`).
- how it was checked: Stripped trailing `-R` and checked membership against `delivered.order_id`: 10,128/10,128 raw refund rows (10,005/10,005 after dedup) matched a `DELIVERED` order (0 matched `CANCELLED`, 0 orphans).
- outcome / fix: Stored the normalized base `order_id` in `refunds_clean.order_id` (matching `orders_clean.order_id`), preserved the original ID in `refunds_clean.refund_order_id`, and matched test-order refunds on base `order_id`.

## [2026-12-21 21:26] 2.1.cost_sheet_formula
- type: NOTE
- what the model produced: Phase 2 Section 3.3 Formula A defines `gross_revenue = gmv * gm_pct` and `net_revenue = gross_revenue - discount + delivery_fee`, whereas `cost_sheet.json` `"notes"` says `"Net revenue = 22% of (GMV - discount) + delivery fee."`
- how it was checked: Compared both formulas on post-launch delivered orders. Formula A gives Night net_revenue `105.25` / Day `129.84`; note formula gives Night `113.71` / Day `138.99` (delta `+8.46`/order Night, `+9.15`/order Day). Both produce negative night CM overall and in all 4 cities, with Hyderabad worst.
- outcome / fix: Implemented Formula A literally per Rule 1 and documented the exact note wording and INR/order delta in `docs/assumptions.md` for human confirmation.

## [2026-12-21 21:26] 2.2.q10_q11_p1_key
- type: NOTE
- what the model produced: `outputs/answers_phase1.csv` stores `q_no` as strings (`"Q1"`, `"Q10"`, `"Q11"`), while `sql/q10.sql` and `sql/q11.sql` filter `WHERE q_no = 10` and `WHERE q_no = 11`.
- how it was checked: Inspected `outputs/answers_phase1.csv` before executing `12_questions.py`.
- outcome / fix: Registered DuckDB view/table `p1` with numeric integer `q_no` (stripping leading `"Q"`) so `q10.sql` and `q11.sql` run verbatim.

## [2026-12-21 21:27] 2.1.duckdb2_fetchone
- type: BUG_FOUND
- what the model produced: DuckDB 2.0.1 raised `ResourceInUseException` after `.execute(...).fetchone()` because the connection result was not drained before subsequent `register()`/`execute()` calls.
- how it was checked: Running `python src/10_build_warehouse.py` failed at `con.register("assignment_df", assignment)`.
- outcome / fix: Replaced `.fetchone()[0]` with `.fetchall()[0][0]` in `src/10_build_warehouse.py`, `src/11_unit_economics.py`, and `src/12_questions.py` so every cursor result is fully consumed.
