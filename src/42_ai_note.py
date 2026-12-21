"""Step 4.3: Create docs/ai_judgment.md ONLY if it does not already exist (never overwrite human text)."""

import re
import subprocess
import sys

from config import DOCS, ROOT


def parse_ai_log(text: str) -> tuple[list[str], list[str]]:
    blocks = re.split(r"(?=^## \[)", text, flags=re.MULTILINE)
    helped: list[str] = []
    wrong_or_bug: list[str] = []
    for b in blocks:
        b = b.strip()
        if not b.startswith("## ["):
            continue
        if re.search(r"^- type:\s*HELPED\b", b, flags=re.MULTILINE):
            helped.append(b)
        elif re.search(r"^- type:\s*(WRONG|BUG_FOUND)\b", b, flags=re.MULTILINE):
            wrong_or_bug.append(b)
    return helped, wrong_or_bug


def collect_pytest_summary() -> str:
    test_files = sorted(p.name for p in (ROOT / "tests").glob("test_phase*.py"))
    lines = []
    for tf in test_files:
        proc = subprocess.run(
            [sys.executable, "-m", "pytest", f"tests/{tf}", "-q", "--tb=no"],
            cwd=str(ROOT),
            capture_output=True,
            text=True,
            timeout=180,
        )
        last = proc.stdout.strip().splitlines()[-1] if proc.stdout.strip() else f"exit={proc.returncode}"
        lines.append(f"- `tests/{tf}`: {last}")
    return "\n".join(lines)


def main() -> None:
    out_path = DOCS / "ai_judgment.md"
    if out_path.exists():
        print(f"{out_path} already exists; skipping (never overwrite human text).")
        return

    log_path = DOCS / "ai_log.md"
    log_text = log_path.read_text(encoding="utf-8") if log_path.is_file() else ""
    helped, wrong_or_bug = parse_ai_log(log_text)

    test_summary = collect_pytest_summary() if "--skip-pytest" not in sys.argv else "- Run `pytest tests/` to populate exact pass counts."

    lines = [
        "# AI Judgment (M7)",
        "",
        "## 1. Tools used",
        "",
        "Claude: problem breakdown and written specifications. Antigravity: implementation.",
        "",
        "## 2. Where AI helped",
        "",
    ]
    if helped:
        lines.append("\n\n".join(helped))
    else:
        lines.append("_No `HELPED` entries logged in `docs/ai_log.md`._")

    lines.extend(["", "## 3. Where AI was wrong and how it was caught", ""])
    if wrong_or_bug:
        lines.append("\n\n".join(wrong_or_bug))
    else:
        lines.append("HUMAN_TO_FILL: describe a real mistake, or state that none was found")

    lines.extend(
        [
            "",
            "## 4. How results were verified",
            "",
            "- SQL answers (Q1–Q12) were independently recomputed in pure pandas without DuckDB/SQL (`tests/test_phase2.py`, tolerance `1e-6`).",
            "- Raw-to-clean row reconciliation waterfall (`outputs/waterfall_rows.csv`) checked against `N_RAW`.",
            "- Experiment reproducibility verified byte-for-byte across repeated runs (`tests/test_phase3.py`).",
            "- Automated test files:",
            test_summary,
            "",
            "## 5. Decisions I made myself",
            "",
            "HUMAN_TO_FILL",
            "",
            "## 6. What I would not trust AI with",
            "",
            "HUMAN_TO_FILL",
            "",
        ]
    )
    out_path.write_text("\n".join(lines), encoding="utf-8")
    print(f"Wrote {out_path} (contains HUMAN_TO_FILL in sections 5 and 6 for human completion).")


if __name__ == "__main__":
    main()
