"""End-to-end smoke test for the credential-free portfolio demo."""

import json
import subprocess
import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[2]


def test_offline_portfolio_demo(tmp_path):
    result = subprocess.run(
        [
            sys.executable,
            "-S",  # No site-packages: demo must work on a fresh Python install.
            "script/run_portfolio_demo.py",
            "--out-dir",
            str(tmp_path),
        ],
        cwd=PROJECT_ROOT,
        capture_output=True,
        text=True,
        check=False,
    )

    assert result.returncode == 0, result.stderr + result.stdout
    assert "CURATED MOCK" in result.stdout
    assert "Result: PASS" in result.stdout

    prompt = (tmp_path / "rendered_prompt.txt").read_text(encoding="utf-8")
    assert "{{ invest_type }}" not in prompt
    assert "위험중립형" in prompt
    assert "삼성전자" in prompt

    analysis = json.loads((tmp_path / "analysis.json").read_text(encoding="utf-8"))
    assert analysis["mode"] == "offline_curated_mock"
    assert analysis["aggregation"]["total_return_pct"] == 10.0

    evaluation = json.loads(
        (tmp_path / "evaluation.json").read_text(encoding="utf-8")
    )
    assert evaluation["schema_valid"] is True
    assert evaluation["citation_precision"] == 1.0
    assert evaluation["citation_recall"] == 1.0
    assert evaluation["numeric_consistency"] == 1.0
