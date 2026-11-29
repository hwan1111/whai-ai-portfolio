#!/usr/bin/env python3
"""Evaluate saved portfolio-analysis outputs without external services."""

from __future__ import annotations

import argparse
import json
import sys
import shlex
from pathlib import Path
from typing import Any

PROJECT_ROOT = Path(__file__).resolve().parents[1]
if str(PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(PROJECT_ROOT))

from src.llm_utils.portfolio_evaluator import evaluate_dataset  # noqa: E402


def _load_json(path: Path) -> dict[str, Any]:
    with path.open(encoding="utf-8") as file:
        value = json.load(file)
    if not isinstance(value, dict):
        raise ValueError(f"{path} must contain a JSON object")
    return value


def _percent(value: float | None) -> str:
    return "N/A" if value is None else f"{value * 100:.1f}%"


def _optional_number(value: Any, suffix: str = "") -> str:
    return "N/A" if value is None else f"{value}{suffix}"


def render_markdown(result: dict[str, Any], title: str, paths=None) -> str:
    paths = paths or (
        "evaluation/portfolio_eval_set.json", "evaluation/evaluator_smoke_outputs.json",
        "evaluation/results/evaluator_smoke.json", "docs/LLM_EVALUATION.md",
    )
    summary = result["summary"]
    source = result["prediction_source"]
    is_fixture = source == "curated_evaluator_smoke_fixture"

    lines = [
        f"# {title}",
        "",
        f"- Dataset: `{result['dataset_name']}` v{result['dataset_version']}",
        f"- Prediction source: `{source}`",
        f"- Cases: {summary['case_count']}",
        "",
    ]
    if is_fixture:
        lines.extend([
            "> **범위 주의:** 이 결과는 평가기가 정상·환각·스키마 오류를 구분하는지",
            "> 확인하는 curated smoke fixture입니다. 실제 운영 LLM의 품질 점수가 아닙니다.",
            "> 실제 모델 출력은 동일한 JSON 계약으로 별도 실행해 비교해야 합니다.",
            "",
        ])
    else:
        lines.extend([
            "> 합성 입력에 대한 제한된 평가입니다. 실제 투자 성과나 전체 운영 파이프라인의 품질을 의미하지 않습니다.",
            "> URL/수치 검사는 입력 목록과의 일치 검사이며 문맥상 사실성 검증을 대신하지 않습니다.",
            "> 비용은 응답에 보고된 값의 합계이며, 누락된 사용량·비용은 0으로 추정하지 않습니다.",
            "",
        ])

    lines.extend([
        "## Summary",
        "",
        "| Metric | Result | What it checks |",
        "|---|---:|---|",
        f"| Schema success rate | {_percent(summary['schema_success_rate'])} | 필수 키·타입·confidence 범위 |",
        f"| Citation precision | {_percent(summary['citation_precision'])} | 출력 링크 중 입력 근거에 존재하는 비율 |",
        f"| Citation recall | {_percent(summary['citation_recall'])} | 필수 근거 링크를 회수한 비율 |",
        f"| Numeric consistency | {_percent(summary['numeric_consistency'])} | 답변 수치 중 입력으로 지지되는 비율 |",
        f"| Required-term coverage | {_percent(summary['required_term_coverage'])} | 위험·분산 등 필수 개념 포함 비율 |",
        f"| Average latency | {_optional_number(summary['latency_ms_avg'], ' ms')} | 실제 runner metadata가 있을 때만 집계 |",
        f"| Total token cost | {_optional_number(summary['cost_usd_total'], ' USD')} | 실제 runner metadata가 있을 때만 집계 |",
        "",
        "## Case details",
        "",
        "| Case | Schema | Citation P/R | Numeric | Terms | Main failures |",
        "|---|---|---:|---:|---:|---|",
    ])
    for case in result["cases"]:
        failures = (
            case["schema_errors"]
            + [f"unsupported URL: {url}" for url in case["unsupported_citations"]]
            + [f"unsupported number: {value}" for value in case["unsupported_numbers"]]
            + [f"missing source: {url}" for url in case["missing_required_sources"]]
        )
        lines.append(
            "| {case_id} | {schema} | {precision} / {recall} | {numeric} | "
            "{terms} | {failures} |".format(
                case_id=case["case_id"],
                schema="PASS" if case["schema_valid"] else "FAIL",
                precision=_percent(case["citation_precision"]),
                recall=_percent(case["citation_recall"]),
                numeric=_percent(case["numeric_consistency"]),
                terms=_percent(case["required_term_coverage"]),
                failures="<br>".join(failures) if failures else "-",
            )
        )

    lines.extend([
        "",
        "## Reproduce",
        "",
        "```bash",
        "python script/evaluate_portfolio_outputs.py \\",
        f"  --dataset {shlex.quote(str(paths[0]))} \\",
        f"  --outputs {shlex.quote(str(paths[1]))} \\",
        f"  --json-out {shlex.quote(str(paths[2]))} \\",
        f"  --markdown-out {shlex.quote(str(paths[3]))}",
        "```",
        "",
        "## Next evidence required",
        "",
        "1. 동일 평가셋에 현재 MLflow Gateway 모델의 원본 출력을 저장합니다.",
        "2. 모델명·프롬프트 버전·latency·token·cost metadata를 함께 기록합니다.",
        "3. fixture 결과와 실제 모델 결과를 구분해 README에 실제 수치만 인용합니다.",
        "4. 실패 case를 prompt 또는 parser 개선으로 연결하고 재평가합니다.",
        "",
    ])
    return "\n".join(lines)


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser()
    parser.add_argument("--dataset", type=Path, required=True)
    parser.add_argument("--outputs", type=Path, required=True)
    parser.add_argument("--json-out", type=Path, required=True)
    parser.add_argument("--markdown-out", type=Path, required=True)
    parser.add_argument("--title", default="WHAi Portfolio LLM Evaluation")
    return parser.parse_args()


def main() -> int:
    args = parse_args()
    result = evaluate_dataset(_load_json(args.dataset), _load_json(args.outputs))

    args.json_out.parent.mkdir(parents=True, exist_ok=True)
    args.markdown_out.parent.mkdir(parents=True, exist_ok=True)
    args.json_out.write_text(
        json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    args.markdown_out.write_text(
        render_markdown(result, args.title, (args.dataset, args.outputs, args.json_out, args.markdown_out)), encoding="utf-8"
    )
    print(json.dumps(result["summary"], ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
