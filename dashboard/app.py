"""Streamlit Dashboard (M5) — Zippto Night Owl."""

import json
import sys
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import streamlit as st

DASH_DIR = Path(__file__).parent
DATA_DIR = DASH_DIR / "data"
if str(DASH_DIR) not in sys.path:
    sys.path.insert(0, str(DASH_DIR))

from metrics import (
    compute_all_kpis,
    compute_group_table,
    compute_weekly_trend,
    filter_data,
    fmt_val,
    hour_band_from_hour,
    load_cubes,
)

st.set_page_config(page_title="Zippto Night Owl", layout="wide")


@st.cache_data
def get_cubes():
    return load_cubes(DATA_DIR)


@st.cache_data
def get_csv(name: str) -> pd.DataFrame:
    return pd.read_csv(DATA_DIR / name)


@st.cache_data
def get_json(name: str) -> dict:
    return json.loads((DATA_DIR / name).read_text(encoding="utf-8"))


def _style_negative_red(val):
    if pd.isna(val):
        return ""
    try:
        return "color: #d62728; font-weight: bold" if float(val) < 0 else ""
    except (TypeError, ValueError):
        return ""


def _make_waterfall(k: dict, title: str) -> go.Figure:
    n = k["orders"]
    if not n:
        fig = go.Figure()
        fig.update_layout(title=f"{title} (n/a — no orders)")
        return fig

    steps = [
        ("GMV", "absolute", k["gmv"] / n),
        ("Gross margin adj.", "relative", (k["gross_revenue"] - k["gmv"]) / n),
        ("Gross revenue", "total", k["gross_revenue"] / n),
        ("Discounts", "relative", -k["discount"] / n),
        ("Delivery fees", "relative", k["delivery_fee"] / n),
        ("Net revenue", "total", k["net_revenue"] / n),
        ("Rider cost", "relative", -k["rider_cost"] / n),
        ("Packaging", "relative", -k["packaging"] / n),
        ("Night store cost", "relative", -k["store_cost"] / n),
        ("Contribution margin", "total", k["cm_total"] / n),
    ]
    fig = go.Figure(
        go.Waterfall(
            orientation="v",
            measure=[s[1] for s in steps],
            x=[s[0] for s in steps],
            y=[s[2] for s in steps],
            text=[f"{s[2]:,.1f}" for s in steps],
            textposition="outside",
            connector={"line": {"color": "#888888"}},
            decreasing={"marker": {"color": "#d62728"}},
            increasing={"marker": {"color": "#2ca02c"}},
            totals={"marker": {"color": "#1f77b4"}},
        )
    )
    fig.update_layout(title=title, yaxis_title="INR / order", height=420, margin=dict(t=50, b=80))
    return fig


