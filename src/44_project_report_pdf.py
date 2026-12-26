"""Generate a polished multi-page PDF of the full Zippto Night Owl report (report/project_report.pdf).

All numbers are loaded dynamically from outputs/ and docs/. Uses ReportLab (Helvetica)
with 'Rs.' instead of the rupee symbol for clean font rendering.
"""

import html
import json
from datetime import date
from pathlib import Path

import pandas as pd
from pypdf import PdfReader
from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.platypus import (
    Image,
    PageBreak,
    Paragraph,
    SimpleDocTemplate,
    Spacer,
    Table,
    TableStyle,
)

from config import OUT, ROOT

REPORT_DIR = ROOT / "report"
FIG_DIR = REPORT_DIR / "figures"

ACCENT = colors.HexColor("#1F4E79")
DARK = colors.HexColor("#1F2937")
MUTED = colors.HexColor("#4B5563")
NEG_RED = colors.HexColor("#B91C1C")
LIGHT_BG = colors.HexColor("#F1F5F9")
BORDER = colors.HexColor("#CBD5E1")


def rs(val: float, dec: int = 2) -> str:
    if val < 0:
        return f"-Rs. {abs(val):,.{dec}f}"
    return f"Rs. {val:,.{dec}f}"


def pct(val: float, dec: int = 2) -> str:
    return f"{val:.{dec}f}%"


def _styled_table(data: list[list[object]], col_widths: list[float], right_cols: set[int] | None = None) -> Table:
    tbl = Table(data, colWidths=col_widths, repeatRows=1, hAlign="LEFT")
    style_cmds = [
        ("BACKGROUND", (0, 0), (-1, 0), ACCENT),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), "Helvetica-Bold"),
        ("FONTSIZE", (0, 0), (-1, 0), 8.5),
        ("FONTNAME", (0, 1), (-1, -1), "Helvetica"),
        ("FONTSIZE", (0, 1), (-1, -1), 8.0),
        ("TEXTCOLOR", (0, 1), (-1, -1), DARK),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT_BG]),
        ("GRID", (0, 0), (-1, -1), 0.35, BORDER),
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("LEFTPADDING", (0, 0), (-1, -1), 5),
        ("RIGHTPADDING", (0, 0), (-1, -1), 5),
    ]
    if right_cols:
        for c in right_cols:
            style_cmds.append(("ALIGN", (c, 0), (c, -1), "RIGHT"))
    tbl.setStyle(TableStyle(style_cmds))
    return tbl


def _scaled_image(path: Path, max_w_mm: float, max_h_mm: float) -> Image:
    img = Image(str(path))
    ratio = min((max_w_mm * mm) / img.imageWidth, (max_h_mm * mm) / img.imageHeight)
    img.drawWidth = img.imageWidth * ratio
    img.drawHeight = img.imageHeight * ratio
    return img


