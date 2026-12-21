"""Step 2.3: Compute M2 unit economics tables from data/warehouse.duckdb."""

import duckdb
import pandas as pd

from config import DB_PATH, OUT

BASE_METRICS = [
    "orders",
    "gmv",
    "gross_revenue",
    "discounts",
    "delivery_fees",
    "net_revenue",
    "rider_cost",
    "packaging",
    "cm_before_store",
    "store_cost",
    "cm_total",
    "cm_per_order",
]

BAND_GROUPS_ORDER = [
    "Night 00-04",
    "Early 04-08",
    "Morning 08-12",
    "Afternoon 12-16",
    "Evening 16-20",
    "Late 20-24",
]


def finalize_metrics(df: pd.DataFrame) -> pd.DataFrame:
    df = df.copy()
    for c in [
        "gmv",
        "gross_revenue",
        "discounts",
        "delivery_fees",
        "net_revenue",
        "rider_cost",
        "packaging",
        "cm_before_store",
        "store_cost",
    ]:
        df[c] = df[c].fillna(0.0).astype(float)
    df["orders"] = df["orders"].fillna(0).astype(int)
    df["cm_total"] = df["cm_before_store"] - df["store_cost"]
    df["cm_per_order"] = df.apply(
        lambda r: (r["cm_total"] / r["orders"]) if r["orders"] > 0 else float("nan"),
        axis=1,
    )
    return df


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    con = duckdb.connect(str(DB_PATH), read_only=True)

    params = con.execute("SELECT * FROM cost_params").df().iloc[0]
    formula = str(params["formula"])
    gm_pct = float(params["gm_pct"])
    gm_mult = gm_pct if formula == "A" else 1.0
    print(f"Building M2 unit economics (Formula {formula}, gm_pct={gm_pct}) ...")

    # ------------------------------------------------------------------
    # 1. m2_overall.csv (segment: Night / Day)
    # ------------------------------------------------------------------
    overall_raw = con.execute(
        """
        WITH o AS (
            SELECT CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS segment,
                   COUNT(*) AS orders,
                   SUM(gmv) AS gmv,
                   SUM(gross_revenue) AS gross_revenue,
                   SUM(discount) AS discounts,
                   SUM(delivery_fee) AS delivery_fees,
                   SUM(net_revenue) AS net_revenue,
                   SUM(rider_cost) AS rider_cost,
                   SUM(packaging) AS packaging,
                   SUM(cm_before_store) AS cm_before_store
            FROM orders_margin
            WHERE is_post_launch
            GROUP BY is_night
        ),
        sc AS (
            SELECT 'Night' AS segment, SUM(store_cost) AS store_cost FROM store_cost_hourly
            UNION ALL
            SELECT 'Day' AS segment, 0.0 AS store_cost
        )
        SELECT o.segment, o.orders, o.gmv, o.gross_revenue, o.discounts, o.delivery_fees,
               o.net_revenue, o.rider_cost, o.packaging, o.cm_before_store, sc.store_cost
        FROM o JOIN sc USING (segment)
        ORDER BY CASE WHEN o.segment = 'Night' THEN 0 ELSE 1 END
        """
    ).df()
    m2_overall = finalize_metrics(overall_raw)[["segment"] + BASE_METRICS]
    m2_overall.to_csv(OUT / "m2_overall.csv", index=False)
    print(f"  m2_overall.csv: {len(m2_overall)} rows")

    # ------------------------------------------------------------------
    # 2. m2_by_city.csv (city x segment)
    # ------------------------------------------------------------------
    by_city_raw = con.execute(
        """
        WITH o AS (
            SELECT city,
                   CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS segment,
                   COUNT(*) AS orders,
                   SUM(gmv) AS gmv,
                   SUM(gross_revenue) AS gross_revenue,
                   SUM(discount) AS discounts,
                   SUM(delivery_fee) AS delivery_fees,
                   SUM(net_revenue) AS net_revenue,
                   SUM(rider_cost) AS rider_cost,
                   SUM(packaging) AS packaging,
                   SUM(cm_before_store) AS cm_before_store
            FROM orders_margin
            WHERE is_post_launch
            GROUP BY city, is_night
        ),
        sc AS (
            SELECT city, 'Night' AS segment, SUM(store_cost) AS store_cost
            FROM store_cost_hourly
            GROUP BY city
        )
        SELECT o.city, o.segment, o.orders, o.gmv, o.gross_revenue, o.discounts, o.delivery_fees,
               o.net_revenue, o.rider_cost, o.packaging, o.cm_before_store,
               COALESCE(sc.store_cost, 0.0) AS store_cost
        FROM o LEFT JOIN sc USING (city, segment)
        ORDER BY o.city, CASE WHEN o.segment = 'Night' THEN 0 ELSE 1 END
        """
    ).df()
    m2_by_city = finalize_metrics(by_city_raw)[["city", "segment"] + BASE_METRICS]
    m2_by_city.to_csv(OUT / "m2_by_city.csv", index=False)
    print(f"  m2_by_city.csv: {len(m2_by_city)} rows")

    # ------------------------------------------------------------------
    # 3. m2_by_hour_band.csv (all 24 hour bands 00-01 .. 23-24)
    # ------------------------------------------------------------------
    hours_df = pd.DataFrame(
        {
            "hour_ist": list(range(24)),
            "hour_band": [f"{h:02d}-{h+1:02d}" for h in range(24)],
        }
    )
    con.register("all_hours", hours_df)
    by_hb_raw = con.execute(
        """
        WITH o AS (
            SELECT hour_ist,
                   COUNT(*) AS orders,
                   SUM(gmv) AS gmv,
                   SUM(gross_revenue) AS gross_revenue,
                   SUM(discount) AS discounts,
                   SUM(delivery_fee) AS delivery_fees,
                   SUM(net_revenue) AS net_revenue,
                   SUM(rider_cost) AS rider_cost,
                   SUM(packaging) AS packaging,
                   SUM(cm_before_store) AS cm_before_store
            FROM orders_margin
            WHERE is_post_launch
            GROUP BY hour_ist
        ),
        sc AS (
            SELECT hour_ist, SUM(store_cost) AS store_cost
            FROM store_cost_hourly
            GROUP BY hour_ist
        )
        SELECT h.hour_ist, h.hour_band,
               COALESCE(o.orders, 0) AS orders,
               COALESCE(o.gmv, 0.0) AS gmv,
               COALESCE(o.gross_revenue, 0.0) AS gross_revenue,
               COALESCE(o.discounts, 0.0) AS discounts,
               COALESCE(o.delivery_fees, 0.0) AS delivery_fees,
               COALESCE(o.net_revenue, 0.0) AS net_revenue,
               COALESCE(o.rider_cost, 0.0) AS rider_cost,
               COALESCE(o.packaging, 0.0) AS packaging,
               COALESCE(o.cm_before_store, 0.0) AS cm_before_store,
               COALESCE(sc.store_cost, 0.0) AS store_cost
        FROM all_hours h
        LEFT JOIN o USING (hour_ist)
        LEFT JOIN sc USING (hour_ist)
        ORDER BY h.hour_ist
        """
    ).df()
    m2_by_hb = finalize_metrics(by_hb_raw)[["hour_band"] + BASE_METRICS]
    assert len(m2_by_hb) == 24, f"Expected 24 hour bands, got {len(m2_by_hb)}"
    m2_by_hb.to_csv(OUT / "m2_by_hour_band.csv", index=False)
    print(f"  m2_by_hour_band.csv: {len(m2_by_hb)} rows")

    # ------------------------------------------------------------------
    # 4. m2_by_band_group.csv
    # ------------------------------------------------------------------
    by_bg_raw = con.execute(
        """
        WITH o AS (
            SELECT band_group,
                   COUNT(*) AS orders,
                   SUM(gmv) AS gmv,
                   SUM(gross_revenue) AS gross_revenue,
                   SUM(discount) AS discounts,
                   SUM(delivery_fee) AS delivery_fees,
                   SUM(net_revenue) AS net_revenue,
                   SUM(rider_cost) AS rider_cost,
                   SUM(packaging) AS packaging,
                   SUM(cm_before_store) AS cm_before_store
            FROM orders_margin
            WHERE is_post_launch
            GROUP BY band_group
        ),
        sc AS (
            SELECT 'Night 00-04' AS band_group, SUM(store_cost) AS store_cost
            FROM store_cost_hourly
        )
        SELECT o.band_group, o.orders, o.gmv, o.gross_revenue, o.discounts, o.delivery_fees,
               o.net_revenue, o.rider_cost, o.packaging, o.cm_before_store,
               COALESCE(sc.store_cost, 0.0) AS store_cost
        FROM o LEFT JOIN sc USING (band_group)
        """
    ).df()
    m2_by_bg = finalize_metrics(by_bg_raw)
    m2_by_bg["_ord"] = m2_by_bg["band_group"].map({bg: i for i, bg in enumerate(BAND_GROUPS_ORDER)})
    m2_by_bg = m2_by_bg.sort_values("_ord").drop(columns="_ord")[["band_group"] + BASE_METRICS]
    m2_by_bg.to_csv(OUT / "m2_by_band_group.csv", index=False)
    print(f"  m2_by_band_group.csv: {len(m2_by_bg)} rows")

    # ------------------------------------------------------------------
    # 5. m2_by_city_band_group.csv (city x band_group)
    # ------------------------------------------------------------------
    by_cbg_raw = con.execute(
        """
        WITH o AS (
            SELECT city, band_group,
                   COUNT(*) AS orders,
                   SUM(gmv) AS gmv,
                   SUM(gross_revenue) AS gross_revenue,
                   SUM(discount) AS discounts,
                   SUM(delivery_fee) AS delivery_fees,
                   SUM(net_revenue) AS net_revenue,
                   SUM(rider_cost) AS rider_cost,
                   SUM(packaging) AS packaging,
                   SUM(cm_before_store) AS cm_before_store
            FROM orders_margin
            WHERE is_post_launch
            GROUP BY city, band_group
        ),
        sc AS (
            SELECT city, 'Night 00-04' AS band_group, SUM(store_cost) AS store_cost
            FROM store_cost_hourly
            GROUP BY city
        )
        SELECT o.city, o.band_group, o.orders, o.gmv, o.gross_revenue, o.discounts, o.delivery_fees,
               o.net_revenue, o.rider_cost, o.packaging, o.cm_before_store,
               COALESCE(sc.store_cost, 0.0) AS store_cost
        FROM o LEFT JOIN sc USING (city, band_group)
        """
    ).df()
    m2_by_cbg = finalize_metrics(by_cbg_raw)
    m2_by_cbg["_ord"] = m2_by_cbg["band_group"].map({bg: i for i, bg in enumerate(BAND_GROUPS_ORDER)})
    m2_by_cbg = m2_by_cbg.sort_values(["city", "_ord"]).drop(columns="_ord")[["city", "band_group"] + BASE_METRICS]
    m2_by_cbg.to_csv(OUT / "m2_by_city_band_group.csv", index=False)
    print(f"  m2_by_city_band_group.csv: {len(m2_by_cbg)} rows")

    # ------------------------------------------------------------------
    # 6. m2_by_week.csv (week_since_launch x segment; store cost by week_overall)
    # ------------------------------------------------------------------
    by_wk_raw = con.execute(
        """
        WITH o AS (
            SELECT week_overall,
                   week_since_launch,
                   CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS segment,
                   COUNT(*) AS orders,
                   SUM(gmv) AS gmv,
                   SUM(gross_revenue) AS gross_revenue,
                   SUM(discount) AS discounts,
                   SUM(delivery_fee) AS delivery_fees,
                   SUM(net_revenue) AS net_revenue,
                   SUM(rider_cost) AS rider_cost,
                   SUM(packaging) AS packaging,
                   SUM(cm_before_store) AS cm_before_store
            FROM orders_margin
            WHERE is_post_launch
            GROUP BY week_overall, week_since_launch, is_night
        ),
        sc AS (
            SELECT week_overall, 'Night' AS segment, SUM(store_cost) AS store_cost
            FROM store_cost_hourly
            GROUP BY week_overall
        )
        SELECT o.week_since_launch, o.segment, o.orders, o.gmv, o.gross_revenue, o.discounts,
               o.delivery_fees, o.net_revenue, o.rider_cost, o.packaging, o.cm_before_store,
               COALESCE(sc.store_cost, 0.0) AS store_cost
        FROM o LEFT JOIN sc USING (week_overall, segment)
        ORDER BY o.week_since_launch, CASE WHEN o.segment = 'Night' THEN 0 ELSE 1 END
        """
    ).df()
    m2_by_week = finalize_metrics(by_wk_raw)[["week_since_launch", "segment"] + BASE_METRICS]
    m2_by_week.to_csv(OUT / "m2_by_week.csv", index=False)
    print(f"  m2_by_week.csv: {len(m2_by_week)} rows")

    # ------------------------------------------------------------------
    # 7. Extra 1: m2_refund_adjusted.csv (overall and city x segment)
    # ------------------------------------------------------------------
    ref_ov = con.execute(
        """
        SELECT CASE WHEN o.is_night THEN 'Night' ELSE 'Day' END AS segment,
               -SUM(f.refund_amount) AS refunded_gmv
        FROM refunds_clean f
        JOIN orders_clean o ON o.order_id = f.order_id
        WHERE o.is_post_launch
        GROUP BY o.is_night
        """
    ).df()
    ref_city = con.execute(
        """
        SELECT o.city,
               CASE WHEN o.is_night THEN 'Night' ELSE 'Day' END AS segment,
               -SUM(f.refund_amount) AS refunded_gmv
        FROM refunds_clean f
        JOIN orders_clean o ON o.order_id = f.order_id
        WHERE o.is_post_launch
        GROUP BY o.city, o.is_night
        """
    ).df()

    ov_ra = m2_overall.merge(ref_ov, on="segment", how="left")
    ov_ra["refunded_gmv"] = ov_ra["refunded_gmv"].fillna(0.0)
    ov_ra["level"] = "overall"
    ov_ra["city"] = "ALL"

    ct_ra = m2_by_city.merge(ref_city, on=["city", "segment"], how="left")
    ct_ra["refunded_gmv"] = ct_ra["refunded_gmv"].fillna(0.0)
    ct_ra["level"] = "city"

    m2_ref_adj = pd.concat([ov_ra, ct_ra], ignore_index=True)
    m2_ref_adj["cm_after_refunds_per_order"] = (
        m2_ref_adj["cm_per_order"] - (m2_ref_adj["refunded_gmv"] * gm_mult) / m2_ref_adj["orders"]
    )
    m2_ref_adj = m2_ref_adj[["level", "city", "segment"] + BASE_METRICS + ["refunded_gmv", "cm_after_refunds_per_order"]]
    m2_ref_adj.to_csv(OUT / "m2_refund_adjusted.csv", index=False)
    print(f"  m2_refund_adjusted.csv: {len(m2_ref_adj)} rows")

    # ------------------------------------------------------------------
    # 8. Extra 2: m2_breakeven.csv (Night overall + per city)
    # ------------------------------------------------------------------
    sc_per_city_store_night = con.execute(
        """
        SELECT city,
               COUNT(DISTINCT store_id) AS night_stores,
               COUNT(DISTINCT night_date) AS n_nights,
               SUM(store_cost) / (COUNT(DISTINCT store_id) * COUNT(DISTINCT night_date)) AS store_cost_per_store_night
        FROM store_cost_hourly
        GROUP BY city
        ORDER BY city
        """
    ).df()
    total_night_stores = int(sc_per_city_store_night["night_stores"].sum())
    total_store_cost_overall = float(con.execute("SELECT SUM(store_cost) FROM store_cost_hourly").fetchall()[0][0])
    sc_per_store_night_overall = total_store_cost_overall / (total_night_stores * 56)

    night_ov = m2_overall[m2_overall["segment"] == "Night"].iloc[0]
    be_rows = []

    def _be_row(scope: str, city: str, orders: int, cm_before: float, n_stores: int, sc_night: float) -> dict[str, object]:
        avg_cm_before = cm_before / orders
        actual = orders / (n_stores * 56.0)
        if avg_cm_before <= 0:
            be_val: object = "NEVER"
            gap_val: object = "NEVER"
        else:
            be_num = sc_night / avg_cm_before
            be_val = float(be_num)
            gap_val = float(be_num - actual)
        return {
            "scope": scope,
            "city": city,
            "night_stores": int(n_stores),
            "night_orders": int(orders),
            "avg_cm_before_store_per_order": float(avg_cm_before),
            "store_cost_per_store_night": float(sc_night),
            "breakeven_orders_per_store_night": be_val,
            "actual_orders_per_store_night": float(actual),
            "gap": gap_val,
        }

    be_rows.append(
        _be_row(
            "overall",
            "ALL",
            int(night_ov["orders"]),
            float(night_ov["cm_before_store"]),
            total_night_stores,
            sc_per_store_night_overall,
        )
    )
    night_city = m2_by_city[m2_by_city["segment"] == "Night"].merge(sc_per_city_store_night, on="city", how="left")
    for _, r in night_city.iterrows():
        be_rows.append(
            _be_row(
                "city",
                str(r["city"]),
                int(r["orders"]),
                float(r["cm_before_store"]),
                int(r["night_stores"]),
                float(r["store_cost_per_store_night"]),
            )
        )
    m2_breakeven = pd.DataFrame(be_rows)
    m2_breakeven.to_csv(OUT / "m2_breakeven.csv", index=False)
    print(f"  m2_breakeven.csv: {len(m2_breakeven)} rows")

    # ------------------------------------------------------------------
    # 9. Extra 3: m2_waterfall_long.csv
    # ------------------------------------------------------------------
    wf_rows = []
    for _, r in m2_overall.iterrows():
        n = float(r["orders"])
        seg = str(r["segment"])
        steps = [
            ("GMV", r["gmv"] / n),
            ("Gross revenue", r["gross_revenue"] / n),
            ("Discounts (neg)", -r["discounts"] / n),
            ("Delivery fees", r["delivery_fees"] / n),
            ("Net revenue", r["net_revenue"] / n),
            ("Rider cost (neg)", -r["rider_cost"] / n),
            ("Packaging (neg)", -r["packaging"] / n),
            ("Night store cost (neg)", -r["store_cost"] / n),
            ("Contribution margin", r["cm_total"] / n),
        ]
        for step_name, val in steps:
            wf_rows.append({"segment": seg, "step": step_name, "value_per_order": float(val)})
    m2_waterfall = pd.DataFrame(wf_rows)
    m2_waterfall.to_csv(OUT / "m2_waterfall_long.csv", index=False)
    print(f"  m2_waterfall_long.csv: {len(m2_waterfall)} rows")

    # ------------------------------------------------------------------
    # Consistency checks (assertions)
    # ------------------------------------------------------------------
    assert int(m2_by_city["orders"].sum()) == int(m2_overall["orders"].sum()), "by_city orders != overall"
    assert abs(float(m2_by_city["cm_total"].sum()) - float(m2_overall["cm_total"].sum())) < 1e-6, "by_city cm_total != overall"
    assert int(m2_by_hb["orders"].sum()) == int(m2_overall["orders"].sum()), "by_hour_band orders != overall"
    assert abs(float(m2_by_hb["cm_total"].sum()) - float(m2_overall["cm_total"].sum())) < 1e-6, "by_hour_band cm_total != overall"
    assert int(m2_by_bg["orders"].sum()) == int(m2_overall["orders"].sum()), "by_band_group orders != overall"
    assert abs(float(m2_by_bg["cm_total"].sum()) - float(m2_overall["cm_total"].sum())) < 1e-6, "by_band_group cm_total != overall"
    assert int(m2_by_week["orders"].sum()) == int(m2_overall["orders"].sum()), "by_week orders != overall"
    assert abs(float(m2_by_week["cm_total"].sum()) - float(m2_overall["cm_total"].sum())) < 1e-6, "by_week cm_total != overall"

    # Cross-check m2_overall cm_per_order vs q06.sql
    q06_sql = (DB_PATH.parents[1] / "sql" / "q06.sql").read_text(encoding="utf-8")
    q06 = con.execute(q06_sql).df()
    for seg_l, seg_u in [("night", "Night"), ("day", "Day")]:
        v_q6 = float(q06.loc[q06["segment"] == seg_l, "cm_per_order"].iloc[0])
        v_m2 = float(m2_overall.loc[m2_overall["segment"] == seg_u, "cm_per_order"].iloc[0])
        assert abs(v_q6 - v_m2) < 1e-6, f"Q6 vs m2_overall mismatch for {seg_u}: {v_q6} != {v_m2}"

    con.close()
    print("All M2 unit economics checks PASSED.")
    print("\n=== m2_overall ===")
    print(m2_overall.to_string(index=False))


if __name__ == "__main__":
    main()
