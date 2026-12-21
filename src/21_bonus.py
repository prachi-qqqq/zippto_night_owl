"""Step 3.2: Bonus analyses — day-order halo (3.1) and 4-week night demand forecast (3.2)."""

import json

import numpy as np
import pandas as pd

from config import CLEAN, LAST_NIGHT_DATE, LAUNCH_IST, OUT, SEED

HALO_LABEL = (
    "Association, not causal. The randomised `day_orders` result is the causal evidence, "
    "and only for free delivery."
)
FORECAST_NOTE = "No trend or holiday effects are modelled."
B_HALO = 2000


def _order_bucket(n: int) -> str:
    if n == 1:
        return "1"
    if n == 2:
        return "2"
    if n <= 4:
        return "3-4"
    if n <= 9:
        return "5-9"
    return "10+"


def run_halo(orders: pd.DataFrame) -> dict[str, object]:
    print("[3.1] Running day-order halo analysis ...")
    pre = orders[~orders["is_post_launch"]]
    post = orders[orders["is_post_launch"]]

    # Pre-launch city (most frequent, tie alphabetical) and total pre-launch orders
    pre_city = (
        pre.groupby(["customer_id", "city"]).size().reset_index(name="n")
        .sort_values(["customer_id", "n", "city"], ascending=[True, False, True])
        .drop_duplicates("customer_id")[["customer_id", "city"]]
    )
    pre_total = pre.groupby("customer_id").size().rename("pre_orders")
    pre_day = pre[~pre["is_night"]].groupby("customer_id").size().rename("pre_day_orders")
    post_day = post[~post["is_night"]].groupby("customer_id").size().rename("post_day_orders")
    post_night = post[post["is_night"]].groupby("customer_id").size().rename("post_night_orders")

    cust = pre_city.merge(pre_total, on="customer_id", how="left")
    cust = cust.merge(pre_day, on="customer_id", how="left")
    cust = cust.merge(post_day, on="customer_id", how="left")
    cust = cust.merge(post_night, on="customer_id", how="left")
    for c in ["pre_day_orders", "post_day_orders", "post_night_orders"]:
        cust[c] = cust[c].fillna(0.0)

    cust["adopter"] = (cust["post_night_orders"] >= 1).astype(int)
    cust["outcome"] = (cust["post_day_orders"] - cust["pre_day_orders"]) / 8.0
    cust["bucket"] = cust["pre_orders"].astype(int).map(_order_bucket)
    cust["stratum"] = cust["city"].astype(str) + "|" + cust["bucket"]

    # Keep strata with both adopters and non-adopters
    counts = cust.groupby(["stratum", "adopter"]).size().unstack(fill_value=0)
    valid_strata = sorted(counts[(counts.get(0, 0) > 0) & (counts.get(1, 0) > 0)].index.tolist())
    used = cust[cust["stratum"].isin(valid_strata)].sort_values("customer_id").reset_index(drop=True)

    adopters_used = int((used["adopter"] == 1).sum())
    non_adopters_used = int((used["adopter"] == 0).sum())
    strata_used = len(valid_strata)

    # Pre-split arrays per stratum for fast bootstrap
    strata_data: list[tuple[np.ndarray, np.ndarray, float]] = []
    num_est = 0.0
    den_w = 0.0
    for st in valid_strata:
        s_df = used[used["stratum"] == st]
        a_vals = s_df.loc[s_df["adopter"] == 1, "outcome"].to_numpy(dtype=np.float64)
        n_vals = s_df.loc[s_df["adopter"] == 0, "outcome"].to_numpy(dtype=np.float64)
        w = float(len(a_vals))
        num_est += w * (float(a_vals.mean()) - float(n_vals.mean()))
        den_w += w
        strata_data.append((a_vals, n_vals, w))

    estimate = num_est / den_w

    rng = np.random.default_rng(SEED)
    boot_ests = np.empty(B_HALO, dtype=np.float64)
    for b in range(B_HALO):
        b_num = 0.0
        for a_vals, n_vals, w in strata_data:
            ia = rng.integers(0, len(a_vals), size=len(a_vals))
            in_ = rng.integers(0, len(n_vals), size=len(n_vals))
            b_num += w * (a_vals[ia].mean() - n_vals[in_].mean())
        boot_ests[b] = b_num / den_w

    ci_low, ci_high = np.percentile(boot_ests, [2.5, 97.5])
    halo_df = pd.DataFrame(
        [
            {
                "estimate": float(estimate),
                "ci_low": float(ci_low),
                "ci_high": float(ci_high),
                "adopters_used": adopters_used,
                "non_adopters_used": non_adopters_used,
                "strata_used": strata_used,
            }
        ]
    )
    halo_df.to_csv(OUT / "bonus_halo.csv", index=False)
    print(
        f"  Halo estimate={estimate:+.4f} orders/wk [{ci_low:+.4f}, {ci_high:+.4f}], "
        f"adopters={adopters_used:,}, non_adopters={non_adopters_used:,}, strata={strata_used}"
    )
    print(f"  Label: {HALO_LABEL}")
    return {
        "estimate": float(estimate),
        "ci_low": float(ci_low),
        "ci_high": float(ci_high),
        "adopters_used": adopters_used,
        "non_adopters_used": non_adopters_used,
        "strata_used": strata_used,
        "label": HALO_LABEL,
    }


