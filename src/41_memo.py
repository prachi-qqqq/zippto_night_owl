"""Step 4.2: Build outputs/decision_inputs.json, report/cfo_memo.md, and 1-page A4 report/cfo_memo.pdf."""

import json
import sys
from datetime import date
from pathlib import Path

import duckdb
import pandas as pd
from pypdf import PdfReader
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import Image, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from config import DB_PATH, DOCS, OUT, ROOT
from utils import write_blocker

REPORT_DIR = ROOT / "report"
FIG_CITY = REPORT_DIR / "figures" / "cm_by_city_night.png"


def fmt_rs(v: float) -> str:
    if v < 0:
        return f"-Rs {abs(v):,.2f}"
    return f"Rs {v:,.2f}"


def fmt_pct(v: float) -> str:
    return f"{v:.1f}%"


def compute_decision_inputs() -> dict:
    con = duckdb.connect(str(DB_PATH), read_only=True)
    gm_pct = float(
        con.execute("SELECT SUM(gross_revenue) / SUM(gmv) FROM orders_margin").fetchall()[0][0]
    )

    # Night overall after refunds
    ov_row = con.execute(
        f"""
        WITH n AS (
            SELECT COUNT(*) AS orders, SUM(cm_before_store) AS cm_before
            FROM orders_margin WHERE is_post_launch AND is_night
        ),
        sc AS (
            SELECT SUM(store_cost) AS store_cost FROM store_cost_hourly
        ),
        rf AS (
            SELECT -COALESCE(SUM(f.refund_amount), 0.0) AS refunded
            FROM refunds_clean f JOIN orders_clean o ON o.order_id = f.order_id
            WHERE o.is_post_launch AND o.is_night
        )
        SELECT n.orders, n.cm_before, sc.store_cost, rf.refunded
        FROM n, sc, rf
        """
    ).fetchall()[0]
    night_orders = int(ov_row[0])
    night_cm_before = float(ov_row[1])
    night_store_cost = float(ov_row[2])
    night_refunded = float(ov_row[3])
    night_total_cm_adj = night_cm_before - night_store_cost - gm_pct * night_refunded
    night_cm_adj_per_order = night_total_cm_adj / night_orders
    weekly_night_cm = night_total_cm_adj / 8.0

    # Day overall after refunds
    day_row = con.execute(
        """
        WITH d AS (
            SELECT COUNT(*) AS orders, SUM(cm_before_store) AS cm_before
            FROM orders_margin WHERE is_post_launch AND NOT is_night
        ),
        rf AS (
            SELECT -COALESCE(SUM(f.refund_amount), 0.0) AS refunded
            FROM refunds_clean f JOIN orders_clean o ON o.order_id = f.order_id
            WHERE o.is_post_launch AND NOT o.is_night
        )
        SELECT d.orders, d.cm_before, rf.refunded FROM d, rf
        """
    ).fetchall()[0]
    day_orders = int(day_row[0])
    day_cm_adj_per_order = (float(day_row[1]) - gm_pct * float(day_row[2])) / day_orders

    # Per-city night after refunds
    city_rows = con.execute(
        """
        WITH n AS (
            SELECT city, COUNT(*) AS orders, SUM(cm_before_store) AS cm_before
            FROM orders_margin WHERE is_post_launch AND is_night GROUP BY city
        ),
        sc AS (
            SELECT city, SUM(store_cost) AS store_cost FROM store_cost_hourly GROUP BY city
        ),
        rf AS (
            SELECT o.city, -COALESCE(SUM(f.refund_amount), 0.0) AS refunded
            FROM refunds_clean f JOIN orders_clean o ON o.order_id = f.order_id
            WHERE o.is_post_launch AND o.is_night GROUP BY o.city
        )
        SELECT n.city, n.orders, n.cm_before, COALESCE(sc.store_cost, 0.0), COALESCE(rf.refunded, 0.0)
        FROM n LEFT JOIN sc USING (city) LEFT JOIN rf USING (city)
        ORDER BY n.city
        """
    ).fetchall()
    con.close()

    city_table = []
    positive_cities = []
    negative_cities = []
    be_df = pd.read_csv(OUT / "m2_breakeven.csv")
    be_map = {}
    for _, r in be_df.iterrows():
        key = "ALL" if r["scope"] == "overall" else str(r["city"])
        be_map[key] = {
            "breakeven": str(r["breakeven_orders_per_store_night"]),
            "actual": float(r["actual_orders_per_store_night"]),
        }

    for city, n_ord, cm_b, sc_v, ref_v in city_rows:
        n_ord = int(n_ord)
        cm_adj_tot = float(cm_b) - float(sc_v) - gm_pct * float(ref_v)
        cm_adj_po = cm_adj_tot / n_ord
        if cm_adj_po > 0:
            positive_cities.append(city)
        else:
            negative_cities.append(city)
        city_table.append(
            {
                "city": city,
                "night_orders": n_ord,
                "night_cm_adj_per_order": cm_adj_po,
                "breakeven_orders_per_store_night": be_map[city]["breakeven"],
                "actual_orders_per_store_night": be_map[city]["actual"],
            }
        )

    city_table_sorted = sorted(city_table, key=lambda r: r["night_cm_adj_per_order"])
    worst_city_info = city_table_sorted[0]

    # Worst night hour band from m2_by_hour_band.csv
    hb_df = pd.read_csv(OUT / "m2_by_hour_band.csv")
    night_bands = hb_df[hb_df["hour_band"].isin(["00-01", "01-02", "02-03", "03-04"])].sort_values("cm_per_order")
    worst_band = str(night_bands.iloc[0]["hour_band"])
    worst_band_cm = float(night_bands.iloc[0]["cm_per_order"])

    results_json = json.loads((OUT / "results.json").read_text(encoding="utf-8"))
    exp_json = json.loads((OUT / "experiment.json").read_text(encoding="utf-8"))

    # Fixed decision rules (Section 4.2)
    if night_cm_adj_per_order > 0 and len(negative_cities) == 0:
        night_rule = 1
        night_decision = "Keep night delivery in all cities."
    elif len(positive_cities) > 0:
        night_rule = 2
        night_decision = (
            f"Keep night delivery in {', '.join(positive_cities)}. "
            f"Stop it in {', '.join(negative_cities)} unless order volume reaches break-even."
        )
    else:
        night_rule = 3
        night_decision = "Pause night delivery: no city covers its costs."

    if not exp_json["experiment_valid"]:
        free_rule = 1
        free_decision = "Do not decide on free delivery from this test; rerun it with a clean randomisation."
    elif exp_json["economic_verdict"] == "PROFITABLE" and not exp_json["novelty_flag"]:
        free_rule = 2
        free_decision = "Roll out free night delivery."
    elif exp_json["economic_verdict"] == "PROFITABLE" and exp_json["novelty_flag"]:
        free_rule = 3
        free_decision = "Extend the test by 4 weeks before rollout: the early lift is fading."
    elif exp_json["economic_verdict"] == "LOSS":
        free_rule = 4
        free_decision = "Stop free night delivery."
    elif exp_json["economic_verdict"] == "INCONCLUSIVE" and exp_json["growth_verdict"] == "UP":
        free_rule = 5
        free_decision = "Do not roll out yet: orders rose but a margin gain is not proven."
    else:
        free_rule = 6
        free_decision = "Do not roll out: no proven effect."

    if free_rule == 2 and night_rule == 2:
        free_decision += " Limit the rollout to cities where night margin is positive."
    elif free_rule == 2 and night_rule == 3:
        free_decision += " Do not roll out while night delivery is paused."

    payload = {
        "build_date": date.today().isoformat(),
        "gm_pct": gm_pct,
        "night_orders": night_orders,
        "night_cm_before_refunds_per_order": float(results_json["night_cm_per_order"]),
        "night_cm_adj_per_order": float(night_cm_adj_per_order),
        "day_cm_adj_per_order": float(day_cm_adj_per_order),
        "night_total_cm_adj": float(night_total_cm_adj),
        "weekly_night_cm": float(weekly_night_cm),
        "positive_cities": positive_cities,
        "negative_cities": negative_cities,
        "worst_city": str(worst_city_info["city"]),
        "worst_city_cm_adj_per_order": float(worst_city_info["night_cm_adj_per_order"]),
        "worst_hour_band": worst_band,
        "worst_hour_band_cm_per_order": worst_band_cm,
        "overall_breakeven": be_map["ALL"]["breakeven"],
        "overall_actual": be_map["ALL"]["actual"],
        "city_table": city_table_sorted,
        "night_rule": night_rule,
        "free_rule": free_rule,
        "night_decision": night_decision,
        "free_decision": free_decision,
    }
    (OUT / "decision_inputs.json").write_text(json.dumps(payload, indent=2), encoding="utf-8")
    return payload


