"""Step 1.3: Clean raw dataset and produce clean parquet tables, DQ log, waterfall, and Phase 1 answers."""

import re
import sys
from pathlib import Path

import pandas as pd

from config import (
    ALIASES,
    CITY_ALIASES,
    CLEAN,
    DATA_START_IST,
    DOCS,
    IST_OFFSET_MINUTES,
    LAUNCH_IST,
    NIGHT_HOURS,
    OUT,
    RAW,
    SEED,
)
from utils import append_ai_log, normalize_city_key, resolve_columns, write_blocker

TEST_REGEX = re.compile(r"(?i)(^|[^a-z])(test|dummy|qa)([^a-z]|$)")
TRUE_SET = {"1", "true", "yes", "y", "t"}


def stop_with_blocker(title: str, where: str, evidence: str) -> None:
    write_blocker(title, where, evidence)
    print(f"STOP: {title}\n{evidence}")
    sys.exit(1)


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


def map_city_series(s: pd.Series, context: str) -> tuple[pd.Series, int, int, int]:
    """Map raw city strings through CITY_ALIASES; STOP on any unmapped key."""
    stripped = s.astype(str).str.strip()
    n_variants_before = int(stripped.nunique())
    keys = stripped.map(normalize_city_key)
    unmapped_mask = ~keys.isin(CITY_ALIASES)
    if unmapped_mask.any():
        vc = stripped[unmapped_mask].value_counts()
        evidence = "\n".join([f"{repr(k)}: {int(v)}" for k, v in vc.items()])
        stop_with_blocker(f"Unmapped city values in {context}", "src/02_clean.py:6.7", evidence)
    canonical = keys.map(CITY_ALIASES)
    n_changed = int((stripped != canonical).sum())
    n_variants_after = int(canonical.nunique())
    return canonical, n_changed, n_variants_before, n_variants_after


