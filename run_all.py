"""Full end-to-end rebuild runner for Zippto Night Owl."""

import json
import re
import subprocess
import sys
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parent
RAW = ROOT / "data" / "raw"
OUT = ROOT / "outputs"
DOCS = ROOT / "docs"
SRC = ROOT / "src"

SCRIPTS = [
    "00_download.py",
    "01_profile.py",
    "02_clean.py",
    "10_build_warehouse.py",
    "11_unit_economics.py",
    "12_questions.py",
    "20_experiment.py",
    "21_bonus.py",
    "22_figures.py",
    "30_build_dashboard_data.py",
    "40_static_page.py",
    "41_memo.py",
    "42_ai_note.py",
    "43_walkthrough_notes.py",
]


def _replace_auto(text: str, name: str, content: str) -> str:
    pattern = rf"(<!-- AUTO:{re.escape(name)} -->)(.*?)(<!-- /AUTO:{re.escape(name)} -->)"
    repl = f"<!-- AUTO:{name} -->\n{content.strip()}\n<!-- /AUTO:{name} -->"
    return re.sub(pattern, repl, text, flags=re.DOTALL)


def update_readme() -> None:
    readme_path = ROOT / "README.md"
    if not readme_path.is_file():
        return
    text = readme_path.read_text(encoding="utf-8")

    sub_path = DOCS / "submission.json"
    if sub_path.is_file():
        urls = json.loads(sub_path.read_text(encoding="utf-8"))
        repo = urls["repo_url"].rstrip("/")
        links_md = (
            f"- **Live dashboard:** {urls['dashboard_url']}\n"
            f"- **Backup page:** {urls['backup_url']}\n"
            f"- **CFO memo (PDF):** {repo}/blob/main/report/cfo_memo.pdf\n"
            f"- **AI judgment note:** {repo}/blob/main/docs/ai_judgment.md"
        )
        text = _replace_auto(text, "links", links_md)

    assump_path = DOCS / "assumptions.md"
    if assump_path.is_file():
        text = _replace_auto(text, "assumptions", assump_path.read_text(encoding="utf-8"))

    dq_path = OUT / "dq_log.csv"
    if dq_path.is_file():
        dq = pd.read_csv(dq_path)
        hdr = "| " + " | ".join(dq.columns) + " |"
        sep = "| " + " | ".join("---" for _ in dq.columns) + " |"
        rows = ["| " + " | ".join(str(v).replace("|", "\\|") for v in r) + " |" for r in dq.values]
        text = _replace_auto(text, "dq_table", "\n".join([hdr, sep] + rows))

    ans_path = OUT / "answers.md"
    if ans_path.is_file():
        text = _replace_auto(text, "answers", ans_path.read_text(encoding="utf-8"))

    exp_path = OUT / "experiment.json"
    if exp_path.is_file():
        ej = json.loads(exp_path.read_text(encoding="utf-8"))
        v_md = (
            f"- **Growth verdict:** `{ej['growth_verdict']}` (night orders lift: `{ej['night_orders_rel_lift_pct']:.2f}%`, `p={ej['night_orders_p']:.2e}`)\n"
            f"- **Economic verdict:** `{ej['economic_verdict']}` (total CM diff/user: `Rs {ej['total_cm_diff']:.2f}`, `p={ej['total_cm_p']:.4f}`)\n"
            f"- **Randomisation valid:** `{ej['experiment_valid']}` (SRM `p={ej['srm_p']:.4f}`, max `|SMD|={ej['max_abs_smd']:.4f}`)\n"
            f"- **Novelty flag:** `{ej['novelty_flag']}` (weeks 1–2: `{ej['lift_early']:.2f}%`, weeks 7–8: `{ej['lift_late']:.2f}%`)"
        )
        text = _replace_auto(text, "verdicts", v_md)

    readme_path.write_text(text, encoding="utf-8")
    print("Updated README.md AUTO blocks.")


def main() -> None:
    for script in SCRIPTS:
        if script == "00_download.py" and (RAW / "orders.csv").is_file():
            print("Skipping 00_download.py (data/raw/orders.csv already exists).")
            continue
        print(f"=== Running src/{script} ===")
        subprocess.run([sys.executable, str(SRC / script)], cwd=str(SRC), check=True)

    update_readme()
    print("=== Running pytest tests/ ===")
    subprocess.run([sys.executable, "-m", "pytest", "tests/"], cwd=str(ROOT), check=True)


if __name__ == "__main__":
    main()
