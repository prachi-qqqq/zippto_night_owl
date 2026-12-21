"""Step 2.1: Build data/warehouse.duckdb and docs/assumptions.md."""

import json
import sys
from pathlib import Path
from typing import Any

import duckdb
import pandas as pd

from config import (
    ALIASES,
    CITY_ALIASES,
    CLEAN,
    DATA_START_IST,
    DB_PATH,
    DOCS,
    LAST_NIGHT_DATE,
    LAUNCH_IST,
    NIGHT_HOURS,
    RAW,
)
from utils import append_ai_log, normalize_city_key, resolve_columns, write_blocker

TRUE_SET = {"1", "true", "yes", "y", "t"}
EXP_GROUP_ALIASES = ["group", "exp_group", "variant", "arm", "assignment", "experiment_group"]
RIDER_HOUR_ALIASES = ["hour", "hour_ist", "hr"]


def flatten_dict(d: dict[str, Any], prefix: str = "") -> dict[str, Any]:
    out: dict[str, Any] = {}
    for k, v in d.items():
        key = f"{prefix}.{k}".lower() if prefix else str(k).lower()
        if isinstance(v, dict):
            # Keep dict value if all subkeys look like city names, else recurse
            if v and all(normalize_city_key(sk) in CITY_ALIASES for sk in v.keys()):
                out[key] = v
            else:
                out.update(flatten_dict(v, key))
        else:
            out[key] = v
    return out


def match_cost_key(flat: dict[str, Any], predicate, label: str, required: bool = True) -> str | None:
    matches = [k for k in flat.keys() if predicate(k)]
    if len(matches) == 1:
        return matches[0]
    if len(matches) == 0 and not required:
        return None
    DOCS.mkdir(parents=True, exist_ok=True)
    mismatch_path = DOCS / "cost_sheet_mismatch.md"
    lines = [
        "# Cost Sheet Mismatch",
        "",
        f"Failed key lookup: `{label}` (matches: {matches})",
        "",
        "## Flattened keys",
        "",
    ]
    for k, v in flat.items():
        lines.append(f"- `{k}` = `{v}`")
    mismatch_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    write_blocker(f"cost_sheet.json mismatch for {label}", "src/10_build_warehouse.py:3.3", f"matches={matches}")
    print(f"STOP: cost_sheet mismatch written to {mismatch_path}")
    sys.exit(1)


