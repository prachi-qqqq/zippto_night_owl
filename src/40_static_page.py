"""Step 4.1: Build self-contained static backup HTML page (docs/index.html)."""

import html
import json
import sys
from pathlib import Path

import pandas as pd
import plotly.graph_objects as go
import plotly.io as pio

from config import DOCS, ROOT
from utils import write_blocker

DASH_DIR = ROOT / "dashboard"
DASH_DATA = DASH_DIR / "data"
if str(DASH_DIR) not in sys.path:
    sys.path.insert(0, str(DASH_DIR))

from metrics import (
    compute_all_kpis,
    compute_group_table,
    filter_data,
    fmt_val,
    hour_band_from_hour,
    load_cubes,
)


def load_submission_urls() -> dict[str, str]:
    sub_path = DOCS / "submission.json"
    if not sub_path.is_file():
        write_blocker(
            "Missing docs/submission.json",
            "src/40_static_page.py",
            f"Expected {sub_path} with keys repo_url, dashboard_url, backup_url.",
        )
        print(f"STOP: Missing {sub_path}. Write repo_url, dashboard_url, backup_url and re-run.")
        sys.exit(1)
    data = json.loads(sub_path.read_text(encoding="utf-8"))
    required = ["repo_url", "dashboard_url", "backup_url"]
    missing = [k for k in required if not str(data.get(k, "")).strip() or str(data.get(k, "")).strip() == "..."]
    if missing:
        write_blocker(
            "Incomplete docs/submission.json",
            "src/40_static_page.py",
            f"Missing or placeholder keys: {missing}",
        )
        print(f"STOP: Incomplete {sub_path}; missing keys: {missing}")
        sys.exit(1)
    return {k: str(data[k]).strip().rstrip("/") for k in required}


def df_to_html_table(df: pd.DataFrame) -> str:
    return df.to_html(index=False, border=0, classes="data-table", na_rep="")


def make_waterfall_fig(k: dict, title: str) -> go.Figure:
    n = k["orders"]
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
    fig.update_layout(title=title, yaxis_title="INR / order", height=400, margin=dict(t=50, b=80))
    return fig


def main() -> None:
    urls = load_submission_urls()
    repo_url = urls["repo_url"]
    dash_url = urls["dashboard_url"]
    memo_url = f"{repo_url}/blob/main/report/cfo_memo.pdf"
    ai_url = f"{repo_url}/blob/main/docs/ai_judgment.md"

    oc, sc, uc, meta = load_cubes(DASH_DATA)
    gm_pct = float(meta["gm_pct"])
    oc_f, sc_f, uc_f, inc_sc = filter_data(oc, sc, uc, cities=None, week_range=(9, 16), hours=None, exp_group="All")
    kpis = compute_all_kpis(oc_f, sc_f, uc_f, gm_pct, include_store_cost=inc_sc)

    # KPI cards HTML
    kpi_rows = []
    for label, key, kind in [
        ("Orders", "orders", "int"),
        ("GMV", "gmv", "inr0"),
        ("AOV", "aov", "inr"),
        ("Night share %", "night_share_pct", "pct"),
        ("On-time %", "on_time_pct", "pct"),
        ("Margin / order", "cm_per_order", "inr"),
        ("Margin / order (after refunds)", "cm_after_refunds_per_order", "inr"),
        ("Refund rate %", "refund_rate_pct", "pct"),
        ("Night repeat rate %", "night_repeat_rate_pct", "pct"),
    ]:
        kpi_rows.append(
            {
                "Metric": label,
                "Total": fmt_val(kpis["Total"][key], kind),
                "Night": fmt_val(kpis["Night"][key], kind) if key != "night_share_pct" else "-",
                "Day": fmt_val(kpis["Day"][key], kind) if key not in ("night_share_pct", "night_repeat_rate_pct") else "-",
            }
        )
    kpi_df = pd.DataFrame(kpi_rows)

    # City table (since launch, night)
    oc_n, sc_n, _, _ = filter_data(oc, sc, uc, cities=None, week_range=(9, 16), hours=[0, 1, 2, 3], exp_group="All")
    city_tbl = compute_group_table(oc_n, sc_n, ["city"], include_store_cost=True).sort_values("margin_per_order")

    # Figures (include_plotlyjs=True on the first figure ONLY)
    fig_wf_night = make_waterfall_fig(kpis["Night"], "Night Contribution Margin Waterfall (INR / order)")
    fig_wf_day = make_waterfall_fig(kpis["Day"], "Day Contribution Margin Waterfall (INR / order)")

    oc_hb = oc_f.assign(hour_band=lambda d: d["hour_ist"].map(hour_band_from_hour))
    sc_hb = sc_f.assign(hour_band=lambda d: d["hour_ist"].map(hour_band_from_hour))
    hb_tbl = compute_group_table(oc_hb, sc_hb, ["hour_band"], include_store_cost=True).sort_values("hour_band")
    hb_colors = ["#d62728" if v < 0 else "#1f77b4" for v in hb_tbl["margin_per_order"].fillna(0.0)]
    fig_hb = go.Figure(go.Bar(x=hb_tbl["hour_band"], y=hb_tbl["margin_per_order"], marker_color=hb_colors))
    fig_hb.add_hline(y=0, line_color="#222222")
    fig_hb.update_layout(title="Margin per Order by Hour Band (IST, Post-Launch)", xaxis_title="Hour Band", yaxis_title="INR / order", height=380)

    exp_json = json.loads((DASH_DATA / "experiment.json").read_text(encoding="utf-8"))
    exp_res = pd.read_csv(DASH_DATA / "exp_results.csv")
    wk_df = pd.read_csv(DASH_DATA / "exp_weekly.csv")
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
    fig_wk.update_layout(title="Weekly Lift in Night Orders per Assigned User (95% CI)", xaxis_title="Week since launch", yaxis_title="Diff (orders/user)", height=360)

    wf_night_html = pio.to_html(fig_wf_night, include_plotlyjs=True, full_html=False)
    wf_day_html = pio.to_html(fig_wf_day, include_plotlyjs=False, full_html=False)
    hb_html = pio.to_html(fig_hb, include_plotlyjs=False, full_html=False)
    wk_html = pio.to_html(fig_wk, include_plotlyjs=False, full_html=False)

    answers_df = pd.read_csv(DASH_DATA / "answers.csv")
    dq_df = pd.read_csv(DASH_DATA / "dq_log.csv")

    page = f"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Zippto Night Owl — Static Backup Dashboard</title>