def load_submission_urls() -> dict[str, str]:
    sub_path = DOCS / "submission.json"
    if not sub_path.is_file():
        write_blocker(
            "Missing docs/submission.json",
            "src/41_memo.py",
            f"Expected {sub_path} with keys repo_url, dashboard_url, backup_url.",
        )
        print(f"STOP: Missing {sub_path}. decision_inputs.json was written; add URLs and re-run 41_memo.py.")
        sys.exit(1)
    data = json.loads(sub_path.read_text(encoding="utf-8"))
    required = ["repo_url", "dashboard_url", "backup_url"]
    missing = [k for k in required if not str(data.get(k, "")).strip() or str(data.get(k, "")).strip() == "..."]
    if missing:
        write_blocker(
            "Incomplete docs/submission.json",
            "src/41_memo.py",
            f"Missing or placeholder keys: {missing}",
        )
        print(f"STOP: Incomplete {sub_path}; missing keys: {missing}")
        sys.exit(1)
    return {k: str(data[k]).strip().rstrip("/") for k in required}


def build_pdf(d: dict, exp_json: dict, urls: dict, fig_height_mm: float) -> Path:
    pdf_path = REPORT_DIR / "cfo_memo.pdf"
    doc = SimpleDocTemplate(
        str(pdf_path),
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=16 * mm,
        bottomMargin=16 * mm,
    )
    styles = getSampleStyleSheet()
    s_title = ParagraphStyle("title", parent=styles["Normal"], fontName="Helvetica-Bold", fontSize=14, leading=17, spaceAfter=4)
    s_body = ParagraphStyle("body", parent=styles["Normal"], fontName="Helvetica", fontSize=10, leading=13, spaceAfter=5)
    s_h = ParagraphStyle("head", parent=styles["Normal"], fontName="Helvetica-Bold", fontSize=10.5, leading=13, spaceBefore=6, spaceAfter=3)
    s_foot = ParagraphStyle("foot", parent=styles["Normal"], fontName="Helvetica", fontSize=8, leading=10, textColor=colors.grey)

    def _fmt_be(val: str) -> str:
        return val if val == "NEVER" else f"{float(val):.1f}"

    story = [
        Paragraph("Zippto night delivery: decision memo", s_title),
        Paragraph(f"To: CFO &nbsp;&nbsp;|&nbsp;&nbsp; Date: {d['build_date']}", s_body),
        Paragraph("Decision", s_h),
        Paragraph(f"<b>{d['night_decision']} {d['free_decision']}</b>", s_body),
        Paragraph("Evidence", s_h),
        Paragraph(
            f"&bull; <b>Unit economics:</b> Night margin after refunds is {fmt_rs(d['night_cm_adj_per_order'])}/order "
            f"(vs day {fmt_rs(d['day_cm_adj_per_order'])}/order); weekly night margin total is {fmt_rs(d['weekly_night_cm'])}. "
            f"Before refunds (Q6), night margin is {fmt_rs(d['night_cm_before_refunds_per_order'])}/order.",
            s_body,
        ),
        Paragraph(
            f"&bull; <b>Where it loses:</b> Worst city is {d['worst_city']} ({fmt_rs(d['worst_city_cm_adj_per_order'])}/order after refunds); "
            f"worst night hour band is {d['worst_hour_band']} ({fmt_rs(d['worst_hour_band_cm_per_order'])}/order). "
            f"Overall break-even is {_fmt_be(d['overall_breakeven'])} vs {d['overall_actual']:.1f} actual orders/store-night.",
            s_body,
        ),
        Paragraph(
            f"&bull; <b>Experiment:</b> Free delivery lifted night orders by {fmt_pct(exp_json['night_orders_rel_lift_pct'])} "
            f"(diff {exp_json['night_orders_diff']:+.3f}, 95% CI [{exp_json['night_orders_ci_low']:+.3f}, {exp_json['night_orders_ci_high']:+.3f}]), "
            f"but total margin per assigned user fell by {fmt_rs(exp_json['total_cm_diff'])} "
            f"(95% CI [{fmt_rs(exp_json['total_cm_ci_low'])}, {fmt_rs(exp_json['total_cm_ci_high'])}]). "
            f"Lift faded from {fmt_pct(exp_json['lift_early'])} (weeks 1-2) to {fmt_pct(exp_json['lift_late'])} (weeks 7-8).",
            s_body,
        ),
        Spacer(1, 2 * mm),
    ]

    tbl_data = [["City", "Night orders", "Night CM/order (after refunds)", "Break-even / store-night", "Actual / store-night"]]
    for r in d["city_table"]:
        tbl_data.append(
            [
                r["city"],
                f"{r['night_orders']:,}",
                fmt_rs(r["night_cm_adj_per_order"]),
                _fmt_be(r["breakeven_orders_per_store_night"]),
                f"{r['actual_orders_per_store_night']:.1f}",
            ]
        )
    tbl = Table(tbl_data, hAlign="LEFT", colWidths=[30 * mm, 28 * mm, 52 * mm, 34 * mm, 30 * mm])
    tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), colors.HexColor("#eef2f6")),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
                ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
                ("FONTSIZE", (0, 0), (-1, -1), 8.5),
                ("GRID", (0, 0), (-1, -1), 0.4, colors.grey),
                ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
                ("TOPPADDING", (0, 0), (-1, -1), 3),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
            ]
        )
    )
    story.append(tbl)
    story.append(Spacer(1, 3 * mm))

    if FIG_CITY.is_file():
        img = Image(str(FIG_CITY))
        max_h = fig_height_mm * mm
        scale = max_h / img.imageHeight
        img.drawHeight = max_h
        img.drawWidth = min(img.imageWidth * scale, 170 * mm)
        story.append(img)

    risks = [
        "Only 8 weeks since launch.",
        "Gross margin, packaging and store cost come from the cost sheet and were not audited.",
    ]
    if not exp_json["experiment_valid"]:
        risks.append("Randomisation check failed.")
    if exp_json["novelty_flag"]:
        risks.append("The treatment effect is fading over time.")
    ctrl_zero = float(exp_json.get("control_night_zero_fee_share", 0.0))
    if ctrl_zero > 0:
        risks.append(f"Control customers also received some free night deliveries ({fmt_pct(ctrl_zero * 100.0)}).")

    story.append(Paragraph("Risks", s_h))
    for rk in risks:
        story.append(Paragraph(f"&bull; {rk}", s_body))

    story.append(Paragraph("Next step", s_h))
    story.append(Paragraph("Review city-level night margin weekly for 4 weeks.", s_body))
    story.append(Spacer(1, 3 * mm))
    story.append(Paragraph(f"Dashboard: {urls['dashboard_url']} &nbsp;|&nbsp; Repository: {urls['repo_url']}", s_foot))

    doc.build(story)
    return pdf_path


