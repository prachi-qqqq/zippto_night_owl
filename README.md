# Zippto Night Owl

Zippto launched midnight-to-4 AM delivery across 4 cities 8 weeks ago and waived delivery fees for a random half of users.
This repository cleans 340,249 raw order rows, builds city/hour unit economics and SQL answers for all 12 business questions,
runs the randomised free-delivery experiment readout with novelty checks, and publishes a live Streamlit dashboard and 1-page CFO memo.

## Links

<!-- AUTO:links -->
_Links will be populated by `python run_all.py` once `docs/submission.json` is filled._
<!-- /AUTO:links -->

## Rebuild Commands

```bash
pip install -r requirements.txt
python run_all.py
pytest tests/
streamlit run dashboard/app.py
```

## Repository Map

- `src/` — cleaning (`00..02`), warehouse & unit economics (`10..12`), experiment/bonus/figures (`20..22`), dashboard data (`30`), static page & memo (`40..43`)
- `sql/` — `q01.sql` .. `q12.sql`
- `dashboard/` — Streamlit app (`app.py`), pure metric functions (`metrics.py`), anonymous aggregated `data/`
- `outputs/` — CSV/JSON results read by the memo, figures, README, and tests
- `report/` — `cfo_memo.pdf`, `cfo_memo.md`, and `figures/*.png`
- `docs/` — `index.html`, `dq_report.md`, `experiment_readout.md`, `assumptions.md`, `ai_judgment.md`, `walkthrough_notes.md`
- `tests/` — `test_phase1.py` .. `test_phase4.py`

## Data Flow

```mermaid
flowchart LR
  Raw[data/raw/*.csv, json] --> Clean[src/02_clean.py -> data/clean/*.parquet]
  Clean --> WH[src/10_build_warehouse.py -> warehouse.duckdb]
  WH --> M2[src/11_unit_economics.py -> outputs/m2_*.csv]
  WH --> M3[src/12_questions.py -> sql/q01..q12 -> answers.csv]
  WH --> M4[src/20_experiment.py -> exp_*.csv, experiment.json]
  Clean --> Bonus[src/21_bonus.py -> bonus_*.csv]
  M2 --> Dash[src/30_build_dashboard_data.py -> dashboard/data/]
  M4 --> Dash
  Dash --> App[dashboard/app.py & docs/index.html]
  M2 --> Memo[src/41_memo.py -> report/cfo_memo.pdf]
  M4 --> Memo
```

## Metric Definitions

- **Night** = `hour_ist` in 0,1,2,3. **Since launch** = `is_post_launch` = True.
- **GMV** = the `gmv` column of delivered orders (item value before discount, delivery fee NOT included).
- **Net GMV** = GMV + refund amounts (refund amounts are negative).
- **Refund attribution**: a refund belongs to the *original order's* city, night/day segment and launch period (join `refunds_clean` to `orders_clean` on `order_id`). Never use the refund row's own timestamp for bucketing.
- **On-time** = `delivered_min <= promised_min`; orders with NULL on-time are left out of the on-time denominator.
- **AOV** = average `gmv` per order.
- All "since launch" answers use `is_post_launch`. Q1, Q10, Q11 use all 16 weeks.

## Assumptions

<!-- AUTO:assumptions -->
_Populated by `run_all.py` from `docs/assumptions.md`._
<!-- /AUTO:assumptions -->

## Data Quality Table

<!-- AUTO:dq_table -->
_Populated by `run_all.py` from `outputs/dq_log.csv`._
<!-- /AUTO:dq_table -->

## 12 Business Questions

<!-- AUTO:answers -->
_Populated by `run_all.py` from `outputs/answers.md`._
<!-- /AUTO:answers -->

## Experiment Verdicts

<!-- AUTO:verdicts -->
_Populated by `run_all.py` from `outputs/experiment.json`._
<!-- /AUTO:verdicts -->

## Limits

- The test has 8 weeks of data; long-run behaviour is unknown.
- Night store cost is fixed and not allocated to users.
- Users may share households or devices, so some contamination is possible.
- City results are exploratory.
- Gross margin, packaging, and store cost come from the cost sheet and were not audited.
