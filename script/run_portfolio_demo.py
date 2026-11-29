#!/usr/bin/env python3
"""Run the WHAi portfolio-analysis contract fully offline.

The demo reuses production aggregation and evaluation code. Only generation is
replaced by a clearly labelled curated mock response, so no credentials, DB,
S3, MLflow, or network access are required.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.llm_utils.portfolio_contract import (  # noqa: E402
    aggregate_holdings,
    build_holdings_payload,
)
from src.llm_utils.portfolio_evaluator import evaluate_case  # noqa: E402


def load_json(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as file:
        value = json.load(file)
    if not isinstance(value, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return value


def load_yaml_block(path: Path, key: str) -> str:
    """Read one top-level YAML literal block without a YAML dependency."""
    lines = path.read_text(encoding="utf-8").splitlines()
    marker = f"{key}: |"
    try:
        start = lines.index(marker) + 1
    except ValueError as error:
        raise ValueError(f"{marker!r} not found in {path}") from error

    block: list[str] = []
    for line in lines[start:]:
        if line and not line.startswith("  "):
            break
        block.append(line[2:] if line.startswith("  ") else "")
    return "\n".join(block).strip()


def render_template(template: str, **values: Any) -> str:
    """Render the same single/double-brace variables as production."""
    rendered = template
    for key, value in values.items():
        pattern = r"\{{1,2}\s*" + re.escape(key) + r"\s*\}{1,2}"
        rendered = re.sub(pattern, lambda _match, item=str(value): item, rendered)
    return rendered


def collect_numbers(value: Any) -> list[int | float]:
    if isinstance(value, bool):
        return []
    if isinstance(value, (int, float)):
        return [value]
    if isinstance(value, dict):
        numbers: list[int | float] = []
        for item in value.values():
            numbers.extend(collect_numbers(item))
        return numbers
    if isinstance(value, list):
        numbers = []
        for item in value:
            numbers.extend(collect_numbers(item))
        return numbers
    return []


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Offline WHAi portfolio prompt → mock output → evaluation demo"
    )
    parser.add_argument(
        "--input",
        type=Path,
        default=PROJECT_ROOT / "demo" / "portfolio_input.json",
    )
    parser.add_argument(
        "--mock-output",
        type=Path,
        default=PROJECT_ROOT / "demo" / "mock_portfolio_output.json",
    )
    parser.add_argument(
        "--prompt",
        type=Path,
        default=PROJECT_ROOT / "model" / "llm" / "prompts" / "portfolio_analysis.yaml",
    )
    parser.add_argument(
        "--out-dir", type=Path, default=PROJECT_ROOT / "demo" / "output"
    )
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    demo_input = load_json(args.input)
    mock_output = load_json(args.mock_output)

    aggregation = aggregate_holdings(
        demo_input["holdings"], demo_input.get("asset_info", {})
    )
    holdings_payload = build_holdings_payload(
        aggregation["weights"], demo_input.get("news_by_ticker", {})
    )

    system_prompt = load_yaml_block(args.prompt, "system")
    user_template = load_yaml_block(args.prompt, "template")
    user_prompt = render_template(
        user_template,
        invest_type=demo_input["invest_type"],
        total_return_pct=f"{aggregation['total_return_pct']:+.2f}%",
        total_value=f"{aggregation['total_value']:,.0f}",
        total_cost=f"{aggregation['total_cost']:,.0f}",
        holdings_json=json.dumps(holdings_payload, ensure_ascii=False),
        sector_breakdown=json.dumps(
            aggregation["sector_breakdown"], ensure_ascii=False
        ),
    )
    rendered_prompt = f"{system_prompt}\n\n{user_prompt}".strip()

    expected = demo_input.get("expected", {})
    allowed_sources = [
        news["url"]
        for item in demo_input.get("news_by_ticker", {}).values()
        for news in item.get("news", [])
        if news.get("url")
    ]
    evaluation_case = {
        "id": "offline_portfolio_demo",
        "expected": {
            "allowed_source_urls": allowed_sources,
            "required_source_urls": expected.get("required_source_urls", []),
            "allowed_numbers": collect_numbers(demo_input)
            + collect_numbers(aggregation),
            "required_term_groups": expected.get("required_term_groups", []),
        },
    }
    result = evaluate_case(
        evaluation_case,
        {
            "output": mock_output,
            "metadata": {
                "generator": "curated_mock",
                "external_calls": 0,
            },
        },
    )

    args.out_dir.mkdir(parents=True, exist_ok=True)
    (args.out_dir / "rendered_prompt.txt").write_text(
        rendered_prompt + "\n", encoding="utf-8"
    )
    (args.out_dir / "analysis.json").write_text(
        json.dumps(
            {
                "mode": "offline_curated_mock",
                "warning": "No LLM was called; this output validates the integration contract only.",
                "aggregation": aggregation,
                "analysis": mock_output,
            },
            ensure_ascii=False,
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    (args.out_dir / "evaluation.json").write_text(
        json.dumps(result.to_dict(), ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8",
    )

    checks = {
        "schema": result.schema_valid,
        "citation_precision": result.citation_precision,
        "citation_recall": result.citation_recall,
        "numeric_consistency": result.numeric_consistency,
        "required_term_coverage": result.required_term_coverage,
    }
    passed = (
        result.schema_valid
        and result.citation_precision == 1.0
        and result.citation_recall == 1.0
        and result.numeric_consistency == 1.0
        and result.required_term_coverage == 1.0
    )
    print("WHAi offline portfolio demo")
    print("Generation mode: CURATED MOCK (no LLM or network call)")
    print(json.dumps(checks, ensure_ascii=False, indent=2))
    print(f"Artifacts: {args.out_dir.resolve()}")
    print("Result: PASS" if passed else "Result: FAIL")
    return 0 if passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
