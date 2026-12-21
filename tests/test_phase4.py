"""Phase 4 acceptance tests (Section 8)."""

import json
import re
import subprocess
from pathlib import Path

import pandas as pd
from pypdf import PdfReader

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "outputs"
DOCS = ROOT / "docs"
REPORT = ROOT / "report"
TOL = 1e-6


def test_cfo_memo_one_page_and_decisions():
    pdf_path = REPORT / "cfo_memo.pdf"
    assert pdf_path.is_file(), "report/cfo_memo.pdf missing"
    reader = PdfReader(str(pdf_path))
    assert len(reader.pages) == 1, f"Expected 1 page, got {len(reader.pages)}"
    text = " ".join((reader.pages[0].extract_text() or "").split())
    dec = json.loads((OUT / "decision_inputs.json").read_text(encoding="utf-8"))
    assert " ".join(dec["night_decision"].split()) in text
    assert " ".join(dec["free_decision"].split()) in text


def test_memo_night_figures_match_decision_inputs():
    dec = json.loads((OUT / "decision_inputs.json").read_text(encoding="utf-8"))
    memo_md = (REPORT / "cfo_memo.md").read_text(encoding="utf-8")

    def _fmt_rs(v: float) -> str:
        return f"-Rs {abs(v):,.2f}" if v < 0 else f"Rs {v:,.2f}"

    assert _fmt_rs(dec["night_cm_adj_per_order"]) in memo_md
    assert _fmt_rs(dec["weekly_night_cm"]) in memo_md
    assert _fmt_rs(dec["night_cm_before_refunds_per_order"]) in memo_md


def test_decision_inputs_matches_m2_refund_adjusted():
    dec = json.loads((OUT / "decision_inputs.json").read_text(encoding="utf-8"))
    ra = pd.read_csv(OUT / "m2_refund_adjusted.csv")
    ov_night = ra[(ra["level"] == "overall") & (ra["segment"] == "Night")].iloc[0]
    assert abs(float(dec["night_cm_adj_per_order"]) - float(ov_night["cm_after_refunds_per_order"])) < TOL


def test_ai_judgment_no_placeholders():
    ai_path = DOCS / "ai_judgment.md"
    assert ai_path.is_file(), "docs/ai_judgment.md missing"
    text = ai_path.read_text(encoding="utf-8")
    assert "HUMAN_TO_FILL" not in text, "docs/ai_judgment.md still contains HUMAN_TO_FILL"


def test_static_backup_page_valid():
    idx = DOCS / "index.html"
    assert idx.is_file(), "docs/index.html missing"
    assert idx.stat().st_size > 100_000, f"docs/index.html too small: {idx.stat().st_size}"
    raw = idx.read_text(encoding="utf-8")
    no_scripts = re.sub(r"<script\b[^>]*>.*?</script>", "", raw, flags=re.DOTALL | re.IGNORECASE)
    assert "<form" not in no_scripts.lower(), "Found <form> outside script blocks in docs/index.html"


def test_no_secrets_in_tracked_files():
    proc = subprocess.run(["git", "ls-files"], cwd=str(ROOT), capture_output=True, text=True, check=True)
    bad_patterns = ["api_key", "password=", "st.secrets"]
    for rel in proc.stdout.splitlines():
        rel_n = rel.replace("\\", "/")
        if (
            rel_n.startswith("PHASE_")
            or (rel_n.startswith("docs/") and rel_n.endswith(".md"))
            or rel_n.startswith("tests/")
            or rel_n == "docs/index.html"
        ):
            continue
        p = ROOT / rel
        if not p.is_file() or p.suffix in {".png", ".pdf", ".parquet", ".zip"}:
            continue
        content = p.read_text(encoding="utf-8", errors="ignore").lower()
        for pat in bad_patterns:
            assert pat not in content, f"Forbidden secret pattern '{pat}' in {rel}"


def test_readme_contains_all_urls():
    sub = json.loads((DOCS / "submission.json").read_text(encoding="utf-8"))
    readme = (ROOT / "README.md").read_text(encoding="utf-8")
    for k in ["repo_url", "dashboard_url", "backup_url"]:
        assert sub[k] in readme, f"README.md missing {k}: {sub[k]}"
