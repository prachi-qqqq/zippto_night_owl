"""Step 2.4: Independent pandas-only verification of Q1..Q12 and M2 tables (no DuckDB, no SQL)."""

import json
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
CLEAN = ROOT / "data" / "clean"
OUT = ROOT / "outputs"
TOL = 1e-6


def _load_inputs():
    orders = pd.read_parquet(CLEAN / "orders_clean.parquet")
    refunds = pd.read_parquet(CLEAN / "refunds_clean.parquet")
    stores = pd.read_parquet(CLEAN / "stores_clean.parquet")
    ea = pd.read_csv(RAW / "experiment_assignment.csv", dtype=str)
    ea["customer_id"] = ea["customer_id"].str.strip()
    ea["exp_group"] = ea["experiment_group"].str.strip().str.lower()
    rc = pd.read_csv(RAW / "cost_rider_by_hour.csv").rename(
        columns={"hour": "hour_ist", "rider_cost_per_order": "rider_cost"}
    )
    cs = json.loads((RAW / "cost_sheet.json").read_text(encoding="utf-8"))
    results = json.loads((OUT / "results.json").read_text(encoding="utf-8"))
    p1 = pd.read_csv(OUT / "answers_phase1.csv")
    return orders, refunds, stores, ea, rc, cs, results, p1


def _build_margin_pandas(orders, rc, cs):
    df = orders.merge(rc[["hour_ist", "rider_cost"]], on="hour_ist", how="inner")
    packaging = float(cs["packaging_cost_per_order"])
    gm_pct = float(cs["gross_margin_on_goods"]) if "gross_margin_on_goods" in cs else 1.0
    if gm_pct > 1.0:
        gm_pct /= 100.0
    df["gross_revenue"] = df["gmv"] * gm_pct
    df["net_revenue"] = df["gross_revenue"] - df["discount"] + df["delivery_fee"]
    df["cm_before_store"] = df["net_revenue"] - df["rider_cost"] - packaging
    return df


def test_q1_delivered_orders():
    orders, _, _, _, _, _, results, _ = _load_inputs()
    assert len(orders) == orders["order_id"].nunique()
    assert int(results["q1"]) == len(orders)


def test_q2_net_gmv_by_city():
    orders, refunds, _, _, _, _, results, _ = _load_inputs()
    post = orders[orders["is_post_launch"]]
    ref_j = refunds.merge(orders[["order_id", "city", "is_post_launch"]], on="order_id", how="inner")
    ref_j = ref_j[ref_j["is_post_launch"]]
    s = post.groupby("city")["gmv"].sum()
    r = ref_j.groupby("city")["refund_amount"].sum()
    net = (s.add(r, fill_value=0.0)).to_dict()
    assert set(net.keys()) == set(results["q2"].keys())
    for city, val in net.items():
        assert abs(val - results["q2"][city]) < TOL


def test_q3_night_share():
    orders, _, _, _, _, _, results, _ = _load_inputs()
    post = orders[orders["is_post_launch"]]
    n_night = int(post["is_night"].sum())
    n_total = len(post)
    pct = 100.0 * n_night / n_total
    assert n_night == results["q3"]["night_orders"]
    assert n_total == results["q3"]["total_orders"]
    assert abs(pct - results["q3"]["night_share_pct"]) < TOL


def test_q4_aov():
    orders, _, _, _, _, _, results, _ = _load_inputs()
    post = orders[orders["is_post_launch"]]
    night_aov = float(post.loc[post["is_night"], "gmv"].mean())
    day_aov = float(post.loc[~post["is_night"], "gmv"].mean())
    assert abs(night_aov - results["q4"]["night_aov"]) < TOL
    assert abs(day_aov - results["q4"]["day_aov"]) < TOL


def test_q5_on_time_pct():
    orders, _, _, _, _, _, results, _ = _load_inputs()
    post = orders[orders["is_post_launch"] & orders["on_time"].notna()]
    night_ot = 100.0 * float(post.loc[post["is_night"], "on_time"].astype(float).mean())
    day_ot = 100.0 * float(post.loc[~post["is_night"], "on_time"].astype(float).mean())
    assert abs(night_ot - results["q5"]["night_on_time_pct"]) < TOL
    assert abs(day_ot - results["q5"]["day_on_time_pct"]) < TOL


def test_q6_contribution_margin():
    orders, _, stores, _, rc, cs, results, _ = _load_inputs()
    om = _build_margin_pandas(orders, rc, cs)
    assert len(om) == len(orders)
    post = om[om["is_post_launch"]]
    n_stores = int(stores["night_flag"].str.lower().isin({"1", "true", "yes", "y", "t"}).sum())
    store_cost = n_stores * 56 * float(cs["night_store_cost_per_store_per_night_inr"])
    night_cm = (post.loc[post["is_night"], "cm_before_store"].sum() - store_cost) / int(post["is_night"].sum())
    day_cm = post.loc[~post["is_night"], "cm_before_store"].sum() / int((~post["is_night"]).sum())
    assert abs(night_cm - results["q6"]["night_cm_per_order"]) < TOL
    assert abs(day_cm - results["q6"]["day_cm_per_order"]) < TOL
    assert int(post["is_night"].sum()) + int((~post["is_night"]).sum()) == results["q3"]["total_orders"]