<style>
  body {{ font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, sans-serif; margin: 24px auto; max-width: 1180px; padding: 0 20px; color: #1f2937; background: #f9fafb; }}
  h1 {{ margin-bottom: 6px; }}
  h2 {{ margin-top: 32px; border-bottom: 2px solid #e5e7eb; padding-bottom: 6px; }}
  .links {{ display: flex; gap: 14px; flex-wrap: wrap; margin: 12px 0 24px; }}
  .links a {{ background: #1f77b4; color: #fff; text-decoration: none; padding: 8px 14px; border-radius: 6px; font-size: 14px; }}
  .verdicts {{ display: flex; gap: 16px; flex-wrap: wrap; margin: 12px 0; }}
  .badge {{ background: #fff; border: 1px solid #d1d5db; border-radius: 8px; padding: 10px 16px; font-weight: 600; }}
  .data-table {{ width: 100%; border-collapse: collapse; background: #fff; font-size: 13px; margin: 12px 0 20px; }}
  .data-table th, .data-table td {{ border: 1px solid #e5e7eb; padding: 7px 10px; text-align: left; }}
  .data-table th {{ background: #f3f4f6; }}
  .grid2 {{ display: grid; grid-template-columns: 1fr 1fr; gap: 16px; }}
  @media (max-width: 900px) {{ .grid2 {{ grid-template-columns: 1fr; }} }}
  .card {{ background: #fff; border: 1px solid #e5e7eb; border-radius: 8px; padding: 12px; }}
</style>
</head>
<body>
<h1>Zippto Night Owl: Are Late-Night Orders Making or Losing Money?</h1>
<p>Static self-contained backup page (built from aggregated, anonymous dashboard data; no login required).</p>
<div class="links">
  <a href="{html.escape(dash_url)}">Live Streamlit Dashboard</a>
  <a href="{html.escape(repo_url)}">GitHub Repository</a>
  <a href="{html.escape(memo_url)}">CFO Memo (PDF)</a>
  <a href="{html.escape(ai_url)}">AI Judgment Note</a>
</div>

<h2>KPIs (Since Launch: Weeks 9–16)</h2>
{df_to_html_table(kpi_df)}

<h2>Night Performance by City (Since Launch)</h2>
{df_to_html_table(city_tbl[["city", "orders", "gmv", "aov", "margin", "margin_per_order"]])}

<h2>Unit Economics Waterfalls</h2>
<div class="grid2">
  <div class="card">{wf_night_html}</div>
  <div class="card">{wf_day_html}</div>
</div>

<h2>Margin per Order by Hour Band</h2>
<div class="card">{hb_html}</div>

<h2>Experiment Readout: Free Delivery vs Control</h2>
<div class="verdicts">
  <div class="badge">Growth verdict: {html.escape(str(exp_json["growth_verdict"]))}</div>
  <div class="badge">Economic verdict: {html.escape(str(exp_json["economic_verdict"]))}</div>
  <div class="badge">Valid randomisation: {html.escape(str(exp_json["experiment_valid"]))}</div>
  <div class="badge">Novelty flag: {html.escape(str(exp_json["novelty_flag"]))}</div>
</div>
{df_to_html_table(exp_res)}
<div class="card">{wk_html}</div>

<h2>12 Business Question Answers</h2>
{df_to_html_table(answers_df)}

<h2>Data Quality Log</h2>
{df_to_html_table(dq_df)}
</body>
</html>
"""
    DOCS.mkdir(parents=True, exist_ok=True)
    out_path = DOCS / "index.html"
    out_path.write_text(page, encoding="utf-8")
    print(f"Wrote {out_path} ({out_path.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
