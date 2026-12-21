"""Pure metric computation functions for the Zippto Night Owl dashboard (no Streamlit import)."""

import json
from pathlib import Path

import pandas as pd

DATA_DIR = Path(__file__).parent / "data"


def load_meta(data_dir: Path = DATA_DIR) -> dict:
    return json.loads((data_dir / "meta.json").read_text(encoding="utf-8"))


def load_cubes(data_dir: Path = DATA_DIR) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, dict]:
    orders_cube = pd.read_parquet(data_dir / "orders_cube.parquet")
    store_cost = pd.read_parquet(data_dir / "store_cost.parquet")
    user_cube = pd.read_parquet(data_dir / "user_cube.parquet")
    meta = load_meta(data_dir)
    return orders_cube, store_cost, user_cube, meta


def hour_band_from_hour(h: int) -> str:
    return f"{int(h):02d}-{int(h)+1:02d}"


def filter_data(
    orders_cube: pd.DataFrame,
    store_cost: pd.DataFrame,
    user_cube: pd.DataFrame,
    cities: list[str] | None = None,
    week_range: tuple[int, int] = (9, 16),
    hours: list[int] | None = None,
    exp_group: str = "All",
) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame, bool]:
    """Filter cubes according to sidebar controls.

    Returns (oc_f, sc_f, uc_f, include_store_cost).
    When exp_group != 'All', store cost cannot be split across experiment arms,
    so include_store_cost is False.
    """
    oc = orders_cube
    sc = store_cost
    uc = user_cube

    w_lo, w_hi = int(week_range[0]), int(week_range[1])
    oc = oc[(oc["week_overall"] >= w_lo) & (oc["week_overall"] <= w_hi)]
    sc = sc[(sc["week_overall"] >= w_lo) & (sc["week_overall"] <= w_hi)]
    uc = uc[(uc["week_overall"] >= w_lo) & (uc["week_overall"] <= w_hi)]

    if cities is not None:
        oc = oc[oc["city"].isin(cities)]
        sc = sc[sc["city"].isin(cities)]
        uc = uc[uc["city"].isin(cities)]

    if hours is not None:
        oc = oc[oc["hour_ist"].isin(hours)]
        sc = sc[sc["hour_ist"].isin(hours)]
        uc = uc[uc["hour_ist"].isin(hours)]

    include_store_cost = exp_group == "All"
    if not include_store_cost:
        oc = oc[oc["exp_group"] == exp_group]
        uc = uc[uc["exp_group"] == exp_group]
        sc = sc.iloc[0:0]

    return oc, sc, uc, include_store_cost


def compute_segment_kpis(
    oc: pd.DataFrame,
    sc: pd.DataFrame,
    uc: pd.DataFrame,
    gm_pct: float,
    include_store_cost: bool = True,
    segment: str = "Total",
) -> dict[str, float | int | None]:
    """Compute all KPIs for 'Total', 'Night' (hour_ist < 4), or 'Day' (hour_ist >= 4)."""
    if segment == "Night":
        oc_s = oc[oc["hour_ist"] < 4]
        sc_s = sc[sc["hour_ist"] < 4] if include_store_cost else sc.iloc[0:0]
    elif segment == "Day":
        oc_s = oc[oc["hour_ist"] >= 4]
        sc_s = sc.iloc[0:0]
    else:
        oc_s = oc
        sc_s = sc if include_store_cost else sc.iloc[0:0]

    orders = int(oc_s["orders"].sum())
    gmv = float(oc_s["gmv"].sum())
    gross_revenue = float(oc_s["gross_revenue"].sum())
    discount = float(oc_s["discount"].sum())
    delivery_fee = float(oc_s["delivery_fee"].sum())
    net_revenue = float(oc_s["net_revenue"].sum())
    rider_cost = float(oc_s["rider_cost"].sum())
    packaging = float(oc_s["packaging"].sum())
    cm_before_store = float(oc_s["cm_before_store"].sum())
    refunded = float(oc_s["refunded"].sum())
    ot_num = float(oc_s["on_time_num"].sum())
    ot_den = float(oc_s["on_time_den"].sum())

    store_cost_val = float(sc_s["store_cost"].sum()) if include_store_cost else 0.0
    cm_total = cm_before_store - store_cost_val

    night_orders = int(oc.loc[oc["hour_ist"] < 4, "orders"].sum())
    total_orders_all = int(oc["orders"].sum())
    night_share_pct = (100.0 * night_orders / total_orders_all) if total_orders_all > 0 else None

    aov = (gmv / orders) if orders > 0 else None
    on_time_pct = (100.0 * ot_num / ot_den) if ot_den > 0 else None
    cm_per_order = (cm_total / orders) if orders > 0 else None
    cm_after_refunds_per_order = ((cm_total - gm_pct * refunded) / orders) if orders > 0 else None
    refund_rate_pct = (100.0 * refunded / gmv) if gmv > 0 else None

    # Night repeat rate % from user_cube rows with hour_ist < 4 and week_overall >= 9
    uc_night = uc[(uc["hour_ist"] < 4) & (uc["week_overall"] >= 9)]
    if len(uc_night) > 0:
        user_orders = uc_night.groupby("user_key")["orders"].sum()
        n_users = len(user_orders)
        night_repeat_rate_pct = (100.0 * int((user_orders >= 2).sum()) / n_users) if n_users > 0 else None
    else:
        night_repeat_rate_pct = None

    return {
        "orders": orders,
        "gmv": gmv,
        "aov": aov,
        "night_share_pct": night_share_pct,
        "on_time_pct": on_time_pct,
        "gross_revenue": gross_revenue,
        "discount": discount,
        "delivery_fee": delivery_fee,
        "net_revenue": net_revenue,
        "rider_cost": rider_cost,
        "packaging": packaging,
        "cm_before_store": cm_before_store,
        "store_cost": store_cost_val,
        "cm_total": cm_total,
        "cm_per_order": cm_per_order,
        "refunded": refunded,
        "cm_after_refunds_per_order": cm_after_refunds_per_order,
        "refund_rate_pct": refund_rate_pct,
        "night_repeat_rate_pct": night_repeat_rate_pct,
    }


