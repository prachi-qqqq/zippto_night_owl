# AI Judgment (M7)

## 1. Tools used

Claude, Antigravity

## 2. Where AI helped

Claude helped in the problem statement breakdown and written specifications. It helped to generate prompts for the Antigravity execution.
Antigravity helped in writing code, it was very helpful to generate code for this project. It also helped in debugging the code when needed.

## 3. Where AI was wrong and how it was caught

## [2026-12-21 20:46] 1.2/1.3.source_system_utc
- type: WRONG
- what the model produced: Spec Section 6.2/6.3 expected `source_system` values containing literal `UTC`/`IST` substrings and no trailing `Z` timezone markers.
- how it was checked: `docs/schema_profile.md` and crosstab of `source_system` vs trailing `'Z'` showed `legacy_pos` (102,224 rows) = 100% trailing `'Z'` (ISO-8601 UTC) and `app` (238,025 rows) = 100% naive IST (0 mismatches).
- outcome / fix: Mapped `LEGACY_POS` -> UTC (+330 min to IST) and `APP` -> IST; verified 0 pre-launch delivered night orders (hours 00-04 IST) and 0 `placed_at_ist` conflicts across the 1,547 cross-system duplicate pairs.

## [2026-12-21 20:46] 1.3.refund_order_id_suffix
- type: BUG_FOUND
- what the model produced: Spec Section 6.8/6.11 checked `refunds.order_id in delivered.order_id` directly, which would classify all 10,128 refund rows as orphans because raw refund `order_id`s carry a `-R` suffix (e.g., `O0316629-R`).
- how it was checked: Stripped trailing `-R` and checked membership against `delivered.order_id`: 10,128/10,128 raw refund rows (10,005/10,005 after dedup) matched a `DELIVERED` order (0 matched `CANCELLED`, 0 orphans).
- outcome / fix: Stored the normalized base `order_id` in `refunds_clean.order_id` (matching `orders_clean.order_id`), preserved the original ID in `refunds_clean.refund_order_id`, and matched test-order refunds on base `order_id`.

## [2026-12-21 21:27] 2.1.duckdb2_fetchone
- type: BUG_FOUND
- what the model produced: DuckDB 2.0.1 raised `ResourceInUseException` after `.execute(...).fetchone()` because the connection result was not drained before subsequent `register()`/`execute()` calls.
- how it was checked: Running `python src/10_build_warehouse.py` failed at `con.register("assignment_df", assignment)`.
- outcome / fix: Replaced `.fetchone()[0]` with `.fetchall()[0][0]` in `src/10_build_warehouse.py`, `src/11_unit_economics.py`, and `src/12_questions.py` so every cursor result is fully consumed.

## 4. How results were verified

- SQL answers (Q1–Q12) were independently recomputed in pure pandas without DuckDB/SQL (`tests/test_phase2.py`, tolerance `1e-6`).
- Raw-to-clean row reconciliation waterfall (`outputs/waterfall_rows.csv`) checked against `N_RAW`.
- Experiment reproducibility verified byte-for-byte across repeated runs (`tests/test_phase3.py`).
- Automated test files:
- Run `pytest tests/` to populate exact pass counts.

## 5. Decisions I made myself

I selected which AI shall be used for the code generation and execution. I verified the code in between every prompt for better outcome of the project.

## 6. What I would not trust AI with

I could not trust AI for the result generation. I had to check between every prompt so that I could determine the optimal result.
