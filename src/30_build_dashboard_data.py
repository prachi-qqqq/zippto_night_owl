"""Step 3.4: Build anonymous, aggregated dashboard data in dashboard/data/."""

import json
import shutil
from datetime import datetime

import duckdb
import pandas as pd

from config import DB_PATH, OUT, ROOT

DASH_DATA = ROOT / "dashboard" / "data"

COPY_FILES = [
    "answers.csv",
    "dq_log.csv",
    "waterfall_rows.csv",
    "results.json",
    "experiment.json",
    "exp_results.csv",
    "exp_balance.csv",
    "exp_weekly.csv",
    "exp_by_city.csv",
    "exp_fee_check.csv",
    "bonus_halo.csv",
    "bonus_forecast.csv",
    "bonus_backtest.csv",
]


def main() -> None:
    DASH_DATA.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(DB_PATH), read_only=True)

    params = con.execute("SELECT formula, gm_pct FROM cost_params").df().iloc[0]
    formula = str(params["formula"])
    gm_pct = float(params["gm_pct"])

    print("Building dashboard/data/ cubes ...")

    # 1. orders_cube.parquet
    orders_cube = con.execute(
        """
        WITH ref AS (
            SELECT order_id, -SUM(refund_amount) AS refunded
            FROM refunds_clean
            GROUP BY order_id
        ),
        base AS (
            SELECT o.city,
                   o.store_id,
                   o.week_overall,
                   o.hour_ist,
                   COALESCE(a.exp_group, 'not_assigned') AS exp_group,
                   o.gmv,
                   o.gross_revenue,
                   o.discount,
                   o.delivery_fee,
                   o.net_revenue,
                   o.rider_cost,
                   o.packaging,
                   o.cm_before_store,
                   COALESCE(r.refunded, 0.0) AS refunded,
                   o.on_time
            FROM orders_margin o
            LEFT JOIN assignment a ON a.customer_id = o.customer_id
            LEFT JOIN ref r ON r.order_id = o.order_id
        )
        SELECT city,
               store_id,
               week_overall,
               hour_ist,
               exp_group,
               COUNT(*)::BIGINT AS orders,
               SUM(gmv) AS gmv,
               SUM(gross_revenue) AS gross_revenue,
               SUM(discount) AS discount,
               SUM(delivery_fee) AS delivery_fee,
               SUM(net_revenue) AS net_revenue,
               SUM(rider_cost) AS rider_cost,
               SUM(packaging) AS packaging,
               SUM(cm_before_store) AS cm_before_store,
               SUM(refunded) AS refunded,
               SUM(CASE WHEN on_time = TRUE THEN 1 ELSE 0 END)::BIGINT AS on_time_num,
               SUM(CASE WHEN on_time IS NOT NULL THEN 1 ELSE 0 END)::BIGINT AS on_time_den
        FROM base
        GROUP BY city, store_id, week_overall, hour_ist, exp_group
        ORDER BY city, store_id, week_overall, hour_ist, exp_group
        """
    ).df()
    orders_cube.to_parquet(DASH_DATA / "orders_cube.parquet", index=False)

    # Assert total orders match orders_clean
    n_oc = int(con.execute("SELECT COUNT(*) FROM orders_clean").fetchall()[0][0])
    assert int(orders_cube["orders"].sum()) == n_oc, f"orders_cube sum {orders_cube['orders'].sum()} != {n_oc}"
    print(f"  orders_cube.parquet: {len(orders_cube):,} rows, sum(orders)={int(orders_cube['orders'].sum()):,}")

    # 2. store_cost.parquet
    store_cost = con.execute(
        """
        SELECT city, store_id, week_overall, hour_ist, SUM(store_cost) AS store_cost
        FROM store_cost_hourly
        GROUP BY city, store_id, week_overall, hour_ist
        ORDER BY city, store_id, week_overall, hour_ist
        """
    ).df()
    store_cost.to_parquet(DASH_DATA / "store_cost.parquet", index=False)

    sc_orig = float(con.execute("SELECT SUM(store_cost) FROM store_cost_hourly").fetchall()[0][0])
    assert abs(float(store_cost["store_cost"].sum()) - sc_orig) < 1e-6, "store_cost mismatch"
    print(f"  store_cost.parquet: {len(store_cost):,} rows, sum(store_cost)={float(store_cost['store_cost'].sum()):,.2f}")

    # 3. user_cube.parquet (anonymous integer user_key 1..N assigned by sorted customer_id)
    user_cube = con.execute(
        """
        WITH uk AS (
            SELECT customer_id,
                   ROW_NUMBER() OVER (ORDER BY customer_id)::INT AS user_key
            FROM (SELECT DISTINCT customer_id FROM orders_clean)
        )
        SELECT uk.user_key,
               o.city,
               o.week_overall,
               o.hour_ist,
               COALESCE(a.exp_group, 'not_assigned') AS exp_group,
               COUNT(*)::INT AS orders
        FROM orders_clean o
        JOIN uk ON uk.customer_id = o.customer_id
        LEFT JOIN assignment a ON a.customer_id = o.customer_id
        GROUP BY uk.user_key, o.city, o.week_overall, o.hour_ist, COALESCE(a.exp_group, 'not_assigned')
        ORDER BY uk.user_key, o.week_overall, o.hour_ist
        """
    ).df()
    user_cube.to_parquet(DASH_DATA / "user_cube.parquet", index=False)
    print(f"  user_cube.parquet: {len(user_cube):,} rows, unique users={user_cube['user_key'].nunique():,}")

    # 4. meta.json
    meta = {
        "gm_pct": gm_pct,
        "formula": formula,
        "build_date": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
    }
    (DASH_DATA / "meta.json").write_text(json.dumps(meta, indent=2), encoding="utf-8")
    print(f"  meta.json: {meta}")

    # 5. Copy summary files from outputs/
    for fname in COPY_FILES:
        src = OUT / fname
        if not src.is_file():
            raise FileNotFoundError(f"Expected output file missing: {src}")
        shutil.copy2(src, DASH_DATA / fname)
    print(f"  Copied {len(COPY_FILES)} files from outputs/ -> dashboard/data/")

    # PII column check
    forbidden = {"customer_id", "order_id", "name", "email"}
    for p in DASH_DATA.iterdir():
        if p.suffix == ".parquet":
            cols = set(pd.read_parquet(p).columns)
        elif p.suffix == ".csv":
            cols = set(pd.read_csv(p, nrows=0).columns)
        else:
            continue
        hit = cols & forbidden
        assert not hit, f"Forbidden PII columns {hit} found in {p.name}"
    print("PII check PASSED (no customer_id/order_id/name/email in dashboard/data/).")

    con.close()


if __name__ == "__main__":
    main()