def _weekday_mean_forecast(train: pd.Series, pred_dates: pd.DatetimeIndex) -> np.ndarray:
    """Mean of the same weekday over the last 4 weeks of training data."""
    last_date = train.index.max()
    window_start = last_date - pd.Timedelta(days=27)  # 28 days = 4 weeks inclusive
    recent = train[train.index >= window_start]
    wd_mean = recent.groupby(recent.index.dayofweek).mean()
    return np.array([float(wd_mean.loc[d.dayofweek]) for d in pred_dates], dtype=np.float64)


def run_forecast(orders: pd.DataFrame) -> dict[str, object]:
    print("[3.2] Running 4-week night demand forecast ...")
    post_night = orders[orders["is_post_launch"] & orders["is_night"]].copy()
    post_night["date"] = pd.to_datetime(post_night["order_date_ist"])

    all_dates = pd.date_range(start=pd.Timestamp(LAUNCH_IST).normalize(), end=pd.Timestamp(LAST_NIGHT_DATE), freq="D")
    assert len(all_dates) == 56

    cities = sorted(orders["city"].unique().tolist())
    daily_pivot = (
        post_night.groupby(["date", "city"]).size().unstack(fill_value=0)
        .reindex(all_dates, fill_value=0)
    )
    for c in cities:
        if c not in daily_pivot.columns:
            daily_pivot[c] = 0
    daily_pivot = daily_pivot[cities]

    # Backtest: first 6 weeks (42 days) -> last 2 weeks (14 days)
    train_bt = daily_pivot.iloc[:42]
    test_bt = daily_pivot.iloc[42:]
    assert len(train_bt) == 42 and len(test_bt) == 14

    bt_rows = []
    resid_std_by_city: dict[str, float] = {}
    total_abs_err = 0.0
    total_actual = 0.0

    for city in cities:
        preds = _weekday_mean_forecast(train_bt[city], test_bt.index)
        actuals = test_bt[city].to_numpy(dtype=np.float64)
        residuals = actuals - preds
        abs_err = float(np.abs(residuals).sum())
        sum_act = float(actuals.sum())
        wape = (abs_err / sum_act * 100.0) if sum_act > 0 else float("nan")
        rstd = float(np.std(residuals, ddof=1)) if len(residuals) > 1 else 0.0
        resid_std_by_city[city] = rstd
        total_abs_err += abs_err
        total_actual += sum_act
        bt_rows.append(
            {
                "city": city,
                "actual_sum": sum_act,
                "forecast_sum": float(preds.sum()),
                "abs_error_sum": abs_err,
                "wape_pct": wape,
                "residual_std": rstd,
            }
        )

    total_wape = (total_abs_err / total_actual * 100.0) if total_actual > 0 else float("nan")
    bt_rows.append(
        {
            "city": "TOTAL",
            "actual_sum": total_actual,
            "forecast_sum": float(sum(r["forecast_sum"] for r in bt_rows)),
            "abs_error_sum": total_abs_err,
            "wape_pct": total_wape,
            "residual_std": float("nan"),
        }
    )
    bt_df = pd.DataFrame(bt_rows)
    bt_df.to_csv(OUT / "bonus_backtest.csv", index=False)
    print(f"  Backtest TOTAL WAPE: {total_wape:.2f}%")
    for r in bt_rows[:-1]:
        print(f"    {r['city']:10s}: WAPE={r['wape_pct']:.2f}%, resid_std={r['residual_std']:.2f}")

    # Final forecast: train on all 8 weeks, predict 2026-11-23 .. 2026-12-20
    fc_dates = pd.date_range(start="2026-11-23", end="2026-12-20", freq="D")
    assert len(fc_dates) == 28

    fc_rows = []
    city_fc_totals: dict[str, float] = {}
    for city in cities:
        preds = _weekday_mean_forecast(daily_pivot[city], fc_dates)
        rstd = resid_std_by_city[city]
        lows = np.maximum(0.0, preds - 1.96 * rstd)
        highs = preds + 1.96 * rstd
        city_fc_totals[city] = float(preds.sum())
        for d, f, lo, hi in zip(fc_dates, preds, lows, highs):
            fc_rows.append(
                {
                    "city": city,
                    "date": d.strftime("%Y-%m-%d"),
                    "forecast": float(f),
                    "low": float(lo),
                    "high": float(hi),
                }
            )
    fc_df = pd.DataFrame(fc_rows)
    fc_df.to_csv(OUT / "bonus_forecast.csv", index=False)
    total_fc_28d = float(fc_df["forecast"].sum())
    print(f"  Final 4-week forecast total night orders: {total_fc_28d:,.1f}")
    print(f"  Note: {FORECAST_NOTE}")

    return {
        "backtest_total_wape_pct": float(total_wape),
        "backtest_city_wape_pct": {r["city"]: float(r["wape_pct"]) for r in bt_rows[:-1]},
        "forecast_4wk_total": total_fc_28d,
        "forecast_4wk_by_city": city_fc_totals,
        "forecast_start": "2026-11-23",
        "forecast_end": "2026-12-20",
        "note": FORECAST_NOTE,
    }


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    orders = pd.read_parquet(CLEAN / "orders_clean.parquet")
    halo_info = run_halo(orders)
    fc_info = run_forecast(orders)

    bonus = {"halo": halo_info, "forecast": fc_info}
    (OUT / "bonus.json").write_text(json.dumps(bonus, indent=2), encoding="utf-8")
    print("Wrote outputs/bonus.json")


if __name__ == "__main__":
    main()