def main() -> None:
    st.title("Zippto Night Owl: Unit Economics & Experiment Dashboard")
    orders_cube, store_cost, user_cube, meta = get_cubes()
    gm_pct = float(meta["gm_pct"])

    # Sidebar filters (Section 6.1)
    st.sidebar.header("Filters")
    all_cities = sorted(orders_cube["city"].unique().tolist())
    sel_cities = st.sidebar.multiselect("City", options=all_cities, default=all_cities)

    sel_weeks = st.sidebar.slider("Week", min_value=1, max_value=16, value=(9, 16))
    st.sidebar.caption("Weeks 9-16 = since launch")

    all_bands = [hour_band_from_hour(h) for h in range(24)]
    band_to_hour = {hour_band_from_hour(h): h for h in range(24)}
    sel_bands = st.sidebar.multiselect("Hour band", options=all_bands, default=all_bands)
    sel_hours = [band_to_hour[b] for b in sel_bands]

    sel_exp = st.sidebar.selectbox("Experiment group", options=["All", "free_delivery", "control"], index=0)

    oc_f, sc_f, uc_f, include_store_cost = filter_data(
        orders_cube, store_cost, user_cube,
        cities=sel_cities, week_range=sel_weeks, hours=sel_hours, exp_group=sel_exp,
    )
    kpis = compute_all_kpis(oc_f, sc_f, uc_f, gm_pct, include_store_cost=include_store_cost)

    margin_label = "Margin / order" if include_store_cost else "Margin / order (before store cost)"
    if not include_store_cost:
        st.info(
            "Experiment group filter is active: fixed night store cost cannot be split across arms, "
            "so margin figures show **margin before store cost**."
        )

    tabs = st.tabs(
        ["Overview", "Drilldown", "Unit economics", "Experiment", "12 questions", "Data quality", "Bonus"]
    )

    # ------------------------------------------------------------------
    # Tab 1: Overview
    # ------------------------------------------------------------------
    with tabs[0]:
        st.subheader("Key Metrics (Total / Night / Day)")
        cols = st.columns(3)
        for col, seg in zip(cols, ["Total", "Night", "Day"]):
            k = kpis[seg]
            with col:
                st.markdown(f"### {seg}")
                st.metric("Orders", fmt_val(k["orders"], "int"))
                st.metric("GMV", fmt_val(k["gmv"], "inr0"))
                st.metric("AOV", fmt_val(k["aov"], "inr"))
                if seg == "Total":
                    st.metric("Night share %", fmt_val(k["night_share_pct"], "pct"))
                st.metric("On-time %", fmt_val(k["on_time_pct"], "pct"))
                st.metric(margin_label, fmt_val(k["cm_per_order"], "inr"))
                st.metric(
                    "Margin / order (after refunds)" if include_store_cost else "Margin / order (before store, after refunds)",
                    fmt_val(k["cm_after_refunds_per_order"], "inr"),
                )
                st.metric("Refund rate %", fmt_val(k["refund_rate_pct"], "pct"))
                if seg in ("Total", "Night"):
                    st.metric("Night repeat rate %", fmt_val(k["night_repeat_rate_pct"], "pct"))

        st.subheader("Weekly Trend: Orders & Margin per Order (Night vs Day)")
        wt = compute_weekly_trend(oc_f, sc_f, include_store_cost=include_store_cost)
        if len(wt) > 0:
            c1, c2 = st.columns(2)
            with c1:
                fig_o = go.Figure()
                for seg, color in [("Night", "#d62728"), ("Day", "#1f77b4")]:
                    sub = wt[wt["segment"] == seg]
                    fig_o.add_trace(go.Scatter(x=sub["week_overall"], y=sub["orders"], mode="lines+markers", name=seg, line=dict(color=color)))
                fig_o.update_layout(title="Orders by Week", xaxis_title="Week (overall)", yaxis_title="Orders", height=360)
                st.plotly_chart(fig_o, use_container_width=True)
            with c2:
                fig_m = go.Figure()
                for seg, color in [("Night", "#d62728"), ("Day", "#1f77b4")]:
                    sub = wt[wt["segment"] == seg]
                    fig_m.add_trace(go.Scatter(x=sub["week_overall"], y=sub["cm_per_order"], mode="lines+markers", name=seg, line=dict(color=color)))
                fig_m.add_hline(y=0, line_dash="dash", line_color="#444444")
                fig_m.update_layout(title=f"{margin_label} by Week", xaxis_title="Week (overall)", yaxis_title="INR / order", height=360)
                st.plotly_chart(fig_m, use_container_width=True)
        else:
            st.write("No data for the selected filters.")

    # ------------------------------------------------------------------
    # Tab 2: Drilldown (City -> Hour band -> Store)
    # ------------------------------------------------------------------
    with tabs[1]:
        st.subheader("Drilldown: City → Hour Band → Store")
        show_cols = ["orders", "gmv", "aov", "margin", "margin_per_order"]

        city_tbl = compute_group_table(oc_f, sc_f, ["city"], include_store_cost=include_store_cost)
        st.markdown("#### 1. By City")
        st.dataframe(
            city_tbl[["city"] + show_cols].style.map(_style_negative_red, subset=["margin", "margin_per_order"]),
            use_container_width=True,
        )

        if len(city_tbl) > 0:
            dd_city = st.selectbox("Select city to drill into hour bands", options=sorted(city_tbl["city"].tolist()))
            oc_c = oc_f[oc_f["city"] == dd_city].assign(hour_band=lambda d: d["hour_ist"].map(hour_band_from_hour))
            sc_c = sc_f[sc_f["city"] == dd_city].assign(hour_band=lambda d: d["hour_ist"].map(hour_band_from_hour))
            hb_tbl = compute_group_table(oc_c, sc_c, ["hour_band"], include_store_cost=include_store_cost).sort_values("hour_band")
            st.markdown(f"#### 2. Hour Bands in {dd_city}")
            st.dataframe(
                hb_tbl[["hour_band"] + show_cols].style.map(_style_negative_red, subset=["margin", "margin_per_order"]),
                use_container_width=True,
            )

            if len(hb_tbl) > 0:
                dd_band = st.selectbox("Select hour band to drill into stores", options=hb_tbl["hour_band"].tolist())
                oc_s = oc_c[oc_c["hour_band"] == dd_band]
                sc_s = sc_c[sc_c["hour_band"] == dd_band]
                st_tbl = compute_group_table(oc_s, sc_s, ["store_id"], include_store_cost=include_store_cost).sort_values("margin_per_order")
                st.markdown(f"#### 3. Stores in {dd_city} ({dd_band})")
                st.dataframe(
                    st_tbl[["store_id"] + show_cols].style.map(_style_negative_red, subset=["margin", "margin_per_order"]),
                    use_container_width=True,
                )

    # ------------------------------------------------------------------
    # Tab 3: Unit economics
    # ------------------------------------------------------------------
    with tabs[2]:
        st.subheader("Unit Economics Waterfalls (Filtered Data)")
        c1, c2 = st.columns(2)
        with c1:
            st.plotly_chart(_make_waterfall(kpis["Night"], f"Night {margin_label} Waterfall"), use_container_width=True)
        with c2:
            st.plotly_chart(_make_waterfall(kpis["Day"], f"Day {margin_label} Waterfall"), use_container_width=True)

        st.subheader(f"{margin_label} by Hour Band")
        oc_hb = oc_f.assign(hour_band=lambda d: d["hour_ist"].map(hour_band_from_hour))
        sc_hb = sc_f.assign(hour_band=lambda d: d["hour_ist"].map(hour_band_from_hour))
        hb_chart = compute_group_table(oc_hb, sc_hb, ["hour_band"], include_store_cost=include_store_cost).sort_values("hour_band")
        if len(hb_chart) > 0:
            colors = ["#d62728" if v < 0 else "#1f77b4" for v in hb_chart["margin_per_order"].fillna(0.0)]
            fig_hb = go.Figure(go.Bar(x=hb_chart["hour_band"], y=hb_chart["margin_per_order"], marker_color=colors))
            fig_hb.add_hline(y=0, line_color="#222222")
            fig_hb.update_layout(xaxis_title="Hour Band (IST)", yaxis_title="INR / order", height=380)
            st.plotly_chart(fig_hb, use_container_width=True)

    # ------------------------------------------------------------------
    # Tab 4: Experiment
    # ------------------------------------------------------------------
    with tabs[3]:
        st.subheader("Experiment Readout: Free Delivery vs Control")
        st.caption("Uses the full experiment window; sidebar filters do not apply.")
        exp_json = get_json("experiment.json")
        c1, c2, c3, c4 = st.columns(4)
        c1.metric("Growth verdict", exp_json["growth_verdict"])
        c2.metric("Economic verdict", exp_json["economic_verdict"])
        c3.metric("Experiment valid", str(exp_json["experiment_valid"]))
        c4.metric("Novelty flag", str(exp_json["novelty_flag"]))

        st.markdown("#### Results Table (with 95% CIs)")
        st.dataframe(get_csv("exp_results.csv"), use_container_width=True)

        st.markdown("#### Weekly Lift in Night Orders per Assigned User")
        wk_df = get_csv("exp_weekly.csv")
        fig_wk = go.Figure(
            go.Scatter(
                x=wk_df["week"],
                y=wk_df["diff"],
                mode="lines+markers",
                error_y=dict(
                    type="data",
                    symmetric=False,
                    array=(wk_df["ci_high"] - wk_df["diff"]).tolist(),
                    arrayminus=(wk_df["diff"] - wk_df["ci_low"]).tolist(),
                ),
                name="Diff (free - control)",
            )
        )
        fig_wk.add_hline(y=0, line_dash="dash", line_color="#d62728")
        fig_wk.update_layout(xaxis_title="Week since launch", yaxis_title="Diff in night orders / user", height=360)
        st.plotly_chart(fig_wk, use_container_width=True)

        st.markdown("#### Balance Check")
        st.dataframe(get_csv("exp_balance.csv"), use_container_width=True)
        st.markdown("#### Delivery Fee Check")
        st.dataframe(get_csv("exp_fee_check.csv"), use_container_width=True)
        st.markdown("#### By City (Exploratory)")
        st.dataframe(get_csv("exp_by_city.csv"), use_container_width=True)

    # ------------------------------------------------------------------
    # Tab 5: 12 questions
    # ------------------------------------------------------------------
    with tabs[4]:
        st.subheader("12 Business Questions (M3)")
        st.dataframe(get_csv("answers.csv"), use_container_width=True)

    # ------------------------------------------------------------------
    # Tab 6: Data quality
    # ------------------------------------------------------------------
    with tabs[5]:
        st.subheader("Data Quality Log (M1)")
        st.dataframe(get_csv("dq_log.csv"), use_container_width=True)
        st.subheader("Row Reconciliation Waterfall")
        st.dataframe(get_csv("waterfall_rows.csv"), use_container_width=True)

    # ------------------------------------------------------------------
    # Tab 7: Bonus
    # ------------------------------------------------------------------
    with tabs[6]:
        st.subheader("Bonus 1: Do Night Users Order More During the Day?")
        st.caption(
            "Association, not causal. The randomised `day_orders` result is the causal evidence, "
            "and only for free delivery."
        )
        st.dataframe(get_csv("bonus_halo.csv"), use_container_width=True)

        st.subheader("Bonus 2: 4-Week Night Demand Forecast (2026-11-23 .. 2026-12-20)")
        st.caption("No trend or holiday effects are modelled.")
        fc_df = get_csv("bonus_forecast.csv")
        fig_fc = go.Figure()
        for city in sorted(fc_df["city"].unique().tolist()):
            sub = fc_df[fc_df["city"] == city]
            fig_fc.add_trace(go.Scatter(x=sub["date"], y=sub["forecast"], mode="lines", name=city))
        fig_fc.update_layout(xaxis_title="Date", yaxis_title="Forecasted night orders", height=380)
        st.plotly_chart(fig_fc, use_container_width=True)

        st.markdown("#### Backtest Accuracy (6 wk train → 2 wk test)")
        st.dataframe(get_csv("bonus_backtest.csv"), use_container_width=True)


if __name__ == "__main__":
    main()
