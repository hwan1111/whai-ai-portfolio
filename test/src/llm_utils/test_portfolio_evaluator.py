"""Tests for deterministic portfolio LLM evaluation."""

import pytest

from src.llm_utils.portfolio_evaluator import (
    evaluate_case,
    evaluate_dataset,
    validate_schema,
)


def _valid_output():
    return {
        "overall_summary": "반도체 비중이 65%로 집중되어 있습니다.",
        "per_holding": [
            {"ticker": "005930", "comment": "수익률은 10%입니다."}
        ],
        "risk_alignment": "집중 위험이 있습니다.",
        "suggestions": "분산을 검토하세요.",
        "confidence": 0.8,
        "sources": [
            {
                "ticker": "005930",
                "title": "근거 뉴스",
                "url": "https://news.example.com/a",
            }
        ],
    }


def _case():
    return {
        "id": "case-a",
        "expected": {
            "allowed_source_urls": ["https://news.example.com/a"],
            "required_source_urls": ["https://news.example.com/a"],
            "allowed_numbers": [65, 10],
            "required_term_groups": [["집중", "편중"], ["분산"]],
        },
    }


def test_validate_schema_accepts_contract():
    assert validate_schema(_valid_output()) == []


def test_validate_schema_reports_missing_and_invalid_fields():
    output = {
        "overall_summary": "",
        "risk_alignment": 3,
        "suggestions": [],
        "confidence": "high",
    }

    errors = validate_schema(output)

    assert any("per_holding" in error and "missing" in error for error in errors)
    assert "overall_summary must be a non-empty string" in errors
    assert "risk_alignment must be a non-empty string" in errors
    assert "suggestions must be a non-empty string or list of strings" in errors
    assert "confidence must be a number between 0 and 1" in errors


def test_evaluate_case_scores_supported_evidence_and_numbers():
    result = evaluate_case(_case(), {"output": _valid_output()})

    assert result.schema_valid is True
    assert result.citation_precision == 1.0
    assert result.citation_recall == 1.0
    assert result.numeric_consistency == 1.0
    assert result.required_term_coverage == 1.0
    assert result.unsupported_citations == []
    assert result.unsupported_numbers == []


def test_evaluate_case_flags_hallucinated_url_and_number():
    output = _valid_output()
    output["overall_summary"] = "근거에 없는 12% 상승을 예상합니다."
    output["sources"] = [
        {
            "ticker": "005930",
            "title": "가짜 링크",
            "url": "https://hallucinated.example.com/a",
        }
    ]

    result = evaluate_case(_case(), {"output": output})

    assert result.schema_valid is True
    assert result.citation_precision == 0.0
    assert result.citation_recall == 0.0
    assert result.numeric_consistency == 0.5  # supported 10, unsupported 12
    assert result.unsupported_citations == ["https://hallucinated.example.com/a"]
    assert result.unsupported_numbers == ["12"]


def test_evaluate_case_does_not_treat_ticker_as_claim_number():
    output = _valid_output()
    output["overall_summary"] = "수치 언급 없이 집중 위험만 설명합니다."
    output["per_holding"] = [{"ticker": "005930", "comment": "분산이 필요합니다."}]

    result = evaluate_case(_case(), {"output": output})

    assert result.numeric_consistency == 1.0
    assert result.unsupported_numbers == []


def test_evaluate_dataset_aggregates_optional_observability_metadata():
    dataset = {"name": "d", "version": "1", "cases": [_case()]}
    predictions = {
        "source": "gateway:model-a",
        "predictions": [{
            "case_id": "case-a",
            "output": _valid_output(),
            "metadata": {
                "latency_ms": 1250,
                "input_tokens": 500,
                "output_tokens": 200,
                "cost_usd": 0.004,
            },
        }],
    }

    result = evaluate_dataset(dataset, predictions)

    assert result["summary"]["schema_success_rate"] == 1.0
    assert result["summary"]["latency_ms_avg"] == 1250
    assert result["summary"]["input_tokens_total"] == 500
    assert result["summary"]["output_tokens_total"] == 200
    assert result["summary"]["cost_usd_total"] == pytest.approx(0.004)


def test_evaluate_dataset_rejects_missing_prediction():
    dataset = {"cases": [_case()]}
    with pytest.raises(ValueError, match="case-a"):
        evaluate_dataset(dataset, {"predictions": []})
