"""Phase 3 acceptance tests (Section 7)."""

import json
import subprocess
import sys
from pathlib import Path

import pandas as pd
from streamlit.testing.v1 import AppTest

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
OUT = ROOT / "outputs"
DASH = ROOT / "dashboard"
DASH_DATA = DASH / "data"
FIG_DIR = ROOT / "report" / "figures"
TOL = 1e-6

if str(DASH) not in sys.path:
    sys.path.insert(0, str(DASH))

from metrics import compute_all_kpis, compute_group_table, filter_data, load_cubes


def test_assignment_counts_match():
    ea = pd.read_csv(RAW / "experiment_assignment.csv")
    exp = json.loads((OUT / "experiment.json").read_text(encoding="utf-8"))
    assert exp["n_treat"] + exp["n_control"] == len(ea)


def test_night_orders_means_equal_q12():
    exp_res = pd.read_csv(OUT / "exp_results.csv")
    q12 = pd.read_csv(OUT / "q12_result.csv")
    no_row = exp_res[exp_res["metric"] == "night_orders"].iloc[0]
    q12_t = float(q12.loc[q12["exp_group"] == "free_delivery", "night_orders_per_assigned_user"].iloc[0])
    q12_c = float(q12.loc[q12["exp_group"] == "control", "night_orders_per_assigned_user"].iloc[0])
    assert abs(float(no_row["mean_treat"]) - q12_t) < 1e-9
    assert abs(float(no_row["mean_control"]) - q12_c) < 1e-9


def test_experiment_reproducible_byte_identical():
    before = (OUT / "exp_results.csv").read_bytes()
    proc = subprocess.run(
        [sys.executable, str(ROOT / "src" / "20_experiment.py")],
        cwd=str(ROOT / "src"),
        capture_output=True,
        text=True,
        timeout=180,
    )
    assert proc.returncode == 0, proc.stderr
    after = (OUT / "exp_results.csv").read_bytes()
    assert before == after


def test_no_pii_columns_in_dashboard_data():
    forbidden = {"customer_id", "order_id", "name", "email"}
    files = list(DASH_DATA.iterdir())
    assert len(files) > 0
    for p in files:
        if p.suffix == ".parquet":
            cols = set(pd.read_parquet(p).columns)
        elif p.suffix == ".csv":
            cols = set(pd.read_csv(p, nrows=0).columns)
        else:
            continue
        assert not (cols & forbidden), f"PII column found in {p.name}: {cols & forbidden}"


def test_metrics_default_filters_match_results():
    results = json.loads((OUT / "results.json").read_text(encoding="utf-8"))
    oc, sc, uc, meta = load_cubes(DASH_DATA)
    oc_f, sc_f, uc_f, inc_sc = filter_data(oc, sc, uc, cities=None, week_range=(9, 16), hours=None, exp_group="All")
    assert inc_sc is True
    kpis = compute_all_kpis(oc_f, sc_f, uc_f, float(meta["gm_pct"]), include_store_cost=inc_sc)

    assert kpis["Total"]["orders"] == results["q3"]["total_orders"]
    assert kpis["Night"]["orders"] == results["q3"]["night_orders"]
    assert abs(kpis["Night"]["cm_per_order"] - results["night_cm_per_order"]) < TOL
    assert abs(kpis["Day"]["cm_per_order"] - results["day_cm_per_order"]) < TOL
    assert abs(kpis["Night"]["night_repeat_rate_pct"] - results["q8"]["repeat_rate_pct"]) < TOL


def test_metrics_city_night_cm_matches_results():
    results = json.loads((OUT / "results.json").read_text(encoding="utf-8"))
    oc, sc, uc, _ = load_cubes(DASH_DATA)
    oc_f, sc_f, _, inc_sc = filter_data(
        oc, sc, uc, cities=None, week_range=(9, 16), hours=[0, 1, 2, 3], exp_group="All"
    )
    tbl = compute_group_table(oc_f, sc_f, ["city"], include_store_cost=inc_sc)
    expected = results["city_night_cm"]
    assert set(tbl["city"].tolist()) == set(expected.keys())
    for _, r in tbl.iterrows():
        assert abs(float(r["margin_per_order"]) - float(expected[r["city"]])) < TOL


def test_streamlit_app_runs_without_exception():
    at = AppTest.from_file(str(DASH / "app.py")).run(timeout=60)
    assert not at.exception, f"Default filters raised: {at.exception}"

    # Set experiment group selectbox in sidebar to 'control' and re-run
    exp_sb = [sb for sb in at.selectbox if sb.label == "Experiment group"][0]
    exp_sb.select("control").run(timeout=60)
    assert not at.exception, f"Control filter raised: {at.exception}"


def test_all_four_figures_exist():
    for name in ["waterfall_night.png", "cm_by_hour.png", "cm_by_city_night.png", "lift_by_week.png"]:
        p = FIG_DIR / name
        assert p.is_file() and p.stat().st_size > 1000, f"Missing or empty figure: {p}"