def test_q7_worst_city():
    orders, _, stores, _, rc, cs, results, _ = _load_inputs()
    om = _build_margin_pandas(orders, rc, cs)
    post_n = om[om["is_post_launch"] & om["is_night"]]
    sc_per_city = (
        stores[stores["night_flag"].str.lower().isin({"1", "true", "yes", "y", "t"})]
        .groupby("city")
        .size()
        * 56
        * float(cs["night_store_cost_per_store_per_night_inr"])
    )
    city_orders = post_n.groupby("city").size()
    assert int(city_orders.sum()) == results["q3"]["night_orders"]
    city_cm = ((post_n.groupby("city")["cm_before_store"].sum() - sc_per_city) / city_orders).sort_values()
    assert str(city_cm.index[0]) == results["q7"]["worst_city"]
    for city, val in city_cm.items():
        assert abs(float(val) - results["q7"]["city_night_cm"][city]) < TOL


def test_q8_repeat_rate():
    orders, _, _, _, _, _, results, _ = _load_inputs()
    post_n = orders[orders["is_post_launch"] & orders["is_night"]]
    counts = post_n.groupby("customer_id").size()
    n_cust = len(counts)
    n_rep = int((counts >= 2).sum())
    rate = 100.0 * n_rep / n_cust
    assert n_cust == results["q8"]["night_customers"]
    assert n_rep == results["q8"]["repeaters"]
    assert abs(rate - results["q8"]["repeat_rate_pct"]) < TOL


def test_q9_refund_rate():
    orders, refunds, _, _, _, _, results, _ = _load_inputs()
    post = orders[orders["is_post_launch"]]
    ref_j = refunds.merge(orders[["order_id", "is_night", "is_post_launch"]], on="order_id", how="inner")
    ref_j = ref_j[ref_j["is_post_launch"]]
    gmv_by_seg = post.groupby("is_night")["gmv"].sum()
    ref_by_seg = -ref_j.groupby("is_night")["refund_amount"].sum()
    night_rate = 100.0 * float(ref_by_seg.get(True, 0.0)) / float(gmv_by_seg[True])
    day_rate = 100.0 * float(ref_by_seg.get(False, 0.0)) / float(gmv_by_seg[False])
    assert abs(night_rate - results["q9"]["night_refund_rate_pct"]) < TOL
    assert abs(day_rate - results["q9"]["day_refund_rate_pct"]) < TOL


def test_q10_q11_from_phase1():
    _, _, _, _, _, _, results, p1 = _load_inputs()
    p1_map = dict(zip(p1["q_no"].astype(str), p1["answer"].astype(int)))
    assert int(results["q10"]) == p1_map["Q10"]
    assert int(results["q11"]) == p1_map["Q11"]


def test_q12_experiment():
    orders, _, _, ea, _, _, results, _ = _load_inputs()
    post_n = orders[orders["is_post_launch"] & orders["is_night"]]
    assigned = ea.groupby("exp_group")["customer_id"].nunique()
    joined = post_n.merge(ea[["customer_id", "exp_group"]], on="customer_id", how="inner")
    n_ord = joined.groupby("exp_group").size()
    free = float(n_ord["free_delivery"]) / float(assigned["free_delivery"])
    ctrl = float(n_ord["control"]) / float(assigned["control"])
    lift = (free - ctrl) / ctrl * 100.0
    assert abs(free - results["q12"]["free_delivery"]) < TOL
    assert abs(ctrl - results["q12"]["control"]) < TOL
    assert abs(lift - results["q12"]["lift_pct"]) < TOL


def test_m2_ties_and_answers_csv():
    m2_ov = pd.read_csv(OUT / "m2_overall.csv")
    m2_ct = pd.read_csv(OUT / "m2_by_city.csv")
    m2_hb = pd.read_csv(OUT / "m2_by_hour_band.csv")
    ans = pd.read_csv(OUT / "answers.csv")
    assert len(ans) == 12
    assert ans["answer"].notna().all()
    assert len(m2_hb) == 24
    assert int(m2_ct["orders"].sum()) == int(m2_ov["orders"].sum())
    assert abs(float(m2_ct["cm_total"].sum()) - float(m2_ov["cm_total"].sum())) < TOL
    assert int(m2_hb["orders"].sum()) == int(m2_ov["orders"].sum())
    assert abs(float(m2_hb["cm_total"].sum()) - float(m2_ov["cm_total"].sum())) < TOL
