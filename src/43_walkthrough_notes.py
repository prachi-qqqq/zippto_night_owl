"""Generate docs/walkthrough_notes.md from outputs/ and docs/."""

import json

import pandas as pd

from config import DOCS, OUT


def main() -> None:
    ans = pd.read_csv(OUT / "answers.csv").set_index("q_no")["answer"].to_dict()
    dq = pd.read_csv(OUT / "dq_log.csv").set_index("issue_id")
    res = json.loads((OUT / "results.json").read_text(encoding="utf-8"))
    exp = json.loads((OUT / "experiment.json").read_text(encoding="utf-8"))
    dec = json.loads((OUT / "decision_inputs.json").read_text(encoding="utf-8"))
    be = pd.read_csv(OUT / "m2_breakeven.csv")
    be_ov = be[be["scope"] == "overall"].iloc[0]

    lines = [
        "# Walkthrough Notes",
        "",
        "## 1. Duplicate key and number removed",
        f"- Key: `order_id + '|' + is_refund_row` (`keep='first'` in file order).",
        f"- Removed: **{ans['Q10']}** duplicate rows (`{dq.loc['DQ02_DUPLICATES', 'rows_before']}` -> `{dq.loc['DQ02_DUPLICATES', 'rows_after']}`).",
        "",
        "## 2. How test orders were identified and how many per rule",
        f"- Detection rule: {dq.loc['DQ03_TEST_ORDERS', 'detection_rule']}.",
        f"- Total removed (incl. linked refunds): **{dq.loc['DQ03_TEST_ORDERS', 'rows_affected']}** rows.",
        "",
        "## 3. UTC conversion and how many orders would have changed bucket",
        f"- Raw UTC rows (**Q11**): **{ans['Q11']}** (`{dq.loc['DQ01_UTC_TIMESTAMPS', 'detection_rule']}`).",
        f"- Fix: {dq.loc['DQ01_UTC_TIMESTAMPS', 'fix']}.",
        "",
        "## 4. Margin formula and why empty store-nights are included",
        f"- Formula **{res['formula']}**: `gross_revenue = gmv * {dec['gm_pct']}`, `net_revenue = gross_revenue - discount + delivery_fee`, `cm_before_store = net_revenue - rider_cost - packaging`.",
        "- Empty store-nights are included in `store_cost_hourly` (`16` night stores × `56` nights × `Rs 2,300` = `Rs 2,060,800`) because dark-store operating cost is incurred whether or not an order arrives.",
        f"- Overall break-even: **{be_ov['breakeven_orders_per_store_night']:.2f}** vs **{be_ov['actual_orders_per_store_night']:.2f}** actual orders/store-night.",
        "",
        "## 5. Why all assigned users are the Q12 denominator",
        "- Intent-to-treat (ITT): dropping non-converting users would introduce selection bias because the treatment itself can change whether a user orders at night.",
        f"- Q12 result: **{ans['Q12']}** (`n_treat={exp['n_treat']:,}`, `n_control={exp['n_control']:,}`).",
        "",
        "## 6. SRM, balance, novelty results and what they mean for the verdict",
        f"- SRM chi-square `p = {exp['srm_p']:.4f}` (`srm_flag = {exp['srm_flag']}`), max `|SMD| = {exp['max_abs_smd']:.4f}` (`balance_flag = {exp['balance_flag']}`), `experiment_valid = {exp['experiment_valid']}`.",
        f"- Novelty: early lift (weeks 1–2) = **{exp['lift_early']:.2f}%** vs late lift (weeks 7–8) = **{exp['lift_late']:.2f}%** (`novelty_p = {exp['novelty_p']:.2e}`, `novelty_flag = {exp['novelty_flag']}`).",
        f"- Verdicts: `growth_verdict = {exp['growth_verdict']}`, `economic_verdict = {exp['economic_verdict']}`.",
        "",
        "## 7. The two decisions and which rule triggered each",
        f"- Night delivery (Rule **{dec['night_rule']}**): **{dec['night_decision']}**",
        f"- Free night delivery (Rule **{dec['free_rule']}**): **{dec['free_decision']}**",
        "",
    ]
    (DOCS / "walkthrough_notes.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote {DOCS / 'walkthrough_notes.md'}")


if __name__ == "__main__":
    main()
