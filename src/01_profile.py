"""Step 1.2: Profile all raw dataset files and write docs/schema_profile.md."""

import pandas as pd

from config import ALIASES, DOCS, RAW
from utils import resolve_columns


def md_table(headers: list[str], rows: list[list[str]]) -> str:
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
    DOCS.mkdir(parents=True, exist_ok=True)
    out_path = DOCS / "schema_profile.md"

    csv_files = sorted(RAW.glob("*.csv"))
    if not csv_files:
        raise FileNotFoundError(f"No CSV files found in {RAW}")

    sections: list[str] = ["# Schema Profile", ""]

    print(f"Profiling {len(csv_files)} CSV files in {RAW} ...")
    orders_df = None

    for path in csv_files:
        df = pd.read_csv(path, dtype=str, keep_default_na=False)
        print(f"  {path.name}: {len(df):,} rows, {len(df.columns)} columns")
        if path.name == "orders.csv":
            orders_df = df

        sections.append(f"## `{path.name}`")
        sections.append("")
        sections.append(f"- **Row count:** {len(df):,}")
        sections.append(f"- **Columns ({len(df.columns)}):** " + ", ".join(f"`{c}`" for c in df.columns))
        sections.append("")

        sections.append("### Empty string counts per column")
        sections.append("")
        empty_rows = [[c, f"{int((df[c] == '').sum()):,}", f"{int((df[c].str.strip() == '').sum()):,}"] for c in df.columns]
        sections.append(md_table(["column", "empty_exact", "empty_after_strip"], empty_rows))
        sections.append("")

        sections.append("### Sample rows (first 5)")
        sections.append("")
        sample_rows = df.head(5).values.tolist()
        sections.append(md_table(list(df.columns), sample_rows))
        sections.append("")

    # Extra profiling for orders.csv
    if orders_df is not None:
        req = resolve_columns(orders_df.columns, ALIASES["orders"], required=True)
        opt = resolve_columns(orders_df.columns, ALIASES["orders_optional"], required=False)

        sections.append("## Extra Profiling: `orders.csv`")
        sections.append("")
        sections.append("### Resolved column mapping")
        sections.append("")
        map_rows = [[k, v, "required"] for k, v in req.items()] + [[k, v, "optional"] for k, v in opt.items()]
        sections.append(md_table(["logical", "raw", "group"], map_rows))
        sections.append("")

        # Distinct values and counts: status, source_system, raw city column
        for logical, raw_col in [
            ("status", req["status"]),
            ("source_system", req["source_system"]),
            ("city", opt.get("city")),
        ]:
            if raw_col is None:
                continue
            vc = orders_df[raw_col].value_counts(dropna=False)
            sections.append(f"### Distinct values: `{raw_col}` (logical: `{logical}`, {len(vc)} distinct)")
            sections.append("")
            rows = [[repr(k), f"{int(v):,}"] for k, v in vc.items()]
            sections.append(md_table(["raw_value", "count"], rows))
            sections.append("")

        # Top 30 promo_code values
        if "promo_code" in opt:
            pcol = opt["promo_code"]
            vc = orders_df[pcol].value_counts(dropna=False)
            sections.append(f"### Top 30 values: `{pcol}` (logical: `promo_code`, {len(vc)} distinct total)")
            sections.append("")
            rows = [[repr(k), f"{int(v):,}"] for k, v in vc.head(30).items()]
            sections.append(md_table(["raw_value", "count"], rows))
            sections.append("")

        # Timestamp min/max and 10 sample timestamp strings per source_system value
        ts_col = req["placed_at"]
        src_col = req["source_system"]
        sections.append(f"### Timestamp strings: `{ts_col}`")
        sections.append("")
        sections.append(f"- **Min raw timestamp string:** `{orders_df[ts_col].min()}`")
        sections.append(f"- **Max raw timestamp string:** `{orders_df[ts_col].max()}`")
        sections.append("")
        sections.append("#### 10 sample timestamp strings per `source_system` value")
        sections.append("")
        ts_rows = []
        for src_val in sorted(orders_df[src_col].unique()):
            sub = orders_df.loc[orders_df[src_col] == src_val, ts_col]
            samples = sub.head(10).tolist()
            for idx, s in enumerate(samples, start=1):
                ts_rows.append([repr(src_val), str(idx), repr(s)])
        sections.append(md_table(["source_system", "sample_n", "raw_timestamp"], ts_rows))
        sections.append("")

        # Number of rows where amount column parses as a number < 0
        amt_col = req["gmv"]
        amt_num = pd.to_numeric(orders_df[amt_col], errors="coerce")
        n_neg = int((amt_num < 0).sum())
        n_zero = int((amt_num == 0).sum())
        n_nonnum = int(((orders_df[amt_col].str.strip() != "") & amt_num.isna()).sum())
        sections.append(f"### Amount column `{amt_col}` (logical: `gmv`)")
        sections.append("")
        sections.append(f"- **Rows where `{amt_col}` parses as `< 0`:** {n_neg:,}")
        sections.append(f"- **Rows where `{amt_col}` parses as `== 0`:** {n_zero:,}")
        sections.append(f"- **Rows where `{amt_col}` is non-empty & non-numeric:** {n_nonnum:,}")
        sections.append("")

        # Optional is_test breakdown if present
        if "is_test" in opt:
            tcol = opt["is_test"]
            vc = orders_df[tcol].value_counts(dropna=False)
            sections.append(f"### Distinct values: `{tcol}` (logical: `is_test`)")
            sections.append("")
            rows = [[repr(k), f"{int(v):,}"] for k, v in vc.items()]
            sections.append(md_table(["raw_value", "count"], rows))
            sections.append("")

    # Full text of cost_sheet.json and cost_rider_by_hour.csv
    for fname in ["cost_sheet.json", "cost_rider_by_hour.csv"]:
        fpath = RAW / fname
        sections.append(f"## Full text: `{fname}`")
        sections.append("")
        lang = "json" if fname.endswith(".json") else "csv"
        if fpath.is_file():
            sections.append(f"```{lang}")
            sections.append(fpath.read_text(encoding="utf-8").rstrip("\n"))
            sections.append("```")
        else:
            sections.append(f"_File not found: {fpath}_")
        sections.append("")

    out_path.write_text("\n".join(sections), encoding="utf-8")
    print(f"Wrote {out_path}")
    print("PROFILE DONE, review docs/schema_profile.md")


if __name__ == "__main__":
    main()