def main() -> None:
    DOCS.mkdir(parents=True, exist_ok=True)
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)

    # Recreate warehouse each run
    if DB_PATH.exists():
        DB_PATH.unlink()
    con = duckdb.connect(str(DB_PATH))

    # ------------------------------------------------------------------
    # 3.1 Load clean tables into DuckDB
    # ------------------------------------------------------------------
    print("[3.1] Loading clean parquet tables into DuckDB ...")
    clean_tables = ["orders_clean", "refunds_clean", "customers_clean", "stores_clean"]
    for t in clean_tables:
        p = CLEAN / f"{t}.parquet"
        if not p.is_file():
            write_blocker(f"Missing clean parquet {t}", "src/10_build_warehouse.py:3.1", str(p))
            sys.exit(1)
        p_sql = str(p).replace("\\", "/")
        con.execute(f"CREATE OR REPLACE TABLE {t} AS SELECT * FROM read_parquet('{p_sql}')")
        cnt = con.execute(f"SELECT COUNT(*) FROM {t}").fetchall()[0][0]
        print(f"  {t}: {cnt:,} rows")

    # ------------------------------------------------------------------
    # 3.2 assignment table
    # ------------------------------------------------------------------
    print("[3.2] Building assignment table ...")
    ea = pd.read_csv(RAW / "experiment_assignment.csv", dtype=str, keep_default_na=False)
    for col in ea.columns:
        ea[col] = ea[col].str.strip()

    ea_map = resolve_columns(
        ea.columns,
        {
            "customer_id": ALIASES["customers"]["customer_id"],
            "exp_group": EXP_GROUP_ALIASES,
        },
        required=True,
    )
    assignment = pd.DataFrame(
        {
            "customer_id": ea[ea_map["customer_id"]].str.strip(),
            "exp_group": ea[ea_map["exp_group"]].str.strip().str.lower(),
        }
    )
    allowed_groups = {"free_delivery", "control"}
    bad_groups = sorted(set(assignment["exp_group"].unique()) - allowed_groups)
    if bad_groups:
        write_blocker(
            "Invalid exp_group values in experiment_assignment.csv",
            "src/10_build_warehouse.py:3.2",
            f"bad_groups={bad_groups}",
        )
        sys.exit(1)
    if assignment["customer_id"].duplicated().any():
        n_dups = int(assignment["customer_id"].duplicated().sum())
        write_blocker(
            "Duplicate customer_id in experiment_assignment.csv",
            "src/10_build_warehouse.py:3.2",
            f"duplicates={n_dups}",
        )
        sys.exit(1)

    con.register("assignment_df", assignment)
    con.execute("CREATE OR REPLACE TABLE assignment AS SELECT customer_id, exp_group FROM assignment_df")
    grp_counts = con.execute(
        "SELECT exp_group, COUNT(*) AS n FROM assignment GROUP BY exp_group ORDER BY exp_group"
    ).fetchall()
    print(f"  assignment total: {len(assignment):,} rows -> {grp_counts}")

    # ------------------------------------------------------------------
    # 3.3 Cost parameters (cost_sheet.json + cost_rider_by_hour.csv)
    # ------------------------------------------------------------------
    print("[3.3] Loading cost parameters ...")
    cost_raw = json.loads((RAW / "cost_sheet.json").read_text(encoding="utf-8"))
    flat_cost = flatten_dict(cost_raw)
    print(f"  Flattened cost_sheet.json: {flat_cost}")

    pkg_key = match_cost_key(flat_cost, lambda k: "packag" in k, "packaging", required=True)
    store_key = match_cost_key(flat_cost, lambda k: ("store" in k and "night" in k), "night_store_cost", required=True)
    gm_key = match_cost_key(flat_cost, lambda k: "margin" in k, "gross_margin", required=False)

    packaging = float(flat_cost[pkg_key])
    store_cost_raw = flat_cost[store_key]
    if isinstance(store_cost_raw, dict):
        store_cost_by_city: dict[str, float] | None = {}
        for ck, cv in store_cost_raw.items():
            nk = normalize_city_key(ck)
            if nk not in CITY_ALIASES:
                write_blocker(
                    "Unmapped city key in cost_sheet.json store cost",
                    "src/10_build_warehouse.py:3.3",
                    f"city_key={ck}",
                )
                sys.exit(1)
            store_cost_by_city[CITY_ALIASES[nk]] = float(cv)
        store_cost_scalar: float | None = None
    else:
        store_cost_scalar = float(store_cost_raw)
        store_cost_by_city = None

    if gm_key is not None:
        gm_pct = float(flat_cost[gm_key])
        if gm_pct > 1.0:
            gm_pct = gm_pct / 100.0
        formula = "A"
        gross_expr = f"(o.gmv * {gm_pct!r})"
    else:
        gm_pct = 1.0
        formula = "B"
        gross_expr = "o.gmv"

    print(
        f"  Formula={formula}, gm_pct={gm_pct}, packaging={packaging}, "
        f"store_cost={'dict:' + str(store_cost_by_city) if store_cost_by_city else store_cost_scalar}"
    )

    # Check if cost_sheet.json notes describe a different discount treatment and log it
    cost_note = str(cost_raw.get("notes", "")).strip()

    # cost_rider_by_hour.csv
    rc_raw = pd.read_csv(RAW / "cost_rider_by_hour.csv")
    rc_hour_matches = [c for c in rc_raw.columns if c.strip().lower() in RIDER_HOUR_ALIASES]
    rc_cost_matches = [c for c in rc_raw.columns if "cost" in c.strip().lower()]
    if len(rc_hour_matches) != 1 or len(rc_cost_matches) != 1:
        write_blocker(
            "Invalid columns in cost_rider_by_hour.csv",
            "src/10_build_warehouse.py:3.3",
            f"cols={list(rc_raw.columns)}, hour_matches={rc_hour_matches}, cost_matches={rc_cost_matches}",
        )
        sys.exit(1)

    rider_cost = pd.DataFrame(
        {
            "hour_ist": pd.to_numeric(rc_raw[rc_hour_matches[0]], errors="raise").astype("int32"),
            "rider_cost": pd.to_numeric(rc_raw[rc_cost_matches[0]], errors="raise").astype("float64"),
        }
    ).sort_values("hour_ist").reset_index(drop=True)
    if len(rider_cost) != 24 or sorted(rider_cost["hour_ist"].tolist()) != list(range(24)):
        write_blocker(
            "Invalid hours in cost_rider_by_hour.csv",
            "src/10_build_warehouse.py:3.3",
            f"rows={len(rider_cost)}, hours={rider_cost['hour_ist'].tolist()}",
        )
        sys.exit(1)

    con.register("rider_cost_df", rider_cost)
    con.execute("CREATE OR REPLACE TABLE rider_cost AS SELECT hour_ist::INT AS hour_ist, rider_cost::DOUBLE AS rider_cost FROM rider_cost_df")
    print(f"  rider_cost: {len(rider_cost)} rows (hours 0..23)")

    # Store cost parameters table for downstream scripts (single source of truth)
    params_df = pd.DataFrame(
        [
            {
                "formula": formula,
                "gm_pct": gm_pct,
                "packaging": packaging,
                "store_cost_is_city_dict": store_cost_by_city is not None,
                "store_cost_scalar": store_cost_scalar if store_cost_scalar is not None else float("nan"),
                "cost_note": cost_note,
            }
        ]
    )
    con.register("params_df", params_df)
    con.execute("CREATE OR REPLACE TABLE cost_params AS SELECT * FROM params_df")

    # ------------------------------------------------------------------
    # 3.5 store_cost_hourly table
    # ------------------------------------------------------------------
    print("[3.5] Building store_cost_hourly table ...")
    stores_df = con.execute("SELECT * FROM stores_clean").df()
    if "night_flag" in stores_df.columns:
        night_stores = stores_df[stores_df["night_flag"].astype(str).str.strip().str.lower().isin(TRUE_SET)][
            ["store_id", "city"]
        ].copy()
        night_store_rule = "stores_clean.night_flag in {'1','true','yes','y','t'} (case-insensitive)"
    else:
        night_stores_ids = con.execute(
            "SELECT DISTINCT store_id FROM orders_clean WHERE is_post_launch AND is_night"
        ).df()["store_id"]
        night_stores = stores_df[stores_df["store_id"].isin(set(night_stores_ids))][["store_id", "city"]].copy()
        night_store_rule = "stores with >= 1 night order since launch in orders_clean"

    n_night_stores = len(night_stores)
    print(f"  Night-operating stores: {n_night_stores} (rule: {night_store_rule})")
    if n_night_stores == 0:
        write_blocker("Zero night-operating stores found", "src/10_build_warehouse.py:3.5", night_store_rule)
        sys.exit(1)

    night_dates = pd.date_range(start=pd.Timestamp(LAUNCH_IST).normalize(), end=pd.Timestamp(LAST_NIGHT_DATE), freq="D")
    assert len(night_dates) == 56, f"Expected 56 night dates, got {len(night_dates)}"
    start_ts = pd.Timestamp(DATA_START_IST).normalize()

    rows = []
    for _, sr in night_stores.iterrows():
        sid = sr["store_id"]
        city = sr["city"]
        if store_cost_by_city is not None:
            sc_night = float(store_cost_by_city[city])
        else:
            assert store_cost_scalar is not None
            sc_night = store_cost_scalar
        sc_hour = sc_night / 4.0
        for dt in night_dates:
            wk = int(((dt - start_ts).days // 7) + 1)
            for hr in NIGHT_HOURS:
                rows.append(
                    {
                        "store_id": sid,
                        "city": city,
                        "night_date": dt.date(),
                        "week_overall": wk,
                        "hour_ist": int(hr),
                        "store_cost": sc_hour,
                    }
                )

    store_cost_hourly = pd.DataFrame(rows)
    con.register("sch_df", store_cost_hourly)
    con.execute(
        """
        CREATE OR REPLACE TABLE store_cost_hourly AS
        SELECT store_id, city, night_date::DATE AS night_date,
               week_overall::INT AS week_overall, hour_ist::INT AS hour_ist,
               store_cost::DOUBLE AS store_cost
        FROM sch_df
        """
    )
    total_sc = float(con.execute("SELECT SUM(store_cost) FROM store_cost_hourly").fetchall()[0][0])
    if store_cost_scalar is not None:
        expected_sc = n_night_stores * 56 * store_cost_scalar
        assert abs(total_sc - expected_sc) < 1e-6, f"store_cost sum mismatch: {total_sc} != {expected_sc}"
    print(f"  store_cost_hourly: {len(store_cost_hourly):,} rows, SUM(store_cost) = {total_sc:,.2f}")

    # ------------------------------------------------------------------
    # 3.6 orders_margin table
    # ------------------------------------------------------------------
    print("[3.6] Building orders_margin table ...")
    con.execute(
        f"""
        CREATE OR REPLACE TABLE orders_margin AS
        SELECT o.*,
               r.rider_cost,
               {packaging!r}::DOUBLE AS packaging,
               {gross_expr} AS gross_revenue,
               {gross_expr} - o.discount + o.delivery_fee AS net_revenue,
               {gross_expr} - o.discount + o.delivery_fee - r.rider_cost - {packaging!r}::DOUBLE AS cm_before_store
        FROM orders_clean o
        JOIN rider_cost r USING (hour_ist)
        """
    )
    n_oc = int(con.execute("SELECT COUNT(*) FROM orders_clean").fetchall()[0][0])
    n_om = int(con.execute("SELECT COUNT(*) FROM orders_margin").fetchall()[0][0])
    assert n_om == n_oc, f"orders_margin row count {n_om} != orders_clean {n_oc}"
    print(f"  orders_margin: {n_om:,} rows (matches orders_clean)")

    # ------------------------------------------------------------------
    # 3.4 docs/assumptions.md
    # ------------------------------------------------------------------
    print("[3.4] Writing docs/assumptions.md ...")
    # Compute delta vs cost_sheet.json note for transparency
    diff_rows = con.execute(
        f"""
        SELECT CASE WHEN is_night THEN 'Night' ELSE 'Day' END AS seg,
               AVG(({gross_expr} - o.discount + o.delivery_fee)) AS spec_net_rev,
               AVG((({gm_pct!r}::DOUBLE * (o.gmv - o.discount)) + o.delivery_fee)) AS note_net_rev,
               AVG((({gm_pct!r}::DOUBLE * (o.gmv - o.discount)) + o.delivery_fee)
                   - ({gross_expr} - o.discount + o.delivery_fee)) AS delta_per_order
        FROM orders_clean o
        WHERE is_post_launch
        GROUP BY is_night
        ORDER BY seg DESC
        """
    ).fetchall()

    sc_desc = (
        f"per-city dict {store_cost_by_city}"
        if store_cost_by_city is not None
        else f"scalar INR {store_cost_scalar:,.2f} per store per night"
    )
    assumptions_lines = [
        "# Assumptions (Phase 2 — Please Confirm)",
        "",
        f"- **Formula used:** Formula **{formula}** (`gross_margin_on_goods` key `{gm_key}`, value `{gm_pct}`).",
        f"  - `gross_revenue = gmv * {gm_pct}`" if formula == "A" else "  - `gross_revenue = gmv`",
        "  - `net_revenue = gross_revenue - discount + delivery_fee`",
        f"  - `cm_before_store = net_revenue - rider_cost - {packaging}`",
        "  - Night store cost is subtracted afterwards from `store_cost_hourly`, never per order.",
        f"- **Packaging cost per order:** INR `{packaging:,.2f}` (key `{pkg_key}`).",
        f"- **Night store cost:** {sc_desc} (key `{store_key}`), split equally across the 4 night hours `0..3` for all `{n_night_stores}` night-operating stores × `56` nights (`2026-09-28` .. `2026-11-22`), total INR `{total_sc:,.2f}`.",
        "- Rider cost is joined on the IST hour of placement.",
        "- Delivery fee is treated as revenue on top of GMV (not included in GMV).",
        "- Discount is borne by Zippto and subtracted from revenue.",
        f"- **Night-operating stores rule:** {night_store_rule} (`{n_night_stores}` stores).",
        "",
        "## Discrepancy Noted vs `cost_sheet.json` `notes` Field",
        "",
        f"- `cost_sheet.json` note says: `\"{cost_note}\"`",
        "- Spec Section 3.3 Formula A (implemented here per Rule 1) defines `net_revenue = gm_pct * gmv - discount + delivery_fee` (100% of discount borne by Zippto), whereas the `notes` text implies `gm_pct * (gmv - discount) + delivery_fee` (only `22%` of discount reduces Zippto's net revenue).",
        "- Measured impact per post-launch delivered order:",
    ]
    for seg, spec_nr, note_nr, delta in diff_rows:
        assumptions_lines.append(
            f"  - **{seg}:** Formula A net revenue = INR `{spec_nr:,.2f}` vs note formula = INR `{note_nr:,.2f}` (difference = `+INR {delta:,.2f}` per order)."
        )
    assumptions_lines.append("")
    (DOCS / "assumptions.md").write_text("\n".join(assumptions_lines), encoding="utf-8")

    con.close()
    print(f"Warehouse built successfully at {DB_PATH}")


if __name__ == "__main__":
    main()