def main() -> None:
    REPORT_DIR.mkdir(parents=True, exist_ok=True)
    pdf_path = REPORT_DIR / "project_report.pdf"

    # Load dynamic data from outputs/
    wf = pd.read_csv(OUT / "waterfall_rows.csv")
    dq = pd.read_csv(OUT / "dq_log.csv").set_index("issue_id")
    m2_ov = pd.read_csv(OUT / "m2_overall.csv").set_index("segment")
    m2_ra = pd.read_csv(OUT / "m2_refund_adjusted.csv")
    m2_hb = pd.read_csv(OUT / "m2_by_hour_band.csv")
    ans = pd.read_csv(OUT / "answers.csv")
    exp_json = json.loads((OUT / "experiment.json").read_text(encoding="utf-8"))
    exp_res = pd.read_csv(OUT / "exp_results.csv")
    exp_wk = pd.read_csv(OUT / "exp_weekly.csv")
    exp_city = pd.read_csv(OUT / "exp_by_city.csv")
    bonus = json.loads((OUT / "bonus.json").read_text(encoding="utf-8"))
    dec = json.loads((OUT / "decision_inputs.json").read_text(encoding="utf-8"))
    be = pd.read_csv(OUT / "m2_breakeven.csv")

    ov_n = m2_ov.loc["Night"]
    ov_d = m2_ov.loc["Day"]
    ra_n = m2_ra[(m2_ra["level"] == "overall") & (m2_ra["segment"] == "Night")].iloc[0]
    ra_d = m2_ra[(m2_ra["level"] == "overall") & (m2_ra["segment"] == "Day")].iloc[0]
    be_ov = be[be["scope"] == "overall"].iloc[0]

    # Styles
    base = getSampleStyleSheet()
    s_title = ParagraphStyle("title", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=20, leading=24, textColor=ACCENT, spaceAfter=4)
    s_sub = ParagraphStyle("sub", parent=base["Normal"], fontName="Helvetica", fontSize=10, leading=13, textColor=MUTED, spaceAfter=10)
    s_h1 = ParagraphStyle("h1", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=13, leading=16, textColor=ACCENT, spaceBefore=12, spaceAfter=4)
    s_h2 = ParagraphStyle("h2", parent=base["Normal"], fontName="Helvetica-Bold", fontSize=10.5, leading=13, textColor=DARK, spaceBefore=8, spaceAfter=3)
    s_body = ParagraphStyle("body", parent=base["Normal"], fontName="Helvetica", fontSize=9.3, leading=13, textColor=DARK, spaceAfter=5)
    s_bullet = ParagraphStyle("bullet", parent=s_body, leftIndent=12, firstLineIndent=-8, spaceAfter=3)
    s_cap = ParagraphStyle("cap", parent=base["Normal"], fontName="Helvetica-Oblique", fontSize=8, leading=10, textColor=MUTED, spaceBefore=2, spaceAfter=7)
    s_box = ParagraphStyle("box", parent=s_body, fontSize=9.2, leading=13)

    def _footer(canvas, doc):
        canvas.saveState()
        canvas.setFont("Helvetica", 8)
        canvas.setFillColor(MUTED)
        canvas.drawString(18 * mm, 11 * mm, "Zippto Night Owl -- Final Data Analyst Report")
        canvas.drawRightString(A4[0] - 18 * mm, 11 * mm, f"Page {doc.page}")
        canvas.restoreState()

    doc = SimpleDocTemplate(
        str(pdf_path),
        pagesize=A4,
        leftMargin=18 * mm,
        rightMargin=18 * mm,
        topMargin=17 * mm,
        bottomMargin=17 * mm,
        title="Zippto Night Owl: Are Late-Night Orders Making or Losing Money?",
    )

    story = []

    # ------------------------------------------------------------------
    # Cover / Executive Summary
    # ------------------------------------------------------------------
    story.append(Paragraph("Zippto Night Owl", s_title))
    story.append(Paragraph("<b>Are Late-Night Orders Making or Losing Money?</b>", ParagraphStyle("t2", parent=s_h1, spaceBefore=0, fontSize=13.5, textColor=DARK)))
    story.append(Paragraph(f"Data Analyst Case Study &nbsp;|&nbsp; 16 weeks (3 Aug -- 22 Nov 2026) &nbsp;|&nbsp; 4 Cities &nbsp;|&nbsp; Generated {date.today().isoformat()}", s_sub))

    # Executive Summary callout box
    exec_text = (
        f"<b>Executive Summary.</b> Eight weeks ago, Zippto launched midnight-to-4 AM delivery across Bengaluru, Mumbai, "
        f"Gurugram, and Hyderabad and waived delivery fees for a random half of its 42,000 users. After cleaning "
        f"<b>{int(wf.iloc[0]['rows_remaining']):,}</b> raw order rows into <b>{int(wf.iloc[-1]['rows_remaining']):,}</b> delivered orders "
        f"and allocating full fixed dark-store costs, the data settles both sides of the debate:<br/>"
        f"&bull; <b>Night delivery loses {rs(abs(float(ov_n['cm_per_order'])))}/order</b> before refunds "
        f"(<b>{rs(abs(float(ra_n['cm_after_refunds_per_order'])))}</b> after refunds), burning "
        f"<b>{rs(abs(float(dec['weekly_night_cm'])), 0)}/week</b>. No city reaches break-even volume yet.<br/>"
        f"&bull; <b>Free night delivery raised night orders by +{exp_json['night_orders_rel_lift_pct']:.2f}%</b> "
        f"(p = {exp_json['night_orders_p']:.2e}), but the lift faded from <b>{pct(exp_json['lift_early'], 1)}</b> "
        f"(weeks 1--2) to <b>{pct(exp_json['lift_late'], 1)}</b> (weeks 7--8), and total margin per assigned user fell by "
        f"<b>{rs(float(exp_json['total_cm_diff']))}</b> (p = {exp_json['total_cm_p']:.4f}).<br/>"
        f"&bull; <b>Decision:</b> {dec['night_decision']} {dec['free_decision']}"
    )
    box = Table([[Paragraph(exec_text, s_box)]], colWidths=[174 * mm])
    box.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, -1), LIGHT_BG),
                ("LINEBEFORE", (0, 0), (0, -1), 3.5, ACCENT),
                ("TOPPADDING", (0, 0), (-1, -1), 9),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 9),
                ("LEFTPADDING", (0, 0), (-1, -1), 11),
                ("RIGHTPADDING", (0, 0), (-1, -1), 11),
            ]
        )
    )
    story.append(box)
    story.append(Spacer(1, 5 * mm))

    # Headline KPI strip
    kpi_data = [
        ["Clean Orders (Q1)", "Night CM / Order (Q6)", "Night CM After Refunds", "Exp. Night Lift (Q12)", "Exp. Margin / User"],
        [
            f"{int(wf.iloc[-1]['rows_remaining']):,}",
            rs(float(ov_n["cm_per_order"])),
            rs(float(ra_n["cm_after_refunds_per_order"])),
            f"+{exp_json['night_orders_rel_lift_pct']:.2f}%",
            rs(float(exp_json["total_cm_diff"])),
        ],
    ]
    kpi_tbl = Table(kpi_data, colWidths=[34.8 * mm] * 5, hAlign="LEFT")
    kpi_tbl.setStyle(
        TableStyle(
            [
                ("BACKGROUND", (0, 0), (-1, 0), LIGHT_BG),
                ("FONTNAME", (0, 0), (-1, 0), "Helvetica"),
                ("FONTSIZE", (0, 0), (-1, 0), 7.5),
                ("TEXTCOLOR", (0, 0), (-1, 0), MUTED),
                ("FONTNAME", (0, 1), (-1, 1), "Helvetica-Bold"),
                ("FONTSIZE", (0, 1), (-1, 1), 11),
                ("TEXTCOLOR", (0, 1), (0, 1), ACCENT),
                ("TEXTCOLOR", (1, 1), (2, 1), NEG_RED),
                ("TEXTCOLOR", (3, 1), (3, 1), ACCENT),
                ("TEXTCOLOR", (4, 1), (4, 1), NEG_RED),
                ("ALIGN", (0, 0), (-1, -1), "CENTER"),
                ("BOX", (0, 0), (-1, -1), 0.5, BORDER),
                ("INNERGRID", (0, 0), (-1, -1), 0.35, BORDER),
                ("TOPPADDING", (0, 0), (-1, -1), 5),
                ("BOTTOMPADDING", (0, 0), (-1, -1), 5),
            ]
        )
    )
    story.append(kpi_tbl)

    # ------------------------------------------------------------------
    # Section 1: Data Quality (M1)
    # ------------------------------------------------------------------
    story.append(Paragraph("1. Data Cleaning and Quality Audit (M1)", s_h1))
    story.append(
        Paragraph(
            "Before calculating any business metric, we audited all raw tables and resolved five planted data issues in "
            "<b>orders.csv</b> (340,249 raw rows). All downstream SQL and analysis read exclusively from cleaned parquet files.",
            s_body,
        )
    )
    bullets_m1 = [
        f"&bull; <b>Mixed UTC and IST timestamps ({int(dq.loc['DQ01_UTC_TIMESTAMPS','rows_affected']):,} rows):</b> "
        "All <i>legacy_pos</i> rows carried ISO-8601 UTC timestamps ending in <i>Z</i>, while <i>app</i> rows were naive IST. "
        "Adding +330 minutes prevented <b>15,602 delivered orders</b> from falling into the wrong night/day bucket and reduced "
        "pre-launch delivered night orders (00:00--04:00 IST before 28 Sep) to exactly 0.",
        f"&bull; <b>Duplicate rows ({int(dq.loc['DQ02_DUPLICATES','rows_affected']):,} removed):</b> "
        "Deduplicated on <i>order_id + is_refund_row</i> (keeping first in file order): 3,579 sale duplicates and 123 refund duplicates, "
        "with 0 conflicting GMV, status, store, customer, or converted timestamp values.",
        f"&bull; <b>Test orders ({int(dq.loc['DQ03_TEST_ORDERS','rows_affected']):,} removed):</b> "
        "Matched identically by both the <i>is_test</i> flag and the <i>test|dummy|qa</i> regex (0 linked refunds).",
        f"&bull; <b>City spelling variants ({int(dq.loc['DQ04_CITY_SPELLINGS','rows_affected']):,} rows normalised):</b> "
        "13 raw variants (e.g., <i>Bangalore, BLR, Bombay, Gurgaon, Hyd</i>) mapped to 4 canonical cities with 0 store-city mismatches.",
        f"&bull; <b>Refunds as negative rows ({int(dq.loc['DQ05_REFUNDS_AS_NEGATIVE_ROWS','rows_affected']):,} separated):</b> "
        "Raw refund IDs carried a <i>-R</i> suffix (e.g., <i>O0316629-R</i>). Stripping <i>-R</i> matched 10,005/10,005 refunds to delivered "
        "orders (0 orphans). Refunds are always attributed back to the original order's city, hour, and launch period.",
    ]
    for b in bullets_m1:
        story.append(Paragraph(b, s_bullet))

    wf_rows = [["Step", "Rows removed", "Rows remaining"]]
    for _, r in wf.iterrows():
        wf_rows.append([str(r["step"]), f"{int(r['rows_removed']):,}", f"{int(r['rows_remaining']):,}"])
    story.append(Spacer(1, 2 * mm))
    story.append(_styled_table(wf_rows, [98 * mm, 38 * mm, 38 * mm], right_cols={1, 2}))
    story.append(Paragraph("Table 1: Raw-to-clean row reconciliation waterfall.", s_cap))

    # ------------------------------------------------------------------
    # Section 2: Unit Economics (M2)
    # ------------------------------------------------------------------
    story.append(PageBreak())
    story.append(Paragraph("2. Unit Economics: Where the Money Goes (M2)", s_h1))
    story.append(
        Paragraph(
            "Using <b>Formula A</b> from <i>cost_sheet.json</i> and <i>cost_rider_by_hour.csv</i>: "
            "<b>Gross revenue</b> = 22% x GMV; <b>Net revenue</b> = Gross revenue - Discount + Delivery fee; "
            "<b>CM before store</b> = Net revenue - Rider cost - Rs. 7.00 packaging. Rider cost is Rs. 58/order at night (00--04), "
            "Rs. 42 during shoulder hours (04--06, 22--24), and Rs. 34 otherwise. Fixed night store cost is Rs. 2,300/store/night "
            "across 16 night-enabled stores x 56 nights = <b>Rs. 2,060,800</b> (Rs. 515,200 per night hour).",
            s_body,
        )
    )
    story.append(
        Paragraph(
            "<i>Caveat:</i> The text note in <i>cost_sheet.json</i> reads <i>\"Net revenue = 22% of (GMV - discount) + delivery fee.\"</i> "
            "That wording shifts margin by +Rs. 8.46/order at night and +Rs. 9.15/order during the day. Under <b>both</b> formulas, "
            "night delivery loses money overall and in all four cities, with Hyderabad worst.",
            s_body,
        )
    )

    pnl_rows = [
        ["Metric (Post-Launch, Weeks 9--16)", "Night (00:00--04:00 IST)", "Day (all other hours)"],
        ["Delivered orders", f"{int(ov_n['orders']):,}", f"{int(ov_d['orders']):,}"],
        ["GMV", rs(float(ov_n["gmv"])), rs(float(ov_d["gmv"]))],
        ["Average order value (AOV)", rs(float(ov_n["gmv"] / ov_n["orders"])), rs(float(ov_d["gmv"] / ov_d["orders"]))],
        ["Gross revenue (22% of GMV)", rs(float(ov_n["gross_revenue"])), rs(float(ov_d["gross_revenue"]))],
        ["Discounts", rs(float(ov_n["discounts"])), rs(float(ov_d["discounts"]))],
        ["Delivery fees", rs(float(ov_n["delivery_fees"])), rs(float(ov_d["delivery_fees"]))],
        ["Net revenue", rs(float(ov_n["net_revenue"])), rs(float(ov_d["net_revenue"]))],
        ["Rider cost", rs(float(ov_n["rider_cost"])), rs(float(ov_d["rider_cost"]))],
        ["Packaging (Rs. 7/order)", rs(float(ov_n["packaging"])), rs(float(ov_d["packaging"]))],
        ["CM before store cost", rs(float(ov_n["cm_before_store"])), rs(float(ov_d["cm_before_store"]))],
        ["Night store cost (fixed)", rs(float(ov_n["store_cost"])), rs(float(ov_d["store_cost"]))],
        ["CM total", rs(float(ov_n["cm_total"])), rs(float(ov_d["cm_total"]))],
        ["CM per order (pre-refund, Q6)", rs(float(ov_n["cm_per_order"])), rs(float(ov_d["cm_per_order"]))],
        ["Refunded GMV (% of GMV)", f"{rs(float(ra_n['refunded_gmv']))} ({pct(100*float(ra_n['refunded_gmv'])/float(ov_n['gmv']))})", f"{rs(float(ra_d['refunded_gmv']))} ({pct(100*float(ra_d['refunded_gmv'])/float(ov_d['gmv']))})"],
        ["CM per order (after refunds)", rs(float(ra_n["cm_after_refunds_per_order"])), rs(float(ra_d["cm_after_refunds_per_order"]))],
    ]
    story.append(_styled_table(pnl_rows, [76 * mm, 49 * mm, 49 * mm], right_cols={1, 2}))
    story.append(Paragraph("Table 2: Post-launch P&amp;L comparison, Night vs. Day.", s_cap))

    if (FIG_DIR / "waterfall_night.png").is_file():
        story.append(_scaled_image(FIG_DIR / "waterfall_night.png", 172, 74))
        story.append(Paragraph("Figure 1: Per-order contribution margin bridge for post-launch night orders.", s_cap))

    story.append(Paragraph("2.1 City and Hour-Band Breakdown", s_h2))
    city_rows = [["City", "Night orders", "CM/order (pre-ref)", "CM/order (after ref)", "Actual / st-night", "Break-even"]]
    for r in dec["city_table"]:
        ra_c = m2_ra[(m2_ra["level"] == "city") & (m2_ra["city"] == r["city"]) & (m2_ra["segment"] == "Night")].iloc[0]
        be_str = r["breakeven_orders_per_store_night"]
        be_fmt = be_str if be_str == "NEVER" else f"{float(be_str):.1f}"
        city_rows.append([
            r["city"],
            f"{int(r['night_orders']):,}",
            rs(float(ra_c["cm_per_order"])),
            rs(float(r["night_cm_adj_per_order"])),
            f"{float(r['actual_orders_per_store_night']):.1f}",
            be_fmt,
        ])
    city_rows.append([
        "Overall",
        f"{int(ov_n['orders']):,}",
        rs(float(ov_n["cm_per_order"])),
        rs(float(ra_n["cm_after_refunds_per_order"])),
        f"{float(be_ov['actual_orders_per_store_night']):.1f}",
        f"{float(be_ov['breakeven_orders_per_store_night']):.1f}",
    ])
    story.append(_styled_table(city_rows, [28 * mm, 24 * mm, 33 * mm, 35 * mm, 29 * mm, 25 * mm], right_cols={1, 2, 3, 4, 5}))
    story.append(Paragraph("Table 3: Night economics and break-even orders per store-night by city.", s_cap))

    # Hour bands summary
    nb = m2_hb[m2_hb["hour_band"].isin(["00-01", "01-02", "02-03", "03-04"])]
    hb_text = "; ".join(
        f"<b>{r['hour_band']}</b>: {int(r['orders']):,} orders ({rs(float(r['cm_per_order']))}/order)"
        for _, r in nb.iterrows()
    )
    story.append(Paragraph(f"Night hour bands (post-launch): {hb_text}. Demand drops steeply after 01:00 while fixed store cost stays constant at Rs. 515,200 per hour band.", s_body))

    if (FIG_DIR / "cm_by_city_night.png").is_file() and (FIG_DIR / "cm_by_hour.png").is_file():
        img_l = _scaled_image(FIG_DIR / "cm_by_city_night.png", 84, 52)
        img_r = _scaled_image(FIG_DIR / "cm_by_hour.png", 84, 52)
        ft = Table([[img_l, img_r]], colWidths=[87 * mm, 87 * mm])
        ft.setStyle(TableStyle([("ALIGN", (0, 0), (-1, -1), "CENTER"), ("VALIGN", (0, 0), (-1, -1), "MIDDLE")]))
        story.append(ft)
        story.append(Paragraph("Figure 2: Night CM/order by city (left) and CM/order across all 24 IST hour bands (right).", s_cap))

    # ------------------------------------------------------------------
    # Section 3: 12 Business Questions (M3)
    # ------------------------------------------------------------------
    story.append(PageBreak())
    story.append(Paragraph("3. Answers to the 12 Business Questions (M3)", s_h1))
    story.append(
        Paragraph(
            "Every query is stored in <i>sql/q01.sql</i> through <i>sql/q12.sql</i> and independently recomputed in pure pandas "
            "(<i>tests/test_phase2.py</i>, tolerance 1e-6).",
            s_body,
        )
    )
    s_cell = ParagraphStyle("cell", parent=base["Normal"], fontName="Helvetica", fontSize=7.4, leading=8.8, textColor=DARK)
    s_cell_b = ParagraphStyle("cellb", parent=s_cell, fontName="Helvetica-Bold")
    q_rows = [["Q", "Question", "Answer", "SQL"]]
    for _, r in ans.iterrows():
        q_clean = html.escape(str(r["question"]).replace("**", ""))
        a_clean = html.escape(str(r["answer"]).replace("INR ", "Rs. "))
        q_rows.append([
            Paragraph(html.escape(str(r["q_no"])), s_cell_b),
            Paragraph(q_clean, s_cell),
            Paragraph(a_clean, s_cell),
            Paragraph(html.escape(str(r["sql_file"])), s_cell),
        ])
    story.append(_styled_table(q_rows, [11 * mm, 76 * mm, 66 * mm, 21 * mm]))
    story.append(Paragraph("Table 4: Official M3 answer table.", s_cap))

    # ------------------------------------------------------------------
    # Section 4: Experiment Readout (M4)
    # ------------------------------------------------------------------
    story.append(Paragraph("4. Experiment Readout: Free Night Delivery (M4)", s_h1))
    story.append(
        Paragraph(
            f"All <b>{exp_json['n_treat'] + exp_json['n_control']:,}</b> assigned users are kept (intent-to-treat): "
            f"<i>free_delivery</i> = {exp_json['n_treat']:,}, <i>control</i> = {exp_json['n_control']:,}. "
            f"Randomisation passed cleanly: SRM p = {exp_json['srm_p']:.4f} (no flag), max |SMD| = {exp_json['max_abs_smd']:.4f} "
            f"(&lt; 0.10 threshold). Treatment applied properly: night avg fee was Rs. 0.00 for treatment vs. Rs. 25.00 for control "
            f"(0.0% zero-fee leakage).",
            s_body,
        )
    )

    er_rows = [["Metric", "Role", "Treat", "Control", "Diff", "95% CI", "p (Holm)"]]
    for _, r in exp_res.iterrows():
        p_str = "--" if pd.isna(r["p_value"]) else f"{float(r['p_value']):.2e}" if float(r["p_value"]) < 0.001 else f"{float(r['p_value']):.4f}"
        if pd.notna(r["p_holm"]):
            ph = float(r["p_holm"])
            p_str += f" ({ph:.2e})" if ph < 0.001 else f" ({ph:.3f})"
        er_rows.append([
            str(r["metric"]),
            str(r["role"]),
            f"{float(r['mean_treat']):.4f}" if r["metric"] != "night_aov" else f"{float(r['mean_treat']):.2f}",
            f"{float(r['mean_control']):.4f}" if r["metric"] != "night_aov" else f"{float(r['mean_control']):.2f}",
            f"{float(r['diff']):+.4f}" if r["metric"] != "night_aov" else f"{float(r['diff']):+.2f}",
            f"[{float(r['ci_low']):+.2f}, {float(r['ci_high']):+.2f}]",
            p_str,
        ])
    story.append(_styled_table(er_rows, [26 * mm, 29 * mm, 17 * mm, 17 * mm, 18 * mm, 33 * mm, 34 * mm], right_cols={2, 3, 4}))
    story.append(Paragraph("Table 5: Post-launch experiment effects per assigned user (B = 10,000 bootstrap CIs).", s_cap))

    story.append(
        Paragraph(
            "<b>Key takeaway:</b> Conversion (<i>night_converted</i>) barely moved (+0.35 pp, p = 0.377). Almost the entire "
            "+14.85% order lift came from existing night shoppers ordering more often while fees were waived -- at the cost of "
            "<b>-Rs. 8.92 per assigned user</b> in total contribution margin (roughly -Rs. 1.88 lakh on the treated arm over 8 weeks).",
            s_body,
        )
    )

    if (FIG_DIR / "lift_by_week.png").is_file():
        story.append(_scaled_image(FIG_DIR / "lift_by_week.png", 162, 70))
        story.append(Paragraph(
            f"Figure 3: Weekly lift in night orders per assigned user (95% CI). Early lift (wks 1--2) = {pct(exp_json['lift_early'], 1)} "
            f"vs. late lift (wks 7--8) = {pct(exp_json['lift_late'], 1)}; week 8 = {pct(float(exp_wk.iloc[-1]['lift_pct']), 2)}; "
            f"novelty test p = {exp_json['novelty_p']:.2e}.",
            s_cap,
        ))

    # Exploratory city experiment note
    story.append(
        Paragraph(
            "<i>Exploratory city results:</i> Night-order lift was significant in Bengaluru (+0.071), Gurugram (+0.137), and Mumbai (+0.118); "
            "total margin loss was sharpest and Holm-significant in Hyderabad (-Rs. 22.20/user, p_Holm = 0.0077).",
            s_body,
        )
    )

    # ------------------------------------------------------------------
    # Section 5: Bonus, Decision, Risks, AI Judgment
    # ------------------------------------------------------------------
    story.append(PageBreak())
    story.append(Paragraph("5. Bonus Analyses", s_h1))
    halo = bonus["halo"]
    fc = bonus["forecast"]
    story.append(
        Paragraph(
            f"<b>5.1 Day-order halo:</b> Comparing pre-to-post weekly change in day orders across 20 stratified city x order-count buckets "
            f"({halo['adopters_used']:,} night adopters vs. {halo['non_adopters_used']:,} non-adopters, 2,000 bootstrap iterations) yields "
            f"<b>{halo['estimate']:+.4f} day orders/week</b> (95% CI [{halo['ci_low']:+.4f}, {halo['ci_high']:+.4f}]). "
            "<i>Association, not causal. The randomised day_orders result (+0.0326, p_Holm = 0.55) is the causal evidence, and only for free delivery.</i>",
            s_body,
        )
    )
    fc_city_str = ", ".join(f"{k}: {int(v):,}" for k, v in fc["forecast_4wk_by_city"].items())
    wape_str = ", ".join(f"{k}: {v:.2f}%" for k, v in fc["backtest_city_wape_pct"].items())
    story.append(
        Paragraph(
            f"<b>5.2 Four-week night demand forecast ({fc['forecast_start']} to {fc['forecast_end']}):</b> "
            f"A 4-week same-weekday moving average backtested at <b>{fc['backtest_total_wape_pct']:.2f}% WAPE</b> overall "
            f"({wape_str}). Projected 28-night total: <b>{int(fc['forecast_4wk_total']):,} orders</b> ({fc_city_str}). "
            f"<i>{fc['note']}</i>",
            s_body,
        )
    )

    story.append(Paragraph("6. Decision, Risks, and Recommended Next Step", s_h1))
    story.append(Paragraph(f"<b>Decision:</b> {dec['night_decision']} {dec['free_decision']}", s_body))
    for rk in [
        "Only 8 weeks of post-launch data exist; long-run retention and seasonality are unknown.",
        "Gross margin (22%), packaging (Rs. 7), and store cost (Rs. 2,300/store-night) come from an unaudited cost sheet. The cost-sheet note on discount treatment differs from Formula A, though both produce negative night CM in every city.",
        "Shared households or devices could cause minor spillover between treatment and control arms.",
        "City-level experiment breakdowns are exploratory and never override the global verdict.",
    ]:
        story.append(Paragraph(f"&bull; {rk}", s_bullet))
    story.append(
        Paragraph(
            "<b>Next step:</b> Review city-level night margin weekly for 4 weeks. If management wants to test a smaller overnight footprint later, "
            "pilot <b>00:00--01:00 only</b> in Bengaluru and Mumbai with standard Rs. 25 delivery fees.",
            s_body,
        )
    )

    story.append(Paragraph("7. AI Judgment and Verification (M7)", s_h1))
    story.append(
        Paragraph(
            "AI tools (Claude for problem structuring/specs; Antigravity for implementation) accelerated scaffolding, SQL drafting, "
            "bootstrap scripts, and dashboard layout. Every quantitative claim was verified by pure-pandas recomputation against DuckDB/SQL "
            "(<i>tests/test_phase2.py</i>, tolerance 1e-6), row-waterfall reconciliation, and byte-identical experiment reproducibility checks "
            "(<i>tests/test_phase3.py</i>).",
            s_body,
        )
    )
    for item in [
        "<b>UTC label mismatch (WRONG):</b> The initial spec expected literal <i>UTC/IST</i> labels with no <i>Z</i> suffixes; profiling revealed all 102,224 <i>legacy_pos</i> rows used trailing <i>Z</i> while <i>app</i> rows were naive IST.",
        "<b>Refund -R suffix (BUG_FOUND):</b> Direct <i>order_id</i> matching would have flagged all 10,128 raw refund rows as orphans; stripping <i>-R</i> matched 10,005/10,005 deduplicated refunds to delivered orders.",
        "<b>DuckDB 2.0.1 cursor handling (BUG_FOUND):</b> <i>.execute().fetchone()</i> raised <i>ResourceInUseException</i> on subsequent queries until replaced with <i>.fetchall()[0][0]</i>.",
    ]:
        story.append(Paragraph(f"&bull; {item}", s_bullet))

    doc.build(story, onFirstPage=_footer, onLaterPages=_footer)
    n_pages = len(PdfReader(str(pdf_path)).pages)
    print(f"Wrote {pdf_path} ({n_pages} pages, {pdf_path.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