def write_memo_md(d: dict, exp_json: dict, urls: dict) -> None:
    def _fmt_be(val: str) -> str:
        return val if val == "NEVER" else f"{float(val):.1f}"

    risks = [
        "Only 8 weeks since launch.",
        "Gross margin, packaging and store cost come from the cost sheet and were not audited.",
    ]
    if not exp_json["experiment_valid"]:
        risks.append("Randomisation check failed.")
    if exp_json["novelty_flag"]:
        risks.append("The treatment effect is fading over time.")
    ctrl_zero = float(exp_json.get("control_night_zero_fee_share", 0.0))
    if ctrl_zero > 0:
        risks.append(f"Control customers also received some free night deliveries ({fmt_pct(ctrl_zero * 100.0)}).")

    lines = [
        "# Zippto night delivery: decision memo",
        "",
        f"To: CFO | Date: {d['build_date']}",
        "",
        "## Decision",
        "",
        f"**{d['night_decision']} {d['free_decision']}**",
        "",
        "## Evidence",
        "",
        f"- **Unit economics:** Night margin after refunds is {fmt_rs(d['night_cm_adj_per_order'])}/order (vs day {fmt_rs(d['day_cm_adj_per_order'])}/order); weekly night margin total is {fmt_rs(d['weekly_night_cm'])}. Before refunds (Q6), night margin is {fmt_rs(d['night_cm_before_refunds_per_order'])}/order.",
        f"- **Where it loses:** Worst city is {d['worst_city']} ({fmt_rs(d['worst_city_cm_adj_per_order'])}/order after refunds); worst night hour band is {d['worst_hour_band']} ({fmt_rs(d['worst_hour_band_cm_per_order'])}/order). Overall break-even is {_fmt_be(d['overall_breakeven'])} vs {d['overall_actual']:.1f} actual orders/store-night.",
        f"- **Experiment:** Free delivery lifted night orders by {fmt_pct(exp_json['night_orders_rel_lift_pct'])} (diff {exp_json['night_orders_diff']:+.3f}, 95% CI [{exp_json['night_orders_ci_low']:+.3f}, {exp_json['night_orders_ci_high']:+.3f}]), but total margin per assigned user fell by {fmt_rs(exp_json['total_cm_diff'])} (95% CI [{fmt_rs(exp_json['total_cm_ci_low'])}, {fmt_rs(exp_json['total_cm_ci_high'])}]). Lift faded from {fmt_pct(exp_json['lift_early'])} (weeks 1-2) to {fmt_pct(exp_json['lift_late'])} (weeks 7-8).",
        "",
        "| City | Night orders | Night CM/order (after refunds) | Break-even / store-night | Actual / store-night |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for r in d["city_table"]:
        lines.append(
            f"| {r['city']} | {r['night_orders']:,} | {fmt_rs(r['night_cm_adj_per_order'])} | "
            f"{_fmt_be(r['breakeven_orders_per_store_night'])} | {r['actual_orders_per_store_night']:.1f} |"
        )
    lines.extend(["", "## Risks", ""])
    for rk in risks:
        lines.append(f"- {rk}")
    lines.extend(
        [
            "",
            "## Next step",
            "",
            "Review city-level night margin weekly for 4 weeks.",
            "",
            f"Dashboard: {urls['dashboard_url']} | Repository: {urls['repo_url']}",
            "",
        ]
    )
    (REPORT_DIR / "cfo_memo.md").write_text("\n".join(lines), encoding="utf-8")


def main() -> None:
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    d = compute_decision_inputs()
    print(f"Wrote {OUT / 'decision_inputs.json'}")
    print(f"  Night decision: {d['night_decision']}")
    print(f"  Free decision : {d['free_decision']}")

    urls = load_submission_urls()
    exp_json = json.loads((OUT / "experiment.json").read_text(encoding="utf-8"))

    write_memo_md(d, exp_json, urls)
    pdf_path = build_pdf(d, exp_json, urls, fig_height_mm=55.0)
    n_pages = len(PdfReader(str(pdf_path)).pages)
    if n_pages != 1:
        pdf_path = build_pdf(d, exp_json, urls, fig_height_mm=40.0)
        n_pages = len(PdfReader(str(pdf_path)).pages)
    if n_pages != 1:
        write_blocker("cfo_memo.pdf exceeds 1 page", "src/41_memo.py", f"pages={n_pages}")
        sys.exit(1)
    print(f"Wrote {pdf_path} (1 page verified)")


if __name__ == "__main__":
    main()
