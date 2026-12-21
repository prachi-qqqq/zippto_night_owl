import sys
from pathlib import Path
from typing import Iterable

from config import DOCS


def resolve_columns(df_columns: Iterable[str], alias_dict: dict[str, list[str]], required: bool = True) -> dict[str, str]:
    """Map logical column names to raw column names using case-insensitive exact match after strip.

    Requires exactly 1 match per logical name. 0 matches for a required group or >1 match
    for any group writes docs/schema_mismatch.md and halts.
    """
    raw_cols = list(df_columns)
    norm_to_raw: list[tuple[str, str]] = [(c.strip().lower(), c) for c in raw_cols]

    resolved: dict[str, str] = {}
    failures: list[tuple[str, list[str], list[str]]] = []

    for logical, aliases in alias_dict.items():
        alias_set = {a.strip().lower() for a in aliases}
        matches = [raw for norm, raw in norm_to_raw if norm in alias_set]
        if len(matches) == 1:
            resolved[logical] = matches[0]
        elif len(matches) == 0 and required:
            failures.append((logical, aliases, matches))
        elif len(matches) > 1:
            failures.append((logical, aliases, matches))

    if failures:
        DOCS.mkdir(parents=True, exist_ok=True)
        mismatch_path = DOCS / "schema_mismatch.md"
        lines = [
            "# Schema Mismatch",
            "",
            f"Mode: `required={required}`",
            "",
            "## Full list of raw columns",
            "",
        ]
        for col in raw_cols:
            lines.append(f"- `{col}`")
        lines.extend(["", "## Failed logical names", ""])
        for logical, aliases, matches in failures:
            reason = "no match" if len(matches) == 0 else f"multiple matches: {matches}"
            lines.append(f"- `{logical}` ({reason}; accepted aliases: {aliases})")
        mismatch_path.write_text("\n".join(lines) + "\n", encoding="utf-8")
        print(f"STOP: Schema mismatch written to {mismatch_path}")
        for logical, _, matches in failures:
            print(f"  FAILED: {logical} -> matches={matches}")
        sys.exit(1)

    return resolved


def write_blocker(title: str, where: str, evidence: str) -> None:
    """Append a blocker report to docs/BLOCKER.md."""
    DOCS.mkdir(parents=True, exist_ok=True)
    blocker_path = DOCS / "BLOCKER.md"
    entry = f"# BLOCKER: {title}\n\n- Where: `{where}`\n\n## Evidence\n\n```\n{evidence}\n```\n\n"
    if blocker_path.exists():
        existing = blocker_path.read_text(encoding="utf-8")
        blocker_path.write_text(existing + "\n" + entry, encoding="utf-8")
    else:
        blocker_path.write_text(entry, encoding="utf-8")
    print(f"BLOCKER written to {blocker_path}: {title}")


def append_ai_log(step: str, log_type: str, produced: str, checked: str, outcome: str) -> None:
    """Append a real event to docs/ai_log.md."""
    from datetime import datetime

    DOCS.mkdir(parents=True, exist_ok=True)
    log_path = DOCS / "ai_log.md"
    if not log_path.exists():
        log_path.write_text("# AI log\n", encoding="utf-8")
    ts = datetime.now().strftime("%Y-%m-%d %H:%M")
    entry = (
        f"\n## [{ts}] {step}\n"
        f"- type: {log_type}\n"
        f"- what the model produced: {produced}\n"
        f"- how it was checked: {checked}\n"
        f"- outcome / fix: {outcome}\n"
    )
    with log_path.open("a", encoding="utf-8") as f:
        f.write(entry)


def normalize_city_key(val: str) -> str:
    """Lowercase and keep only ASCII letters a-z."""
    return "".join(ch for ch in str(val).lower() if "a" <= ch <= "z")


def ensure_dir(path: Path) -> Path:
    path.mkdir(parents=True, exist_ok=True)
    return path
