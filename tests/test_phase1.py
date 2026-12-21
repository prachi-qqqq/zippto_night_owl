"""Phase 1 acceptance tests (Section 7)."""

from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "raw"
CLEAN = ROOT / "data" / "clean"
OUT = ROOT / "outputs"


def _load_orders() -> pd.DataFrame:
    return pd.read_parquet(CLEAN / "orders_clean.parquet")


def test_orders_order_id_unique() -> None:
    orders = _load_orders()
    assert orders["order_id"].is_unique


def test_no_pre_launch_night_orders() -> None:
    orders = _load_orders()
    bad = orders["is_night"] & (~orders["is_post_launch"])
    assert int(bad.sum()) == 0


def test_hour_ist_and_is_night() -> None:
    orders = _load_orders()
    assert int(orders["hour_ist"].min()) == 0
    assert int(orders["hour_ist"].max()) == 23
    assert (orders["is_night"] == (orders["hour_ist"] < 4)).all()


def test_four_canonical_cities() -> None:
    orders = _load_orders()
    assert orders["city"].nunique() == 4


def test_placed_at_ist_bounds() -> None:
    orders = _load_orders()
    assert orders["placed_at_ist"].min() >= pd.Timestamp("2026-08-03 00:00:00")
    assert orders["placed_at_ist"].max() <= pd.Timestamp("2026-11-22 23:59:59")


def test_waterfall_adds_to_raw() -> None:
    raw = pd.read_csv(RAW / "orders.csv", usecols=[0], dtype=str)
    wf = pd.read_csv(OUT / "waterfall_rows.csv")
    n_raw = len(raw)
    assert int(wf.iloc[0]["rows_remaining"]) == n_raw
    total_removed = int(wf["rows_removed"].sum())
    final_remaining = int(wf.iloc[-1]["rows_remaining"])
    assert total_removed + final_remaining == n_raw


def test_answers_phase1_has_3_nonempty_rows() -> None:
    ans = pd.read_csv(OUT / "answers_phase1.csv")
    assert len(ans) == 3
    assert ans["answer"].notna().all()
    assert (ans["answer"].astype(str).str.strip() != "").all()


def test_refunds_order_id_in_orders() -> None:
    orders = _load_orders()
    refunds = pd.read_parquet(CLEAN / "refunds_clean.parquet")
    assert refunds["order_id"].isin(set(orders["order_id"])).all()