def compute_all_kpis(
    oc: pd.DataFrame,
    sc: pd.DataFrame,
    uc: pd.DataFrame,
    gm_pct: float,
    include_store_cost: bool = True,
) -> dict[str, dict[str, float | int | None]]:
    return {
        seg: compute_segment_kpis(oc, sc, uc, gm_pct, include_store_cost, segment=seg)
        for seg in ("Total", "Night", "Day")
    }


def compute_weekly_trend(oc: pd.DataFrame, sc: pd.DataFrame, include_store_cost: bool = True) -> pd.DataFrame:
    oc_w = oc.assign(segment=oc["hour_ist"].map(lambda h: "Night" if h < 4 else "Day"))
    grp = oc_w.groupby(["week_overall", "segment"], as_index=False).agg(
        orders=("orders", "sum"),
        gmv=("gmv", "sum"),
        cm_before_store=("cm_before_store", "sum"),
    )
    if include_store_cost and len(sc) > 0:
        sc_w = sc.groupby("week_overall", as_index=False)["store_cost"].sum()
        sc_w["segment"] = "Night"
        grp = grp.merge(sc_w, on=["week_overall", "segment"], how="left")
        grp["store_cost"] = grp["store_cost"].fillna(0.0)
    else:
        grp["store_cost"] = 0.0
    grp["cm_total"] = grp["cm_before_store"] - grp["store_cost"]
    grp["cm_per_order"] = grp.apply(lambda r: r["cm_total"] / r["orders"] if r["orders"] > 0 else float("nan"), axis=1)
    return grp.sort_values(["week_overall", "segment"]).reset_index(drop=True)


def compute_group_table(
    oc: pd.DataFrame,
    sc: pd.DataFrame,
    group_cols: list[str],
    include_store_cost: bool = True,
) -> pd.DataFrame:
    grp = oc.groupby(group_cols, as_index=False).agg(
        orders=("orders", "sum"),
        gmv=("gmv", "sum"),
        cm_before_store=("cm_before_store", "sum"),
    )
    if include_store_cost and len(sc) > 0:
        sc_g = sc.groupby(group_cols, as_index=False)["store_cost"].sum()
        grp = grp.merge(sc_g, on=group_cols, how="left")
        grp["store_cost"] = grp["store_cost"].fillna(0.0)
    else:
        grp["store_cost"] = 0.0
    grp["aov"] = grp.apply(lambda r: r["gmv"] / r["orders"] if r["orders"] > 0 else float("nan"), axis=1)
    grp["margin"] = grp["cm_before_store"] - grp["store_cost"]
    grp["margin_per_order"] = grp.apply(lambda r: r["margin"] / r["orders"] if r["orders"] > 0 else float("nan"), axis=1)
    return grp


def fmt_val(val: float | int | None, kind: str = "num") -> str:
    if val is None or pd.isna(val):
        return "n/a"
    if kind == "int":
        return f"{int(val):,}"
    if kind == "inr":
        return f"INR {float(val):,.2f}"
    if kind == "inr0":
        return f"INR {float(val):,.0f}"
    if kind == "pct":
        return f"{float(val):.2f}%"
    return f"{float(val):,.2f}"
