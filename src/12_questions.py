"""Step 2.2: Execute sql/q01.sql .. sql/q12.sql and write outputs/answers.csv, answers.md, results.json."""

import json
import re
from pathlib import Path

import duckdb
import pandas as pd

from config import DB_PATH, DOCS, OUT, ROOT

SQL_DIR = ROOT / "sql"


def load_questions() -> dict[int, str]:
    text = (DOCS / "questions.txt").read_text(encoding="utf-8")
    qs: dict[int, str] = {}
    for line in text.splitlines():
        m = re.match(r"^\s*(\d+)\.\s+(.*)$", line)
        if m:
            qs[int(m.group(1))] = m.group(2).replace("**", "").strip()
    assert len(qs) == 12, f"Expected 12 questions in docs/questions.txt, got {len(qs)}"
    return qs


def md_table(headers: list[str], rows: list[list[object]]) -> str:
    def esc(val: object) -> str:
        return str(val).replace("|", "\\|").replace("\n", " ").replace("\r", " ")

    lines = [
        "| " + " | ".join(esc(h) for h in headers) + " |",
        "| " + " | ".join("---" for _ in headers) + " |",
    ]
    for r in rows:
        lines.append("| " + " | ".join(esc(v) for v in r) + " |")
    return "\n".join(lines)


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    questions = load_questions()
    con = duckdb.connect(str(DB_PATH), read_only=True)

    # Register p1 table from Phase 1 answers with numeric q_no (1, 10, 11) so q10.sql & q11.sql work verbatim
    p1_raw = pd.read_csv(OUT / "answers_phase1.csv")
    p1 = pd.DataFrame(
        {
            "q_no": p1_raw["q_no"].astype(str).str.upper().str.replace("Q", "", regex=False).astype(int),
            "answer": pd.to_numeric(p1_raw["answer"]),
        }
    )
    con.register("p1", p1)

    formula = str(con.execute("SELECT formula FROM cost_params").fetchall()[0][0])

    # Run all 12 SQL files and save outputs/qNN_result.csv
    q_dfs: dict[int, pd.DataFrame] = {}
    for i in range(1, 13):
        sql_path = SQL_DIR / f"q{i:02d}.sql"
        sql_text = sql_path.read_text(encoding="utf-8")
        res_df = con.execute(sql_text).df()
        detail_path = OUT / f"q{i:02d}_result.csv"
        res_df.to_csv(detail_path, index=False)
        q_dfs[i] = res_df
        print(f"Executed sql/q{i:02d}.sql -> outputs/q{i:02d}_result.csv ({len(res_df)} rows)")

    # Assertions from Section 4
    # Q1: delivered_orders == distinct_orders
    q1_deliv = int(q_dfs[1].loc[0, "delivered_orders"])
    q1_dist = int(q_dfs[1].loc[0, "distinct_orders"])
    assert q1_deliv == q1_dist, f"Q1 mismatch: {q1_deliv} != {q1_dist}"

    # Q7: every city in store_cost_hourly also appears in Q7
    sc_cities = set(con.execute("SELECT DISTINCT city FROM store_cost_hourly").df()["city"])
    q7_cities = set(q_dfs[7]["city"])
    assert sc_cities.issubset(q7_cities), f"Cities in store_cost_hourly missing from Q7: {sc_cities - q7_cities}"

    # Q12: log night orders since launch whose customer_id is not in assignment
    n_unassigned_night = int(
        con.execute(
            """
            SELECT COUNT(*)
            FROM orders_clean o
            LEFT JOIN assignment s ON s.customer_id = o.customer_id
            WHERE o.is_post_launch AND o.is_night AND s.customer_id IS NULL
            """
        ).fetchall()[0][0]
    )
    print(f"  [Q12 log] Night orders since launch with customer_id NOT in assignment: {n_unassigned_night:,}")

    # Extract formatted answers and raw numeric results
    q2_df = q_dfs[2]
    q2_text = "; ".join(
        f"#{int(r['rank'])} {r['city']} INR {float(r['net_gmv']):,.2f}" for _, r in q2_df.iterrows()
    )
    q2_raw = {str(r["city"]): float(r["net_gmv"]) for _, r in q2_df.iterrows()}

    q3_pct = float(q_dfs[3].loc[0, "night_share_pct"])
    q3_night = int(q_dfs[3].loc[0, "night_orders"])
    q3_total = int(q_dfs[3].loc[0, "total_orders"])

    q4_night = float(q_dfs[4].loc[q_dfs[4]["segment"] == "night", "aov"].iloc[0])
    q4_day = float(q_dfs[4].loc[q_dfs[4]["segment"] == "day", "aov"].iloc[0])

    q5_night = float(q_dfs[5].loc[q_dfs[5]["segment"] == "night", "on_time_pct"].iloc[0])
    q5_day = float(q_dfs[5].loc[q_dfs[5]["segment"] == "day", "on_time_pct"].iloc[0])

    q6_night = float(q_dfs[6].loc[q_dfs[6]["segment"] == "night", "cm_per_order"].iloc[0])
    q6_day = float(q_dfs[6].loc[q_dfs[6]["segment"] == "day", "cm_per_order"].iloc[0])

    q7_df = q_dfs[7]
    worst_city = str(q7_df.iloc[0]["city"])
    worst_city_cm = float(q7_df.iloc[0]["cm_per_night_order"])
    city_night_cm = {str(r["city"]): float(r["cm_per_night_order"]) for _, r in q7_df.iterrows()}

    q8_rate = float(q_dfs[8].loc[0, "repeat_rate_pct"])
    q8_cust = int(q_dfs[8].loc[0, "night_customers"])
    q8_rep = int(q_dfs[8].loc[0, "repeaters"])

    q9_night = float(q_dfs[9].loc[q_dfs[9]["segment"] == "night", "refund_rate_pct"].iloc[0])
    q9_day = float(q_dfs[9].loc[q_dfs[9]["segment"] == "day", "refund_rate_pct"].iloc[0])

    q10_val = int(q_dfs[10].loc[0, "duplicate_rows_removed"])
    q11_val = int(q_dfs[11].loc[0, "raw_rows_utc"])

    q12_df = q_dfs[12]
    q12_free = float(q12_df.loc[q12_df["exp_group"] == "free_delivery", "night_orders_per_assigned_user"].iloc[0])
    q12_ctrl = float(q12_df.loc[q12_df["exp_group"] == "control", "night_orders_per_assigned_user"].iloc[0])
    q12_lift_pct = (q12_free - q12_ctrl) / q12_ctrl * 100.0

    answer_texts = {
        1: f"{q1_deliv:,}",
        2: q2_text,
        3: f"{q3_pct:.2f}% ({q3_night:,} / {q3_total:,})",
        4: f"Night INR {q4_night:,.2f} vs Day INR {q4_day:,.2f}",
        5: f"Night {q5_night:.2f}% vs Day {q5_day:.2f}%",
        6: f"Night INR {q6_night:,.2f} vs Day INR {q6_day:,.2f}",
        7: f"{worst_city} (INR {worst_city_cm:,.2f} per night order)",
        8: f"{q8_rate:.2f}% ({q8_rep:,} / {q8_cust:,})",
        9: f"Night {q9_night:.2f}% vs Day {q9_day:.2f}%",
        10: f"{q10_val:,}",
        11: f"{q11_val:,}",
        12: f"free_delivery {q12_free:.4f} vs control {q12_ctrl:.4f} ({q12_lift_pct:+.2f}% lift)",
    }

    answers_rows = [
        {
            "q_no": f"Q{i}",
            "question": questions[i],
            "answer": answer_texts[i],
            "detail_file": f"outputs/q{i:02d}_result.csv",
            "sql_file": f"sql/q{i:02d}.sql",
        }
        for i in range(1, 13)
    ]
    answers_df = pd.DataFrame(answers_rows)
    answers_df.to_csv(OUT / "answers.csv", index=False)

    md_lines = [
        "# Zippto Night Owl — 12 Business Question Answers (M3)",
        "",
        md_table(
            ["q_no", "question", "answer", "detail_file", "sql_file"],
            [[r["q_no"], r["question"], r["answer"], r["detail_file"], r["sql_file"]] for r in answers_rows],
        ),
        "",
    ]
    (OUT / "answers.md").write_text("\n".join(md_lines), encoding="utf-8")

    # Breakeven summary from m2_breakeven.csv (if present)
    be_path = OUT / "m2_breakeven.csv"
    breakeven_dict: dict[str, object] = {}
    if be_path.is_file():
        be_df = pd.read_csv(be_path)
        for _, r in be_df.iterrows():
            key = "overall" if r["scope"] == "overall" else str(r["city"])
            be_val = r["breakeven_orders_per_store_night"]
            gap_val = r["gap"]
            breakeven_dict[key] = {
                "avg_cm_before_store_per_order": float(r["avg_cm_before_store_per_order"]),
                "store_cost_per_store_night": float(r["store_cost_per_store_night"]),
                "breakeven_orders_per_store_night": "NEVER" if str(be_val) == "NEVER" else float(be_val),
                "actual_orders_per_store_night": float(r["actual_orders_per_store_night"]),
                "gap": "NEVER" if str(gap_val) == "NEVER" else float(gap_val),
            }

    results = {
        "q1": q1_deliv,
        "q2": q2_raw,
        "q3": {"night_share_pct": q3_pct, "night_orders": q3_night, "total_orders": q3_total},
        "q4": {"night_aov": q4_night, "day_aov": q4_day},
        "q5": {"night_on_time_pct": q5_night, "day_on_time_pct": q5_day},
        "q6": {"night_cm_per_order": q6_night, "day_cm_per_order": q6_day},
        "q7": {"worst_city": worst_city, "cm_per_night_order": worst_city_cm, "city_night_cm": city_night_cm},
        "q8": {"repeat_rate_pct": q8_rate, "repeaters": q8_rep, "night_customers": q8_cust},
        "q9": {"night_refund_rate_pct": q9_night, "day_refund_rate_pct": q9_day},
        "q10": q10_val,
        "q11": q11_val,
        "q12": {
            "free_delivery": q12_free,
            "control": q12_ctrl,
            "lift_pct": q12_lift_pct,
            "unassigned_night_orders": n_unassigned_night,
        },
        "night_cm_per_order": q6_night,
        "day_cm_per_order": q6_day,
        "city_night_cm": city_night_cm,
        "worst_city": worst_city,
        "breakeven": breakeven_dict,
        "formula": formula,
    }
    (OUT / "results.json").write_text(json.dumps(results, indent=2), encoding="utf-8")

    con.close()
    print("\n=== ANSWERS TABLE (M3) ===")
    for r in answers_rows:
        print(f"  {r['q_no']:3s}: {r['answer']}")


if __name__ == "__main__":
    main()
