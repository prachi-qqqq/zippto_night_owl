"""Step 3.1: Experiment readout (M4) — free delivery vs control."""

import json
import sys

import duckdb
import numpy as np
import pandas as pd
from scipy import stats
from statsmodels.stats.multitest import multipletests
from statsmodels.stats.proportion import proportions_ztest

from config import ALIASES, CLEAN, DB_PATH, DOCS, LAUNCH_IST, OUT, SEED
from utils import resolve_columns, write_blocker

B_BOOT = 10000
Z_95 = 1.959964


def md_table(headers: list[str], rows: list[list[object]]) -> str:
    def esc(val: object) -> str:
        if pd.isna(val):
            return ""
        if isinstance(val, float):
            return f"{val:.4f}"
        return str(val).replace("|", "\\|").replace("\n", " ").replace("\r", " ")

    lines = [
        "| " + " | ".join(str(h) for h in headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for r in rows:
        lines.append("| " + " | ".join(esc(v) for v in r) + " |")
    return "\n".join(lines)


def bootstrap_diff_and_rel(
    x_t: np.ndarray,
    x_c: np.ndarray,
    b_iters: int = B_BOOT,
    seed: int = SEED,
) -> tuple[float, float, float, float, float]:
    """Bootstrap percentile 95% CIs for diff and relative lift (%) without building a B x n matrix."""
    rng = np.random.default_rng(seed)
    n_t = len(x_t)
    n_c = len(x_c)
    mean_t = float(x_t.mean())
    mean_c = float(x_c.mean())
    diff_obs = mean_t - mean_c

    diffs = np.empty(b_iters, dtype=np.float64)
    mc_boot = np.empty(b_iters, dtype=np.float64)
    mt_boot = np.empty(b_iters, dtype=np.float64)

    for b in range(b_iters):
        idx_t = rng.integers(0, n_t, size=n_t)
        idx_c = rng.integers(0, n_c, size=n_c)
        mt = x_t[idx_t].mean()
        mc = x_c[idx_c].mean()
        mt_boot[b] = mt
        mc_boot[b] = mc
        diffs[b] = mt - mc

    ci_low, ci_high = np.percentile(diffs, [2.5, 97.5])
    if mean_c <= 0.0:
        rel_lift = float("nan")
        rel_ci_low = float("nan")
        rel_ci_high = float("nan")
    elif np.any(mc_boot <= 0.0):
        rel_lift = (diff_obs / mean_c) * 100.0
        rel_ci_low = float("nan")
        rel_ci_high = float("nan")
    else:
        rel_lift = (diff_obs / mean_c) * 100.0
        rel_arr = (mt_boot / mc_boot - 1.0) * 100.0
        rel_ci_low, rel_ci_high = np.percentile(rel_arr, [2.5, 97.5])

    return float(ci_low), float(ci_high), float(rel_lift), float(rel_ci_low), float(rel_ci_high)


def bootstrap_ratio_diff_and_rel(
    num_t: np.ndarray,
    den_t: np.ndarray,
    num_c: np.ndarray,
    den_c: np.ndarray,
    b_iters: int = B_BOOT,
    seed: int = SEED,
) -> tuple[float, float, float, float, float, float, float]:
    """Bootstrap percentile 95% CIs for ratio difference (AOV) and relative lift (%)."""
    rng = np.random.default_rng(seed)
    n_t = len(num_t)
    n_c = len(num_c)
    val_t = float(num_t.sum() / den_t.sum())
    val_c = float(num_c.sum() / den_c.sum())
    diff_obs = val_t - val_c

    diffs = np.empty(b_iters, dtype=np.float64)
    rt_boot = np.empty(b_iters, dtype=np.float64)
    rc_boot = np.empty(b_iters, dtype=np.float64)

    for b in range(b_iters):
        idx_t = rng.integers(0, n_t, size=n_t)
        idx_c = rng.integers(0, n_c, size=n_c)
        dt = den_t[idx_t].sum()
        dc = den_c[idx_c].sum()
        rt = num_t[idx_t].sum() / dt if dt > 0 else float("nan")
        rc = num_c[idx_c].sum() / dc if dc > 0 else float("nan")
        rt_boot[b] = rt
        rc_boot[b] = rc
        diffs[b] = rt - rc

    ci_low, ci_high = np.nanpercentile(diffs, [2.5, 97.5])
    if val_c <= 0.0:
        rel_lift = float("nan")
        rel_ci_low = float("nan")
        rel_ci_high = float("nan")
    elif np.any(np.isnan(rc_boot)) or np.any(rc_boot <= 0.0):
        rel_lift = (diff_obs / val_c) * 100.0
        rel_ci_low = float("nan")
        rel_ci_high = float("nan")
    else:
        rel_lift = (diff_obs / val_c) * 100.0
        rel_arr = (rt_boot / rc_boot - 1.0) * 100.0
        rel_ci_low, rel_ci_high = np.percentile(rel_arr, [2.5, 97.5])

    return val_t, val_c, float(ci_low), float(ci_high), float(rel_lift), float(rel_ci_low), float(rel_ci_high)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    DOCS.mkdir(parents=True, exist_ok=True)

    # ------------------------------------------------------------------
    # 2.1 Inputs and user table
    # ------------------------------------------------------------------
    print("[2.1] Loading experiment data ...")
    con = duckdb.connect(str(DB_PATH), read_only=True)
    assignment = con.execute("SELECT customer_id, exp_group FROM assignment ORDER BY customer_id").df()
    orders_margin = con.execute("SELECT * FROM orders_margin").df()
    refunds = con.execute("SELECT order_id, refund_amount FROM refunds_clean").df()
    con.close()

    customers_raw = pd.read_parquet(CLEAN / "customers_clean.parquet")
    c_req = resolve_columns(customers_raw.columns, ALIASES["customers"], required=True)
    c_opt = resolve_columns(customers_raw.columns, ALIASES["customers_optional"], required=False)
    customers = customers_raw.rename(columns={v: k for k, v in {**c_req, **c_opt}.items()}).copy()

    # Compute gm_pct and cm_adj per order
    gm_pct = float(orders_margin["gross_revenue"].sum() / orders_margin["gmv"].sum())
    ref_per_order = (-refunds.groupby("order_id")["refund_amount"].sum()).rename("refunded")
    om = orders_margin.merge(ref_per_order, on="order_id", how="left")
    om["refunded"] = om["refunded"].fillna(0.0)
    om["cm_adj"] = om["cm_before_store"] - gm_pct * om["refunded"]
    print(f"  gm_pct={gm_pct:.6f}, assigned_users={len(assignment):,}, orders={len(om):,}")

    # Integrity log
    n_treat = int((assignment["exp_group"] == "free_delivery").sum())
    n_control = int((assignment["exp_group"] == "control").sum())
    cust_ids_set = set(customers["customer_id"].astype(str))
    n_missing_cust = int((~assignment["customer_id"].astype(str).isin(cust_ids_set)).sum())
    integrity_df = pd.DataFrame(
        [
            {"check": "users_free_delivery", "value": n_treat},
            {"check": "users_control", "value": n_control},
            {"check": "users_total", "value": len(assignment)},
            {"check": "assigned_users_not_in_customers_clean", "value": n_missing_cust},
            {"check": "gm_pct_effective", "value": round(gm_pct, 8)},
        ]
    )
    integrity_df.to_csv(OUT / "exp_integrity.csv", index=False)
    print(f"  n_treat={n_treat:,}, n_control={n_control:,}, missing_in_customers={n_missing_cust}")

    # Build user table ordered strictly by customer_id ascending
    users = assignment.sort_values("customer_id").reset_index(drop=True).copy()

    # User city
    if "city" in customers.columns:
        users = users.merge(customers[["customer_id", "city"]], on="customer_id", how="left")
        users["city"] = users["city"].fillna("Unknown")
    else:
        city_counts = (
            om.groupby(["customer_id", "city"]).size().reset_index(name="n")
            .sort_values(["customer_id", "n", "city"], ascending=[True, False, True])
            .drop_duplicates("customer_id")[["customer_id", "city"]]
        )
        users = users.merge(city_counts, on="customer_id", how="left")
        users["city"] = users["city"].fillna("Unknown")

    # Signup date -> tenure_days if present
    has_signup = "signup_date" in customers.columns
    if has_signup:
        sd = customers[["customer_id", "signup_date"]].copy()
        sd["signup_dt"] = pd.to_datetime(sd["signup_date"], errors="coerce")
        sd["tenure_days"] = (pd.Timestamp(LAUNCH_IST).normalize() - sd["signup_dt"]).dt.days.astype(float)
        users = users.merge(sd[["customer_id", "tenure_days"]], on="customer_id", how="left")

    # ------------------------------------------------------------------
    # 2.2 Delivery fee check (was the treatment applied?)
    # ------------------------------------------------------------------
    print("[2.2] Running delivery fee check ...")
    post_om = om[om["is_post_launch"]].merge(assignment, on="customer_id", how="inner")
    post_om["segment"] = np.where(post_om["is_night"], "Night", "Day")
    post_om["is_zero_fee"] = post_om["delivery_fee"] == 0.0
    fee_df = (
        post_om.groupby(["exp_group", "segment"], as_index=False)
        .agg(
            orders=("order_id", "count"),
            share_zero_fee=("is_zero_fee", "mean"),
            avg_delivery_fee=("delivery_fee", "mean"),
        )
        .sort_values(["segment", "exp_group"], ascending=[False, True])
        .reset_index(drop=True)
    )
    fee_df.to_csv(OUT / "exp_fee_check.csv", index=False)

    avg_fee_night_treat = float(
        fee_df.loc[(fee_df["exp_group"] == "free_delivery") & (fee_df["segment"] == "Night"), "avg_delivery_fee"].iloc[0]
    )
    avg_fee_night_ctrl = float(
        fee_df.loc[(fee_df["exp_group"] == "control") & (fee_df["segment"] == "Night"), "avg_delivery_fee"].iloc[0]
    )
    ctrl_night_zero_fee_share = float(
        fee_df.loc[(fee_df["exp_group"] == "control") & (fee_df["segment"] == "Night"), "share_zero_fee"].iloc[0]
    )
    fee_check_ok = bool(avg_fee_night_treat < avg_fee_night_ctrl)
    print(
        f"  Night avg fee: free_delivery={avg_fee_night_treat:.2f}, control={avg_fee_night_ctrl:.2f}, "
        f"ctrl_zero_share={ctrl_night_zero_fee_share:.4f}, fee_check_ok={fee_check_ok}"
    )
    if not fee_check_ok:
        write_blocker(
            "Experiment delivery fee check failed",
            "src/20_experiment.py:2.2",
            f"avg_fee_night_treat={avg_fee_night_treat}, avg_fee_night_ctrl={avg_fee_night_ctrl}",
        )
        sys.exit(1)

    # ------------------------------------------------------------------
    # 2.3 Randomisation check -> outputs/exp_balance.csv
    # ------------------------------------------------------------------
    print("[2.3] Running randomisation & balance check ...")
    chi2_srm, srm_p = stats.chisquare([n_treat, n_control], f_exp=[len(users) / 2.0, len(users) / 2.0])
    srm_p = float(srm_p)
    srm_flag = bool(srm_p < 0.01)
    print(f"  SRM: chi2={chi2_srm:.4f}, p={srm_p:.6f}, srm_flag={srm_flag}")

    pre_om = om[~om["is_post_launch"]]
    pre_agg = pre_om.groupby("customer_id", as_index=False).agg(
        pre_orders=("order_id", "count"),
        pre_gmv=("gmv", "sum"),
        pre_discount=("discount", "sum"),
    )
    users = users.merge(pre_agg, on="customer_id", how="left")
    users["pre_orders"] = users["pre_orders"].fillna(0.0)
    users["pre_any_order"] = (users["pre_orders"] > 0).astype(float)
    users["pre_gmv"] = users["pre_gmv"].fillna(0.0)
    users["pre_discount"] = users["pre_discount"].fillna(0.0)

    is_t = users["exp_group"] == "free_delivery"
    is_c = users["exp_group"] == "control"

    cov_list = ["pre_orders", "pre_any_order", "pre_gmv", "pre_discount"]
    tenure_nulls = 0
    if has_signup:
        tenure_nulls = int(users["tenure_days"].isna().sum())
        cov_list.append("tenure_days")
        print(f"  tenure_days NULLs skipped: {tenure_nulls}")

    balance_rows: list[dict[str, object]] = []
    for cov in cov_list:
        vt = users.loc[is_t, cov].dropna().to_numpy(dtype=np.float64)
        vc = users.loc[is_c, cov].dropna().to_numpy(dtype=np.float64)
        mt, mc = float(vt.mean()), float(vc.mean())
        denom = float(np.sqrt((vt.var(ddof=1) + vc.var(ddof=1)) / 2.0))
        smd = 0.0 if denom == 0.0 else (mt - mc) / denom
        _, pval = stats.ttest_ind(vt, vc, equal_var=False)
        balance_rows.append(
            {
                "covariate": cov,
                "mean_treat": mt,
                "mean_control": mc,
                "smd": float(smd),
                "p_value": float(pval),
            }
        )

    # City indicators with single chi2_contingency p-value repeated on each city row
    cities_sorted = sorted(users["city"].unique().tolist())
    city_ct = pd.crosstab(users["city"], users["exp_group"])
    _, city_chi2_p, _, _ = stats.chi2_contingency(city_ct)
    city_chi2_p = float(city_chi2_p)
    for city in cities_sorted:
        ind = (users["city"] == city).astype(float)
        vt = ind.loc[is_t].to_numpy(dtype=np.float64)
        vc = ind.loc[is_c].to_numpy(dtype=np.float64)
        mt, mc = float(vt.mean()), float(vc.mean())
        denom = float(np.sqrt((vt.var(ddof=1) + vc.var(ddof=1)) / 2.0))
        smd = 0.0 if denom == 0.0 else (mt - mc) / denom
        balance_rows.append(
            {
                "covariate": f"city_{city}",
                "mean_treat": mt,
                "mean_control": mc,
                "smd": float(smd),
                "p_value": city_chi2_p,
            }
        )

    balance_df = pd.DataFrame(balance_rows)
    balance_df.to_csv(OUT / "exp_balance.csv", index=False)
    max_abs_smd = float(balance_df["smd"].abs().max())
    balance_flag = bool((balance_df["smd"].abs() > 0.1).any())
    experiment_valid = bool((not srm_flag) and (not balance_flag))
    print(f"  max_abs_smd={max_abs_smd:.5f}, balance_flag={balance_flag}, experiment_valid={experiment_valid}")

    # ------------------------------------------------------------------
    # 2.4 Post-launch outcomes per assigned user
    # ------------------------------------------------------------------
    print("[2.4] Aggregating post-launch outcomes per user ...")
    post_all = om[om["is_post_launch"]].copy()
    post_all["is_night_int"] = post_all["is_night"].astype(int)
    post_all["is_day_int"] = (~post_all["is_night"]).astype(int)
    post_all["night_gmv_val"] = np.where(post_all["is_night"], post_all["gmv"], 0.0)
    post_all["night_cm_val"] = np.where(post_all["is_night"], post_all["cm_adj"], 0.0)

    out_agg = post_all.groupby("customer_id", as_index=False).agg(
        night_orders=("is_night_int", "sum"),
        total_cm_adj=("cm_adj", "sum"),
        total_orders=("order_id", "count"),
        day_orders=("is_day_int", "sum"),
        night_gmv=("night_gmv_val", "sum"),
        night_cm_adj=("night_cm_val", "sum"),
    )
    users = users.merge(out_agg, on="customer_id", how="left")
    for c in ["night_orders", "total_cm_adj", "total_orders", "day_orders", "night_gmv", "night_cm_adj"]:
        users[c] = users[c].fillna(0.0)
    users["night_converted"] = (users["night_orders"] >= 1).astype(float)

    # ------------------------------------------------------------------
    # 2.5 Statistics -> outputs/exp_results.csv (B=10000 bootstrap)
    # ------------------------------------------------------------------
    print(f"[2.5] Computing experiment statistics (B={B_BOOT:,} bootstrap per metric) ...")
    metric_specs = [
        ("night_orders", "primary_growth"),
        ("total_cm_adj", "primary_economic"),
        ("night_converted", "secondary"),
        ("total_orders", "secondary"),
        ("day_orders", "guardrail"),
        ("night_gmv", "secondary"),
        ("night_cm_adj", "secondary"),
    ]

    result_rows: list[dict[str, object]] = []
    for metric, role in metric_specs:
        xt = users.loc[is_t, metric].to_numpy(dtype=np.float64)
        xc = users.loc[is_c, metric].to_numpy(dtype=np.float64)
        mt = float(xt.mean())
        mc = float(xc.mean())
        diff = mt - mc

        if metric == "night_converted":
            count = np.array([xt.sum(), xc.sum()])
            nobs = np.array([n_treat, n_control])
            _, pval = proportions_ztest(count, nobs)
            se = float(np.sqrt(mt * (1.0 - mt) / n_treat + mc * (1.0 - mc) / n_control))
            ci_low = diff - Z_95 * se
            ci_high = diff + Z_95 * se
            rel_lift = (diff / mc * 100.0) if mc > 0 else float("nan")
            # Relative CI using bootstrap for consistency or delta; spec says proportion ztest + diff CI
            # Use same rng loop bootstrap for rel CI to match exact contract safely
            _, _, rel_lift_b, rel_ci_low, rel_ci_high = bootstrap_diff_and_rel(xt, xc, B_BOOT, SEED)
            rel_lift = rel_lift_b if mc > 0 else float("nan")
            test_name = "proportions_ztest + wald_ci"
        else:
            _, pval = stats.ttest_ind(xt, xc, equal_var=False)
            ci_low, ci_high, rel_lift, rel_ci_low, rel_ci_high = bootstrap_diff_and_rel(xt, xc, B_BOOT, SEED)
            test_name = f"welch_t + bootstrap_{B_BOOT}"

        result_rows.append(
            {
                "metric": metric,
                "role": role,
                "n_treat": n_treat,
                "n_control": n_control,
                "mean_treat": mt,
                "mean_control": mc,
                "diff": diff,
                "ci_low": ci_low,
                "ci_high": ci_high,
                "rel_lift_pct": rel_lift,
                "rel_ci_low": rel_ci_low,
                "rel_ci_high": rel_ci_high,
                "p_value": float(pval),
                "p_holm": float("nan"),
                "test": test_name,
            }
        )
        print(f"  {metric:18s}: treat={mt:.4f}, ctrl={mc:.4f}, diff={diff:+.4f} [{ci_low:+.4f}, {ci_high:+.4f}], p={float(pval):.4g}")

    # Extra row: night_aov (group ratio sum(night_gmv)/sum(night_orders), bootstrap CI, no p_value)
    ngmv_t = users.loc[is_t, "night_gmv"].to_numpy(dtype=np.float64)
    nord_t = users.loc[is_t, "night_orders"].to_numpy(dtype=np.float64)
    ngmv_c = users.loc[is_c, "night_gmv"].to_numpy(dtype=np.float64)
    nord_c = users.loc[is_c, "night_orders"].to_numpy(dtype=np.float64)
    aov_t, aov_c, aov_lo, aov_hi, aov_rel, aov_rlo, aov_rhi = bootstrap_ratio_diff_and_rel(
        ngmv_t, nord_t, ngmv_c, nord_c, B_BOOT, SEED
    )
    result_rows.append(
        {
            "metric": "night_aov",
            "role": "secondary",
            "n_treat": n_treat,
            "n_control": n_control,
            "mean_treat": aov_t,
            "mean_control": aov_c,
            "diff": aov_t - aov_c,
            "ci_low": aov_lo,
            "ci_high": aov_hi,
            "rel_lift_pct": aov_rel,
            "rel_ci_low": aov_rlo,
            "rel_ci_high": aov_rhi,
            "p_value": float("nan"),
            "p_holm": float("nan"),
            "test": f"ratio_bootstrap_{B_BOOT}",
        }
    )
    print(f"  {'night_aov':18s}: treat={aov_t:.2f}, ctrl={aov_c:.2f}, diff={aov_t-aov_c:+.2f} [{aov_lo:+.2f}, {aov_hi:+.2f}]")

    results_df = pd.DataFrame(result_rows)

    # Holm correction over all secondary and guardrail rows that have a p-value
    holm_mask = results_df["role"].isin(["secondary", "guardrail"]) & results_df["p_value"].notna()
    _, p_holm_vals, _, _ = multipletests(results_df.loc[holm_mask, "p_value"].to_numpy(), method="holm")
    results_df.loc[holm_mask, "p_holm"] = p_holm_vals
    results_df.to_csv(OUT / "exp_results.csv", index=False)

    # Assert night_orders means equal Q12 within 1e-9
    q12_df = pd.read_csv(OUT / "q12_result.csv")
    q12_t = float(q12_df.loc[q12_df["exp_group"] == "free_delivery", "night_orders_per_assigned_user"].iloc[0])
    q12_c = float(q12_df.loc[q12_df["exp_group"] == "control", "night_orders_per_assigned_user"].iloc[0])
    no_row = results_df.loc[results_df["metric"] == "night_orders"].iloc[0]
    assert abs(float(no_row["mean_treat"]) - q12_t) < 1e-9, f"night_orders treat mismatch: {no_row['mean_treat']} != {q12_t}"
    assert abs(float(no_row["mean_control"]) - q12_c) < 1e-9, f"night_orders ctrl mismatch: {no_row['mean_control']} != {q12_c}"

    # ------------------------------------------------------------------
    # 2.6 Novelty effect -> outputs/exp_weekly.csv
    # ------------------------------------------------------------------
    print("[2.6] Checking novelty effect across weeks 1..8 ...")
    post_night = post_all[post_all["is_night"]]
    wk_counts = post_night.groupby(["customer_id", "week_since_launch"]).size().unstack(fill_value=0)
    wk_full = users[["customer_id", "exp_group"]].merge(wk_counts, on="customer_id", how="left")
    weekly_rows = []
    for wk in range(1, 9):
        if wk in wk_full.columns:
            col_vals = wk_full[wk].fillna(0.0).to_numpy(dtype=np.float64)
        else:
            col_vals = np.zeros(len(wk_full), dtype=np.float64)
        vt = col_vals[is_t.to_numpy()]
        vc = col_vals[is_c.to_numpy()]
        mt, mc = float(vt.mean()), float(vc.mean())
        diff = mt - mc
        se = float(np.sqrt(vt.var(ddof=1) / n_treat + vc.var(ddof=1) / n_control))
        lift_pct = (diff / mc * 100.0) if mc > 0 else float("nan")
        weekly_rows.append(
            {
                "week": wk,
                "mean_treat": mt,
                "mean_control": mc,
                "diff": diff,
                "ci_low": diff - Z_95 * se,
                "ci_high": diff + Z_95 * se,
                "lift_pct": lift_pct,
            }
        )
    weekly_df = pd.DataFrame(weekly_rows)
    weekly_df.to_csv(OUT / "exp_weekly.csv", index=False)

    # Early (weeks 1-2) vs Late (weeks 7-8)
    early = sum((wk_full[w].fillna(0.0).to_numpy(dtype=np.float64) if w in wk_full.columns else 0.0) for w in [1, 2])
    late = sum((wk_full[w].fillna(0.0).to_numpy(dtype=np.float64) if w in wk_full.columns else 0.0) for w in [7, 8])
    early_t, early_c = float(early[is_t.to_numpy()].mean()), float(early[is_c.to_numpy()].mean())
    late_t, late_c = float(late[is_t.to_numpy()].mean()), float(late[is_c.to_numpy()].mean())
    lift_early = (early_t - early_c) / early_c * 100.0 if early_c > 0 else float("nan")
    lift_late = (late_t - late_c) / late_c * 100.0 if late_c > 0 else float("nan")
    d_user = late - early
    _, novelty_p = stats.ttest_ind(d_user[is_t.to_numpy()], d_user[is_c.to_numpy()], equal_var=False)
    novelty_p = float(novelty_p)
    novelty_flag = bool((lift_early > 0) and (lift_late < 0.5 * lift_early))
    print(f"  lift_early={lift_early:.2f}%, lift_late={lift_late:.2f}%, novelty_p={novelty_p:.4g}, novelty_flag={novelty_flag}")

    # ------------------------------------------------------------------
    # 2.7 By city (exploratory) -> outputs/exp_by_city.csv
    # ------------------------------------------------------------------
    print("[2.7] Running exploratory city breakdown ...")
    city_rows = []
    for city in cities_sorted:
        cu = users[users["city"] == city]
        ct = cu["exp_group"] == "free_delivery"
        cc = cu["exp_group"] == "control"
        nt_c = int(ct.sum())
        nc_c = int(cc.sum())
        for metric in ["night_orders", "total_cm_adj"]:
            xt = cu.loc[ct, metric].to_numpy(dtype=np.float64)
            xc = cu.loc[cc, metric].to_numpy(dtype=np.float64)
            mt, mc = float(xt.mean()), float(xc.mean())
            diff = mt - mc
            _, pval = stats.ttest_ind(xt, xc, equal_var=False)
            ci_low, ci_high, _, _, _ = bootstrap_diff_and_rel(xt, xc, B_BOOT, SEED)
            city_rows.append(
                {
                    "city": city,
                    "metric": metric,
                    "n_treat": nt_c,
                    "n_control": nc_c,
                    "mean_treat": mt,
                    "mean_control": mc,
                    "diff": diff,
                    "ci_low": ci_low,
                    "ci_high": ci_high,
                    "p_value": float(pval),
                }
            )
    city_df = pd.DataFrame(city_rows)
    _, p_holm_city, _, _ = multipletests(city_df["p_value"].to_numpy(), method="holm")
    city_df["p_holm"] = p_holm_city
    city_df.to_csv(OUT / "exp_by_city.csv", index=False)

    # ------------------------------------------------------------------
    # 2.8 Verdict -> outputs/experiment.json & docs/experiment_readout.md
    # ------------------------------------------------------------------
    cm_row = results_df.loc[results_df["metric"] == "total_cm_adj"].iloc[0]
    day_row = results_df.loc[results_df["metric"] == "day_orders"].iloc[0]

    if float(no_row["ci_low"]) > 0:
        growth_verdict = "UP"
    elif float(no_row["ci_high"]) < 0:
        growth_verdict = "DOWN"
    else:
        growth_verdict = "NOT_PROVEN"

    if float(cm_row["ci_low"]) > 0:
        economic_verdict = "PROFITABLE"
    elif float(cm_row["ci_high"]) < 0:
        economic_verdict = "LOSS"
    else:
        economic_verdict = "INCONCLUSIVE"

    experiment_json = {
        "n_treat": n_treat,
        "n_control": n_control,
        "srm_p": srm_p,
        "srm_flag": srm_flag,
        "max_abs_smd": max_abs_smd,
        "balance_flag": balance_flag,
        "experiment_valid": experiment_valid,
        "fee_check_ok": fee_check_ok,
        "control_night_zero_fee_share": ctrl_night_zero_fee_share,
        "night_orders_diff": float(no_row["diff"]),
        "night_orders_ci_low": float(no_row["ci_low"]),
        "night_orders_ci_high": float(no_row["ci_high"]),
        "night_orders_rel_lift_pct": float(no_row["rel_lift_pct"]),
        "night_orders_p": float(no_row["p_value"]),
        "total_cm_diff": float(cm_row["diff"]),
        "total_cm_ci_low": float(cm_row["ci_low"]),
        "total_cm_ci_high": float(cm_row["ci_high"]),
        "total_cm_p": float(cm_row["p_value"]),
        "day_orders_diff": float(day_row["diff"]),
        "day_orders_ci_low": float(day_row["ci_low"]),
        "day_orders_ci_high": float(day_row["ci_high"]),
        "day_orders_p_holm": float(day_row["p_holm"]),
        "lift_early": float(lift_early),
        "lift_late": float(lift_late),
        "novelty_p": novelty_p,
        "novelty_flag": novelty_flag,
        "growth_verdict": growth_verdict,
        "economic_verdict": economic_verdict,
    }
    (OUT / "experiment.json").write_text(json.dumps(experiment_json, indent=2), encoding="utf-8")

    # docs/experiment_readout.md
    readout_lines = [
        "# Experiment Readout (M4): Night Free Delivery vs Control",
        "",
        f"- **Growth verdict:** `{growth_verdict}`",
        f"- **Economic verdict:** `{economic_verdict}`",
        f"- **Experiment valid:** `{experiment_valid}` (SRM flag: `{srm_flag}`, Balance flag: `{balance_flag}`)",
        "",
        "## Randomisation",
        "",
        f"- Assigned users: `free_delivery = {n_treat:,}`, `control = {n_control:,}` (total `{len(users):,}`).",
        f"- SRM chi-square test (50/50): `p = {srm_p:.6f}`, `srm_flag = {srm_flag}`.",
        f"- Max |SMD| across pre-launch covariates & city indicators: `{max_abs_smd:.5f}`, `balance_flag = {balance_flag}`.",
        f"- `tenure_days` NULLs skipped: `{tenure_nulls}`." if has_signup else "- No `signup_date` column found.",
        "",
        md_table(list(balance_df.columns), balance_df.values.tolist()),
        "",
        "## Fee check",
        "",
        f"- `fee_check_ok = {fee_check_ok}` (free_delivery night avg fee `{avg_fee_night_treat:.2f}` < control `{avg_fee_night_ctrl:.2f}`; control night zero-fee share = `{ctrl_night_zero_fee_share:.4f}`).",
        "",
        md_table(list(fee_df.columns), fee_df.values.tolist()),
        "",
        "## Results table",
        "",
        md_table(list(results_df.columns), results_df.values.tolist()),
        "",
        "## Novelty",
        "",
        f"- Weeks 1-2 relative lift (`lift_early`): `{lift_early:.2f}%`",
        f"- Weeks 7-8 relative lift (`lift_late`): `{lift_late:.2f}%`",
        f"- Welch t-test on per-user delta `(wk 7-8) - (wk 1-2)`: `p = {novelty_p:.6f}`",
        f"- `novelty_flag = {novelty_flag}`",
        "",
        md_table(list(weekly_df.columns), weekly_df.values.tolist()),
        "",
        "## By city (exploratory)",
        "",
        "_Exploratory breakdown only; Holm-adjusted across all rows below; never changes the overall verdict._",
        "",
        md_table(list(city_df.columns), city_df.values.tolist()),
        "",
        "## Limits",
        "",
        "- The test has 8 weeks of data; long-run behaviour is unknown.",
        "- Night store cost is fixed and not allocated to users.",
        "- Users may share households or devices, so some contamination is possible.",
        "- City results are exploratory.",
        "",
    ]
    (DOCS / "experiment_readout.md").write_text("\n".join(readout_lines), encoding="utf-8")

    print("\n=== EXPERIMENT VERDICT ===")
    print(json.dumps(experiment_json, indent=2))


if __name__ == "__main__":
    main()