def main() -> None:
    _ = SEED  # deterministic pipeline, no randomness needed in Phase 1
    CLEAN.mkdir(parents=True, exist_ok=True)
    OUT.mkdir(parents=True, exist_ok=True)
    DOCS.mkdir(parents=True, exist_ok=True)

    dq_log: list[dict[str, object]] = []

    def log_dq(
        issue_id: str,
        issue: str,
        detection_rule: str,
        rows_affected: int | str,
        rows_before: int,
        rows_after: int,
        fix: str,
    ) -> None:
        dq_log.append(
            {
                "issue_id": issue_id,
                "issue": issue,
                "detection_rule": detection_rule,
                "rows_affected": rows_affected,
                "rows_before": rows_before,
                "rows_after": rows_after,
                "fix": fix,
            }
        )

    # ------------------------------------------------------------------
    # 6.1 Load and map columns
    # ------------------------------------------------------------------
    print("[6.1] Loading raw orders.csv ...")
    raw = pd.read_csv(RAW / "orders.csv", dtype=str, keep_default_na=False)
    raw["raw_row_id"] = range(1, len(raw) + 1)
    N_RAW = len(raw)
    print(f"  N_RAW = {N_RAW:,}")

    req_map = resolve_columns(raw.columns.drop("raw_row_id"), ALIASES["orders"], required=True)
    opt_map = resolve_columns(raw.columns.drop("raw_row_id"), ALIASES["orders_optional"], required=False)
    rename_map = {v: k for k, v in {**req_map, **opt_map}.items()}
    orig_cols_raw = [c for c in raw.columns if c != "raw_row_id"]

    # Track exact duplicates across ALL original columns before renaming/normalizing
    n_exact_dups = int(raw.duplicated(subset=orig_cols_raw, keep="first").sum())

    df = raw.rename(columns=rename_map).copy()

    # Load dimension tables
    customers_raw = pd.read_csv(RAW / "customers.csv", dtype=str, keep_default_na=False)
    c_req = resolve_columns(customers_raw.columns, ALIASES["customers"], required=True)
    c_opt = resolve_columns(customers_raw.columns, ALIASES["customers_optional"], required=False)
    customers = customers_raw.rename(columns={v: k for k, v in {**c_req, **c_opt}.items()}).copy()

    stores_raw = pd.read_csv(RAW / "stores.csv", dtype=str, keep_default_na=False)
    s_req = resolve_columns(stores_raw.columns, ALIASES["stores"], required=True)
    s_opt = resolve_columns(stores_raw.columns, ALIASES["stores_optional"], required=False)
    stores = stores_raw.rename(columns={v: k for k, v in {**s_req, **s_opt}.items()}).copy()

    # Track whitespace/case differences fixed in 6.1 (before mutating)
    ws_case_mask = pd.Series(False, index=df.index)
    str_cols = [c for c in df.columns if c != "raw_row_id"]
    for col in str_cols:
        orig_s = df[col]
        stripped_s = orig_s.str.strip()
        if col in {"status", "source_system", "promo_code"}:
            norm_s = stripped_s.str.upper()
        else:
            norm_s = stripped_s
        ws_case_mask |= orig_s != norm_s
        df[col] = norm_s
    n_ws_case_fixed = int(ws_case_mask.sum())

    # Strip dimension string columns
    for col in customers.columns:
        customers[col] = customers[col].str.strip()
    for col in stores.columns:
        stores[col] = stores[col].str.strip()

    # Numeric casts
    num_cols = ["gmv", "discount", "delivery_fee", "promised_min", "delivered_min"]
    for col in num_cols:
        orig_str = df[col]
        parsed = pd.to_numeric(orig_str, errors="coerce")
        n_nonnum = int(((orig_str != "") & parsed.isna()).sum())
        n_missing = int((orig_str == "").sum())
        if n_nonnum > 0:
            log_dq(
                f"DQ_NONNUMERIC_{col}",
                f"Non-numeric values in {col}",
                f"non-empty string failing pd.to_numeric(errors='coerce')",
                n_nonnum,
                N_RAW,
                N_RAW,
                "coerced to NaN",
            )
        if n_missing > 0:
            log_dq(
                f"DQ_MISSING_{col}",
                f"Missing (empty) values in {col}",
                f"raw string == '' after strip",
                n_missing,
                N_RAW,
                N_RAW,
                "converted to NaN",
            )
        df[col] = parsed

    print(f"  Whitespace/case diffs fixed: {n_ws_case_fixed:,}")
    print(f"  Exact duplicate rows across all original columns: {n_exact_dups:,}")

    # ------------------------------------------------------------------
    # 6.2 Q11: count UTC rows (before anything is removed)
    # ------------------------------------------------------------------
    print("[6.2] Identifying UTC rows (Q11) ...")
    src_vals = sorted(df["source_system"].unique().tolist())
    print(f"  Distinct source_system values: {src_vals}")

    # Per schema profile: source_system values are 'APP' and 'LEGACY_POS'.
    # 'LEGACY_POS' timestamps are ISO-8601 UTC ending in 'Z'; 'APP' timestamps are naive IST.
    has_z = df["placed_at"].str.endswith("Z")
    if all(("UTC" in v or "IST" in v) for v in src_vals):
        is_utc = df["source_system"].str.contains("UTC", regex=False)
        is_ist = df["source_system"].str.contains("IST", regex=False)
        if (is_utc.sum() == 0) or (is_ist.sum() == 0) or (~(is_utc | is_ist)).any():
            stop_with_blocker(
                "Invalid source_system UTC/IST values",
                "src/02_clean.py:6.2",
                f"Distinct values: {src_vals}",
            )
        utc_rule = "source_system contains 'UTC'"
    elif set(src_vals) == {"APP", "LEGACY_POS"}:
        # Verify exact alignment between source_system and trailing 'Z'
        mismatches = int(((df["source_system"] == "LEGACY_POS") != has_z).sum())
        if mismatches > 0:
            stop_with_blocker(
                "source_system vs trailing Z mismatch",
                "src/02_clean.py:6.2",
                f"mismatches={mismatches}",
            )
        is_utc = df["source_system"] == "LEGACY_POS"
        is_ist = df["source_system"] == "APP"
        utc_rule = "source_system == 'LEGACY_POS' (100% ISO-8601 UTC ending in 'Z')"
        print("  NOTE: Mapped 'LEGACY_POS' -> UTC (all end with 'Z') and 'APP' -> IST (naive).")
    else:
        stop_with_blocker(
            "Unexpected source_system values",
            "src/02_clean.py:6.2",
            f"Distinct source_system values: {src_vals}",
        )

    N_UTC_ROWS = int(is_utc.sum())
    print(f"  N_UTC_ROWS (Q11) = {N_UTC_ROWS:,} | IST rows = {int(is_ist.sum()):,}")

    # ------------------------------------------------------------------
    # 6.3 Parse timestamps and convert to IST
    # ------------------------------------------------------------------
    print("[6.3] Parsing timestamps and converting UTC -> IST ...")
    other_markers = ["+05:30", "+00:00", "UTC", "IST"]
    for marker in other_markers:
        cnt = int(df["placed_at"].str.contains(marker, regex=False).sum())
        if cnt > 0:
            examples = df.loc[df["placed_at"].str.contains(marker, regex=False), "placed_at"].head(10).tolist()
            stop_with_blocker(
                f"Unexpected timezone marker '{marker}' in placed_at",
                "src/02_clean.py:6.3",
                f"count={cnt}, examples={examples}",
            )

    # Parse naive IST rows directly; parse UTC 'Z' rows as naive UTC then add 330 min
    ts_raw_str = df["placed_at"].copy()
    ts_parsed = pd.Series(pd.NaT, index=df.index, dtype="datetime64[ns]")

    ts_ist_part = pd.to_datetime(ts_raw_str.loc[is_ist], errors="coerce")
    if ts_ist_part.isna().any():
        bad = ts_raw_str.loc[is_ist][ts_ist_part.isna()].head(20).tolist()
        stop_with_blocker("Failed to parse IST timestamps", "src/02_clean.py:6.3", str(bad))
    ts_parsed.loc[is_ist] = ts_ist_part

    ts_utc_part = pd.to_datetime(ts_raw_str.loc[is_utc], utc=True, errors="coerce")
    if ts_utc_part.isna().any():
        bad = ts_raw_str.loc[is_utc][ts_utc_part.isna()].head(20).tolist()
        stop_with_blocker("Failed to parse UTC timestamps", "src/02_clean.py:6.3", str(bad))
    # Naive UTC wall clock for hour_if_unconverted, +330 min for IST
    ts_utc_naive = ts_utc_part.dt.tz_localize(None)
    ts_parsed.loc[is_utc] = ts_utc_naive

    df["placed_at_ist"] = ts_parsed.copy()
    df.loc[is_utc, "placed_at_ist"] = ts_parsed.loc[is_utc] + pd.Timedelta(minutes=IST_OFFSET_MINUTES)
    df["hour_if_unconverted"] = ts_parsed.dt.hour
    df["is_utc_source"] = is_utc

    # ------------------------------------------------------------------
    # 6.4 Sanity checks on time
    # ------------------------------------------------------------------
    print("[6.4] Running time sanity checks ...")
    data_start = pd.Timestamp(DATA_START_IST)
    launch_ts = pd.Timestamp(LAUNCH_IST)
    cutoff_ts = pd.Timestamp("2026-11-23 00:00:00")

    min_ts = df["placed_at_ist"].min()
    max_ts_all = df["placed_at_ist"].max()
    is_refund_pre = (df["status"] == "REFUNDED") | (df["gmv"] < 0)
    max_ts_sales = df.loc[~is_refund_pre, "placed_at_ist"].max()
    n_post_cutoff_all = int((df["placed_at_ist"] >= cutoff_ts).sum())
    n_post_cutoff_sales = int((df.loc[~is_refund_pre, "placed_at_ist"] >= cutoff_ts).sum())
    print(f"  min(placed_at_ist)        = {min_ts}")
    print(f"  max(placed_at_ist) sales  = {max_ts_sales}")
    print(f"  max(placed_at_ist) all    = {max_ts_all} ({n_post_cutoff_all} refund rows >= {cutoff_ts})")

    if min_ts < data_start:
        stop_with_blocker("Timestamps before DATA_START_IST", "src/02_clean.py:6.4", f"min={min_ts}")
    if n_post_cutoff_sales > 0:
        stop_with_blocker(
            "Sale orders on/after 2026-11-23 00:00:00 IST",
            "src/02_clean.py:6.4",
            f"count={n_post_cutoff_sales}, max_sales={max_ts_sales}",
        )

    pre_launch_night_deliv = int(
        (
            (df["status"] == "DELIVERED")
            & (df["placed_at_ist"] < launch_ts)
            & (df["placed_at_ist"].dt.hour.isin(NIGHT_HOURS))
        ).sum()
    )
    print(f"  Pre-launch DELIVERED night rows (00-04 IST): {pre_launch_night_deliv}")
    if pre_launch_night_deliv != 0:
        stop_with_blocker(
            "Pre-launch delivered night orders found",
            "src/02_clean.py:6.4",
            f"count={pre_launch_night_deliv}",
        )

    # ------------------------------------------------------------------
    # 6.5 Duplicates, answers Q10
    # ------------------------------------------------------------------
    print("[6.5] Removing duplicates (Q10) ...")
    df["is_refund_row"] = (df["status"] == "REFUNDED") | (df["gmv"] < 0)

    n_ref_nonneg = int(((df["status"] == "REFUNDED") & (df["gmv"] >= 0)).sum())
    n_neg_nonref = int(((df["status"] != "REFUNDED") & (df["gmv"] < 0)).sum())
    if n_ref_nonneg > 0:
        stop_with_blocker("REFUNDED rows with gmv >= 0", "src/02_clean.py:6.5", f"count={n_ref_nonneg}")
    if n_neg_nonref > 0:
        stop_with_blocker("Non-REFUNDED rows with gmv < 0", "src/02_clean.py:6.5", f"count={n_neg_nonref}")

    df["dup_key"] = df["order_id"] + "|" + df["is_refund_row"].astype(str)
    dup_mask = df.duplicated(subset="dup_key", keep="first")
    N_DUP_REMOVED = int(dup_mask.sum())

    # Conflict check across duplicate groups
    dup_groups_all = df[df.duplicated(subset="dup_key", keep=False)]
    check_cols = ["gmv", "status", "store_id", "customer_id", "placed_at_ist"]
    conflict_per_col = {
        c: int((dup_groups_all.groupby("dup_key")[c].nunique(dropna=False) > 1).sum())
        for c in check_cols
    }
    n_conflicting_groups = int(
        (dup_groups_all.groupby("dup_key")[check_cols].nunique(dropna=False).gt(1).any(axis=1)).sum()
    )
    n_refund_gmv_conflicts = int(
        (dup_groups_all[dup_groups_all["is_refund_row"]].groupby("dup_key")["gmv"].nunique(dropna=False) > 1).sum()
    )
    if n_refund_gmv_conflicts > 0:
        stop_with_blocker(
            "Refund duplicate groups with conflicting gmv",
            "src/02_clean.py:6.5",
            f"count={n_refund_gmv_conflicts}",
        )

    rows_before_dup = len(df)
    df = df.loc[~dup_mask].copy()
    rows_after_dup = len(df)
    print(f"  N_DUP_REMOVED (Q10) = {N_DUP_REMOVED:,} ({rows_before_dup:,} -> {rows_after_dup:,})")
    print(f"  exact_dups={n_exact_dups:,}, conflicting_groups={n_conflicting_groups}, per_col={conflict_per_col}")

    log_dq(
        "DQ02_DUPLICATES",
        "Duplicate order/refund rows",
        "dup_key = order_id + '|' + is_refund_row (keep='first' in file order)",
        N_DUP_REMOVED,
        rows_before_dup,
        rows_after_dup,
        f"removed duplicates (exact_dups={n_exact_dups}, conflicting_groups={n_conflicting_groups}, per_col={conflict_per_col})",
    )

    # ------------------------------------------------------------------
    # 6.6 Test orders
    # ------------------------------------------------------------------
    print("[6.6] Removing test orders ...")
    rows_before_test = len(df)

    r1 = (
        df["is_test"].str.strip().str.lower().isin(TRUE_SET)
        if "is_test" in df.columns
        else pd.Series(False, index=df.index)
    )
    r2 = (
        df["order_id"].str.contains(TEST_REGEX)
        | df["customer_id"].str.contains(TEST_REGEX)
        | df["store_id"].str.contains(TEST_REGEX)
        | (df["promo_code"].str.contains(TEST_REGEX) if "promo_code" in df.columns else False)
    )
    cust_test_mask = customers["customer_id"].str.contains(TEST_REGEX)
    if "name" in customers.columns:
        cust_test_mask |= customers["name"].str.contains(TEST_REGEX)
    if "email" in customers.columns:
        cust_test_mask |= customers["email"].str.contains(TEST_REGEX)
    test_customers = set(customers.loc[cust_test_mask, "customer_id"])
    r3 = df["customer_id"].isin(test_customers)

    test_flag = r1 | r2 | r3
    if test_flag.sum() == 0:
        stop_with_blocker("Zero test orders detected", "src/02_clean.py:6.6", "r1=r2=r3=0")

    # Canonical base_order_id (strip trailing -R for refund rows so refunds of test orders are also dropped)
    df["base_order_id"] = df["order_id"].str.replace(r"-R$", "", regex=True)
    test_base_ids = set(df.loc[test_flag, "base_order_id"])
    remove_test_mask = df["base_order_id"].isin(test_base_ids)
    N_TEST_REMOVED = int(remove_test_mask.sum())
    df = df.loc[~remove_test_mask].copy()
    rows_after_test = len(df)

    print(
        f"  Rule counts (post-dedup): r1_is_test={int(r1.sum()):,}, r2_regex={int(r2.sum()):,}, "
        f"r3_test_cust={int(r3.sum()):,}, union={int(test_flag.sum()):,}, removed_incl_refunds={N_TEST_REMOVED:,}"
    )
    print(f"  Rows: {rows_before_test:,} -> {rows_after_test:,}")

    log_dq(
        "DQ03_TEST_ORDERS",
        "Test / dummy / QA orders (incl. linked refunds)",
        f"rule1(is_test)={int(r1.sum())}, rule2(regex)={int(r2.sum())}, rule3(test_customers)={int(r3.sum())}, union={int(test_flag.sum())}",
        N_TEST_REMOVED,
        rows_before_test,
        rows_after_test,
        "removed flagged rows and any linked refund rows matching base order_id",
    )

    # ------------------------------------------------------------------
    # 6.7 City normalisation
    # ------------------------------------------------------------------
    print("[6.7] Normalising cities ...")
    stores["city"], s_city_chg, s_var_b, s_var_a = map_city_series(stores["city"], "stores.csv")
    if "city" in customers.columns:
        customers["city"], c_city_chg, c_var_b, c_var_a = map_city_series(customers["city"], "customers.csv")
    else:
        c_city_chg = c_var_b = c_var_a = 0

    if "city" in df.columns:
        raw_city_stripped = df["city"].str.strip()
        df["city"], n_city_changed, n_city_var_before, n_city_var_after = map_city_series(df["city"], "orders.csv")
    else:
        store_city_map = stores.set_index("store_id")["city"]
        df["city"] = df["store_id"].map(store_city_map)
        n_city_changed, n_city_var_before, n_city_var_after = 0, 0, int(df["city"].nunique())

    distinct_cities = sorted(df["city"].unique().tolist())
    print(f"  Cities: {n_city_var_before} raw variants -> {n_city_var_after} canonical: {distinct_cities}")
    print(f"  Order rows whose raw stripped city != canonical: {n_city_changed:,}")
    if len(distinct_cities) != 4:
        stop_with_blocker(
            "Expected exactly 4 canonical cities",
            "src/02_clean.py:6.7",
            f"Found {len(distinct_cities)}: {distinct_cities}",
        )

    # Cross-check order city vs store city (note only, do not mutate)
    store_city_lookup = stores.set_index("store_id")["city"]
    order_store_city = df["store_id"].map(store_city_lookup)
    n_city_store_mismatch = int((df["city"] != order_store_city).sum())
    pct_mismatch = 100.0 * n_city_store_mismatch / len(df) if len(df) else 0.0
    print(f"  Cross-check: orders with city != store city: {n_city_store_mismatch:,} ({pct_mismatch:.4f}%)")

    log_dq(
        "DQ04_CITY_SPELLINGS",
        "Inconsistent city spellings / casing / whitespace",
        "key = lower(city) keeping a-z mapped via CITY_ALIASES",
        n_city_changed,
        len(df),
        len(df),
        f"mapped {n_city_var_before} raw variants -> {n_city_var_after} canonical cities; store-city mismatch={n_city_store_mismatch} ({pct_mismatch:.4f}%)",
    )

    # ------------------------------------------------------------------
    # 6.8 Status split & refund linkage
    # ------------------------------------------------------------------
    print("[6.8] Splitting sales and refunds ...")
    print("  Status counts (after dedup & test removal):")
    for st, cnt in df["status"].value_counts().items():
        print(f"    {st}: {int(cnt):,}")

    rows_before_split = len(df)
    sales = df.loc[~df["is_refund_row"]].copy()
    delivered = sales.loc[sales["status"] == "DELIVERED"].copy()
    non_delivered = sales.loc[sales["status"] != "DELIVERED"].copy()

    # Log non-delivered sales per status
    running_rows = rows_before_split
    for st, grp in non_delivered.groupby("status"):
        cnt = len(grp)
        log_dq(
            "DQ06_NON_DELIVERED",
            f"Non-delivered sale status: {st}",
            f"is_refund_row == False AND status == '{st}'",
            cnt,
            running_rows,
            running_rows - cnt,
            "excluded; analysis is on delivered orders only",
        )
        running_rows -= cnt
    N_NON_DELIVERED = len(non_delivered)

    refunds_raw = df.loc[df["is_refund_row"]].copy()
    delivered_id_set = set(delivered["order_id"])

    # Normalize refund order_id by stripping trailing '-R' (actual dataset convention: O0316629-R -> O0316629)
    n_suffix_r = int(refunds_raw["order_id"].str.endswith("-R").sum())
    refunds_raw["refund_order_id"] = refunds_raw["order_id"]
    refunds_raw["order_id"] = refunds_raw["base_order_id"]
    print(f"  Refund rows ending in '-R': {n_suffix_r:,} / {len(refunds_raw):,} (normalized by stripping trailing '-R')")

    orphan_mask = ~refunds_raw["order_id"].isin(delivered_id_set)
    N_ORPHAN_REFUNDS = int(orphan_mask.sum())
    if N_ORPHAN_REFUNDS > 0:
        log_dq(
            "DQ07_ORPHAN_REFUNDS",
            "Orphan refund rows (no matching delivered order)",
            "refund base order_id not in delivered.order_id",
            N_ORPHAN_REFUNDS,
            running_rows,
            running_rows - N_ORPHAN_REFUNDS,
            "dropped orphan refunds",
        )
        running_rows -= N_ORPHAN_REFUNDS

    refunds_kept = refunds_raw.loc[~orphan_mask].copy()
    N_REFUNDS_KEPT = len(refunds_kept)
    log_dq(
        "DQ05_REFUNDS_AS_NEGATIVE_ROWS",
        "Refunds stored as negative GMV rows in orders.csv",
        "is_refund_row == True (status == 'REFUNDED' & gmv < 0); order_id has '-R' suffix",
        N_REFUNDS_KEPT,
        running_rows,
        running_rows - N_REFUNDS_KEPT,
        "separated into refunds_clean, linked by base order_id (trailing '-R' stripped), attributed to original order",
    )
    running_rows -= N_REFUNDS_KEPT
    print(f"  delivered={len(delivered):,}, non_delivered={N_NON_DELIVERED:,}, orphans={N_ORPHAN_REFUNDS:,}, refunds_kept={N_REFUNDS_KEPT:,}")
    assert running_rows == len(delivered), f"Split mismatch: {running_rows} != {len(delivered)}"

    # ------------------------------------------------------------------
    # 6.9 Other checks (report only, except where a fix is stated)
    # ------------------------------------------------------------------
    print("[6.9] Running data quality checks on delivered orders ...")
    invalid_prom = delivered["promised_min"].isna() | (delivered["promised_min"] <= 0)
    invalid_deliv = delivered["delivered_min"].isna() | (delivered["delivered_min"] <= 0)
    invalid_sla = invalid_prom | invalid_deliv
    n_invalid_sla = int(invalid_sla.sum())
    log_dq(
        "DQ08_INVALID_SLA_MINUTES",
        "Delivered rows with missing or <=0 promised_min / delivered_min",
        "promised_min <= 0 or NaN OR delivered_min <= 0 or NaN",
        n_invalid_sla,
        len(delivered),
        len(delivered),
        "kept row; set on_time = NULL",
    )

    n_gmv_le0 = int((delivered["gmv"] <= 0).sum())
    log_dq(
        "DQ09_NONPOSITIVE_GMV",
        "Delivered rows with gmv <= 0",
        "gmv <= 0 in delivered orders",
        n_gmv_le0,
        len(delivered),
        len(delivered),
        "report only; kept row",
    )

    n_bad_cust = int((~delivered["customer_id"].isin(set(customers["customer_id"]))).sum())
    n_bad_store = int((~delivered["store_id"].isin(set(stores["store_id"]))).sum())
    log_dq(
        "DQ10_UNMATCHED_FOREIGN_KEYS",
        "Delivered rows with customer_id/store_id missing from dimensions",
        f"missing customer_id={n_bad_cust}, missing store_id={n_bad_store}",
        n_bad_cust + n_bad_store,
        len(delivered),
        len(delivered),
        "report only; kept row",
    )

    n_neg_disc = int((delivered["discount"] < 0).sum())
    n_neg_fee = int((delivered["delivery_fee"] < 0).sum())
    if n_neg_disc > 0 or n_neg_fee > 0:
        stop_with_blocker(
            "Negative discount or delivery_fee in delivered rows",
            "src/02_clean.py:6.9",
            f"discount<0: {n_neg_disc}, delivery_fee<0: {n_neg_fee}",
        )

    log_dq(
        "DQ11_WHITESPACE_CASE",
        "Leading/trailing whitespace or casing differences in raw string columns",
        "raw value != stripped (and uppercased for status/source_system/promo_code)",
        n_ws_case_fixed,
        N_RAW,
        N_RAW,
        "stripped whitespace and normalized casing",
    )
    print(f"  DQ08={n_invalid_sla}, DQ09={n_gmv_le0}, DQ10=(cust:{n_bad_cust}, store:{n_bad_store}), DQ11={n_ws_case_fixed:,}")

    # ------------------------------------------------------------------
    # 6.10 Derived columns on delivered
    # ------------------------------------------------------------------
    print("[6.10] Computing derived columns ...")
    delivered["order_date_ist"] = delivered["placed_at_ist"].dt.date
    delivered["hour_ist"] = delivered["placed_at_ist"].dt.hour.astype("int64")
    delivered["is_night"] = delivered["hour_ist"].isin(NIGHT_HOURS)
    delivered["is_post_launch"] = delivered["placed_at_ist"] >= launch_ts

    start_date_ts = pd.Timestamp(DATA_START_IST).normalize()
    order_date_ts = delivered["placed_at_ist"].dt.normalize()
    delivered["week_overall"] = (((order_date_ts - start_date_ts).dt.days // 7) + 1).astype("int64")
    assert delivered["week_overall"].min() >= 1, f"week_overall min={delivered['week_overall'].min()}"
    assert delivered["week_overall"].max() <= 16, f"week_overall max={delivered['week_overall'].max()}"
    assert (delivered["is_post_launch"] == (delivered["week_overall"] >= 9)).all(), "is_post_launch <=> week_overall>=9 failed"

    wsl = pd.Series(pd.NA, index=delivered.index, dtype="Int64")
    wsl.loc[delivered["is_post_launch"]] = delivered.loc[delivered["is_post_launch"], "week_overall"] - 8
    delivered["week_since_launch"] = wsl

    delivered["hour_band"] = delivered["hour_ist"].map(lambda h: f"{h:02d}-{h+1:02d}")

    def _band_group(h: int) -> str:
        if 0 <= h < 4:
            return "Night 00-04"
        if 4 <= h < 8:
            return "Early 04-08"
        if 8 <= h < 12:
            return "Morning 08-12"
        if 12 <= h < 16:
            return "Afternoon 12-16"
        if 16 <= h < 20:
            return "Evening 16-20"
        return "Late 20-24"

    delivered["band_group"] = delivered["hour_ist"].map(_band_group)

    on_time = pd.Series(pd.NA, index=delivered.index, dtype="boolean")
    valid_sla = ~invalid_sla
    on_time.loc[valid_sla] = delivered.loc[valid_sla, "delivered_min"] <= delivered.loc[valid_sla, "promised_min"]
    delivered["on_time"] = on_time

    # ------------------------------------------------------------------
    # 6.11 Build refunds_clean
    # ------------------------------------------------------------------
    print("[6.11] Building refunds_clean ...")
    refunds_clean = pd.DataFrame(
        {
            "order_id": refunds_kept["order_id"].values,
            "refund_order_id": refunds_kept["refund_order_id"].values,
            "refund_amount": refunds_kept["gmv"].values,
            "refund_ts_ist": refunds_kept["placed_at_ist"].values,
            "status": refunds_kept["status"].values,
        }
    )
    assert refunds_clean["order_id"].is_unique, "refunds_clean.order_id must be unique"
    assert (refunds_clean["refund_amount"] < 0).all(), "All refund_amount must be < 0"
    assert refunds_clean["order_id"].isin(delivered_id_set).all(), "All refunds_clean.order_id must exist in orders_clean"
    print(f"  refunds_clean rows: {len(refunds_clean):,} | total refund_amount: {refunds_clean['refund_amount'].sum():,.2f}")

    # ------------------------------------------------------------------
    # 6.12 Impact metric for UTC
    # ------------------------------------------------------------------
    n_orders_night_day_flip = int(
        (
            delivered["is_utc_source"]
            & (delivered["hour_if_unconverted"].isin(NIGHT_HOURS) != delivered["is_night"])
        ).sum()
    )
    print(f"[6.12] Delivered UTC orders that would flip night/day bucket without conversion: {n_orders_night_day_flip:,}")

    # Prepend DQ01_UTC_TIMESTAMPS so DQ log is ordered DQ01..DQ11
    dq_log.insert(
        0,
        {
            "issue_id": "DQ01_UTC_TIMESTAMPS",
            "issue": "Mixed UTC and IST timestamps across source_system",
            "detection_rule": utc_rule,
            "rows_affected": N_UTC_ROWS,
            "rows_before": N_RAW,
            "rows_after": N_RAW,
            "fix": (
                f"converted to IST by adding {IST_OFFSET_MINUTES} minutes; "
                f"{n_orders_night_day_flip:,} delivered orders would have been put in the wrong night/day bucket without conversion"
            ),
        },
    )

    # ------------------------------------------------------------------
    # 6.13 Raw -> clean waterfall
    # ------------------------------------------------------------------
    print("[6.13] Building waterfall_rows.csv ...")
    waterfall = [
        {"step": "raw rows", "rows_removed": 0, "rows_remaining": N_RAW},
        {"step": "- duplicates", "rows_removed": N_DUP_REMOVED, "rows_remaining": N_RAW - N_DUP_REMOVED},
        {
            "step": "- test orders (incl. refunds)",
            "rows_removed": N_TEST_REMOVED,
            "rows_remaining": N_RAW - N_DUP_REMOVED - N_TEST_REMOVED,
        },
        {
            "step": "- non-delivered sales",
            "rows_removed": N_NON_DELIVERED,
            "rows_remaining": N_RAW - N_DUP_REMOVED - N_TEST_REMOVED - N_NON_DELIVERED,
        },
        {
            "step": "- orphan refunds",
            "rows_removed": N_ORPHAN_REFUNDS,
            "rows_remaining": N_RAW - N_DUP_REMOVED - N_TEST_REMOVED - N_NON_DELIVERED - N_ORPHAN_REFUNDS,
        },
        {
            "step": "- refund rows (moved to refunds_clean)",
            "rows_removed": N_REFUNDS_KEPT,
            "rows_remaining": len(delivered),
        },
        {"step": "= delivered orders", "rows_removed": 0, "rows_remaining": len(delivered)},
    ]
    total_removed = sum(r["rows_removed"] for r in waterfall)
    assert total_removed + len(delivered) == N_RAW, f"Waterfall mismatch: {total_removed} + {len(delivered)} != {N_RAW}"
    wf_df = pd.DataFrame(waterfall)
    wf_df.to_csv(OUT / "waterfall_rows.csv", index=False)

    # ------------------------------------------------------------------
    # 6.14 Save clean parquet tables, DQ log, DQ report, Phase 1 answers
    # ------------------------------------------------------------------
    print("[6.14] Saving outputs ...")
    orders_cols = [
        "order_id",
        "customer_id",
        "store_id",
        "city",
        "placed_at_ist",
        "order_date_ist",
        "hour_ist",
        "is_night",
        "is_post_launch",
        "week_overall",
        "week_since_launch",
        "hour_band",
        "band_group",
        "gmv",
        "discount",
        "delivery_fee",
    ]
    if "promo_code" in delivered.columns:
        orders_cols.append("promo_code")
    orders_cols.extend(["promised_min", "delivered_min", "on_time", "source_system"])

    orders_clean = delivered[orders_cols].reset_index(drop=True)
    assert len(orders_clean) == orders_clean["order_id"].nunique(), "order_id is not unique in orders_clean!"

    orders_clean.to_parquet(CLEAN / "orders_clean.parquet", index=False)
    refunds_clean.to_parquet(CLEAN / "refunds_clean.parquet", index=False)
    customers.to_parquet(CLEAN / "customers_clean.parquet", index=False)
    stores.to_parquet(CLEAN / "stores_clean.parquet", index=False)

    dq_df = pd.DataFrame(dq_log)
    dq_df.to_csv(OUT / "dq_log.csv", index=False)

    answers = pd.DataFrame(
        [
            {
                "q_no": "Q1",
                "question": "How many delivered orders are there after cleaning (all 16 weeks)?",
                "answer": int(len(orders_clean)),
                "method": "len(orders_clean) == orders_clean.order_id.nunique() after dedup, test removal, status=='DELIVERED'",
            },
            {
                "q_no": "Q10",
                "question": "How many duplicate order rows did you remove?",
                "answer": int(N_DUP_REMOVED),
                "method": "dup_key = order_id + '|' + is_refund_row; duplicated(keep='first') in file order over raw orders.csv",
            },
            {
                "q_no": "Q11",
                "question": "How many raw rows have timestamps stamped in UTC?",
                "answer": int(N_UTC_ROWS),
                "method": f"{utc_rule} over all {N_RAW} raw rows before any filtering",
            },
        ]
    )
    answers.to_csv(OUT / "answers_phase1.csv", index=False)

    # Readable DQ report
    report_lines = [
        "# Data Quality Report (Phase 1 / M1)",
        "",
        "## Summary",
        "",
        f"- Raw rows (`orders.csv`): **{N_RAW:,}**",
        f"- Clean delivered orders (**Q1**): **{len(orders_clean):,}**",
        f"- Clean refunds (`refunds_clean.parquet`): **{len(refunds_clean):,}**",
        f"- Duplicate rows removed (**Q10**): **{N_DUP_REMOVED:,}**",
        f"- Raw UTC rows converted to IST (**Q11**): **{N_UTC_ROWS:,}**",
        f"- Delivered UTC orders prevented from night/day bucket flip: **{n_orders_night_day_flip:,}**",
        f"- Test rows removed (incl. linked refunds): **{N_TEST_REMOVED:,}**",
        f"- City spelling variants: **{n_city_var_before}** -> **{n_city_var_after}** canonical cities",
        "",
        "## Data Quality Log",
        "",
        md_table(
            list(dq_df.columns),
            dq_df.values.tolist(),
        ),
        "",
        "## Row Reconciliation Waterfall",
        "",
        md_table(
            list(wf_df.columns),
            wf_df.values.tolist(),
        ),
        "",
        "## Phase 1 Answers",
        "",
        md_table(
            list(answers.columns),
            answers.values.tolist(),
        ),
        "",
    ]
    (DOCS / "dq_report.md").write_text("\n".join(report_lines), encoding="utf-8")

    print("\n=== PHASE 1 CLEANING COMPLETE ===")
    print(f"  N_RAW          : {N_RAW:,}")
    print(f"  Q1 (delivered) : {len(orders_clean):,}")
    print(f"  Q10 (dups)     : {N_DUP_REMOVED:,}")
    print(f"  Q11 (UTC rows) : {N_UTC_ROWS:,}")
    print(f"  Test rows rem. : {N_TEST_REMOVED:,}")
    print(f"  City variants  : {n_city_var_before} -> {n_city_var_after}")
    print(f"  Refunds clean  : {len(refunds_clean):,}")


if __name__ == "__main__":
    main()
