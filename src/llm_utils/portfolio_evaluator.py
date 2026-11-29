"""Deterministic evaluation for portfolio-analysis LLM outputs.

The evaluator intentionally uses only the Python standard library so that the
same checks can run locally and in CI without calling an LLM or external API.
It measures contract validity, citation grounding, numeric consistency, and
required concept coverage. Latency and token/cost metadata are aggregated only
when a real inference runner supplies them.
"""

from __future__ import annotations

import re
from dataclasses import asdict, dataclass
from decimal import Decimal, InvalidOperation
from typing import Any, Iterable


REQUIRED_KEYS = {
    "overall_summary",
    "per_holding",
    "risk_alignment",
    "suggestions",
    "confidence",
}

_NUMBER_RE = re.compile(r"(?<![\w])[-+]?\d[\d,]*(?:\.\d+)?%?")


@dataclass(frozen=True)
class CaseEvaluation:
    case_id: str
    schema_valid: bool
    schema_errors: list[str]
    citation_precision: float | None
    citation_recall: float | None
    numeric_consistency: float
    required_term_coverage: float
    unsupported_citations: list[str]
    unsupported_numbers: list[str]
    missing_required_sources: list[str]
    missing_term_groups: list[list[str]]
    latency_ms: float | None = None
    input_tokens: int | None = None
    output_tokens: int | None = None
    cost_usd: float | None = None

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def validate_schema(output: Any) -> list[str]:
    """Return human-readable contract errors for one portfolio output."""
    if not isinstance(output, dict):
        return ["output must be a JSON object"]

    errors: list[str] = []
    missing = sorted(REQUIRED_KEYS - output.keys())
    if missing:
        errors.append(f"missing required keys: {', '.join(missing)}")

    for key in ("overall_summary", "risk_alignment"):
        if key in output and (not isinstance(output[key], str) or not output[key].strip()):
            errors.append(f"{key} must be a non-empty string")

    suggestions = output.get("suggestions")
    if "suggestions" in output:
        valid_suggestions = (
            isinstance(suggestions, str) and bool(suggestions.strip())
        ) or (
            isinstance(suggestions, list)
            and bool(suggestions)
            and all(isinstance(item, str) and item.strip() for item in suggestions)
        )
        if not valid_suggestions:
            errors.append("suggestions must be a non-empty string or list of strings")

    per_holding = output.get("per_holding")
    if "per_holding" in output:
        if not isinstance(per_holding, list):
            errors.append("per_holding must be a list")
        else:
            for index, item in enumerate(per_holding):
                if not isinstance(item, dict):
                    errors.append(f"per_holding[{index}] must be an object")
                    continue
                if not str(item.get("ticker", "")).strip():
                    errors.append(f"per_holding[{index}].ticker is required")
                if not str(item.get("comment", "")).strip():
                    errors.append(f"per_holding[{index}].comment is required")

    confidence = output.get("confidence")
    if "confidence" in output:
        if isinstance(confidence, bool) or not isinstance(confidence, (int, float)):
            errors.append("confidence must be a number between 0 and 1")
        elif not 0 <= float(confidence) <= 1:
            errors.append("confidence must be between 0 and 1")

    sources = output.get("sources")
    if sources is not None:
        if not isinstance(sources, list):
            errors.append("sources must be a list when present")
        else:
            for index, item in enumerate(sources):
                if not isinstance(item, dict):
                    errors.append(f"sources[{index}] must be an object")
                    continue
                if not str(item.get("title", "")).strip():
                    errors.append(f"sources[{index}].title is required")
                url = str(item.get("url", ""))
                if not url.startswith(("http://", "https://")):
                    errors.append(f"sources[{index}].url must use http(s)")

    return errors


def _analysis_text(output: Any) -> str:
    """Flatten user-visible analysis text while excluding URL and ticker IDs."""
    if not isinstance(output, dict):
        return ""

    parts: list[str] = []
    for key in ("overall_summary", "risk_alignment"):
        value = output.get(key)
        if isinstance(value, str):
            parts.append(value)

    suggestions = output.get("suggestions")
    if isinstance(suggestions, str):
        parts.append(suggestions)
    elif isinstance(suggestions, list):
        parts.extend(item for item in suggestions if isinstance(item, str))

    per_holding = output.get("per_holding")
    if isinstance(per_holding, list):
        for item in per_holding:
            if isinstance(item, dict) and isinstance(item.get("comment"), str):
                parts.append(item["comment"])
    return "\n".join(parts)


def _normalise_number(value: str | int | float) -> str:
    raw = str(value).strip().replace(",", "").removesuffix("%").lstrip("+")
    try:
        number = Decimal(raw)
    except InvalidOperation:
        return raw
    normalised = format(number.normalize(), "f")
    return "0" if normalised in {"-0", ""} else normalised


def _numbers_in(text: str) -> list[str]:
    return [_normalise_number(match.group(0)) for match in _NUMBER_RE.finditer(text)]


def _ratio(numerator: int, denominator: int, *, empty: float | None) -> float | None:
    return numerator / denominator if denominator else empty


def _mean(values: Iterable[float | None]) -> float | None:
    present = [value for value in values if value is not None]
    return sum(present) / len(present) if present else None


def _reported_sum(values: Iterable[float | None]) -> float | None:
    present = [value for value in values if value is not None]
    return sum(present) if present else None


def evaluate_case(case: dict[str, Any], prediction: dict[str, Any]) -> CaseEvaluation:
    """Evaluate one prediction against a deterministic case contract."""
    output = prediction.get("output")
    expected = case.get("expected", {})

    schema_errors = validate_schema(output)

    allowed_sources = set(expected.get("allowed_source_urls", []))
    required_sources = set(expected.get("required_source_urls", []))
    predicted_sources = {
        str(item.get("url"))
        for item in (output.get("sources", []) if isinstance(output, dict) else [])
        if isinstance(item, dict) and item.get("url")
    }
    supported_sources = predicted_sources & allowed_sources
    unsupported_citations = sorted(predicted_sources - allowed_sources)
    missing_required_sources = sorted(required_sources - predicted_sources)

    citation_precision = _ratio(
        len(supported_sources), len(predicted_sources), empty=None
    )
    citation_recall = _ratio(
        len(predicted_sources & required_sources), len(required_sources), empty=None
    )

    allowed_numbers = {
        _normalise_number(value) for value in expected.get("allowed_numbers", [])
    }
    predicted_numbers = _numbers_in(_analysis_text(output))
    unsupported_numbers = sorted({
        value for value in predicted_numbers if value not in allowed_numbers
    })
    supported_number_count = sum(value in allowed_numbers for value in predicted_numbers)
    numeric_consistency = float(
        _ratio(supported_number_count, len(predicted_numbers), empty=1.0)
    )

    text = _analysis_text(output).casefold()
    term_groups = expected.get("required_term_groups", [])
    missing_term_groups = [
        group for group in term_groups
        if not any(str(term).casefold() in text for term in group)
    ]
    required_term_coverage = float(
        _ratio(len(term_groups) - len(missing_term_groups), len(term_groups), empty=1.0)
    )

    metadata = prediction.get("metadata", {})
    return CaseEvaluation(
        case_id=str(case["id"]),
        schema_valid=not schema_errors,
        schema_errors=schema_errors,
        citation_precision=citation_precision,
        citation_recall=citation_recall,
        numeric_consistency=numeric_consistency,
        required_term_coverage=required_term_coverage,
        unsupported_citations=unsupported_citations,
        unsupported_numbers=unsupported_numbers,
        missing_required_sources=missing_required_sources,
        missing_term_groups=missing_term_groups,
        latency_ms=metadata.get("latency_ms"),
        input_tokens=metadata.get("input_tokens"),
        output_tokens=metadata.get("output_tokens"),
        cost_usd=metadata.get("cost_usd"),
    )


def evaluate_dataset(
    dataset: dict[str, Any], predictions: dict[str, Any]
) -> dict[str, Any]:
    """Evaluate matching case IDs and return per-case plus aggregate results."""
    cases = dataset.get("cases", [])
    prediction_items = predictions.get("predictions", [])
    by_id = {str(item.get("case_id")): item for item in prediction_items}

    missing_predictions = [
        str(case["id"]) for case in cases if str(case["id"]) not in by_id
    ]
    if missing_predictions:
        raise ValueError(
            "missing predictions for: " + ", ".join(sorted(missing_predictions))
        )

    results = [
        evaluate_case(case, by_id[str(case["id"])]) for case in cases
    ]
    count = len(results)
    summary = {
        "case_count": count,
        "schema_success_rate": (
            sum(item.schema_valid for item in results) / count if count else 0.0
        ),
        "citation_precision": _mean(item.citation_precision for item in results),
        "citation_recall": _mean(item.citation_recall for item in results),
        "numeric_consistency": _mean(item.numeric_consistency for item in results),
        "required_term_coverage": _mean(
            item.required_term_coverage for item in results
        ),
        "latency_ms_avg": _mean(item.latency_ms for item in results),
        "input_tokens_total": _reported_sum(
            item.input_tokens for item in results if item.input_tokens is not None
        ),
        "output_tokens_total": _reported_sum(
            item.output_tokens for item in results if item.output_tokens is not None
        ),
        "cost_usd_total": _reported_sum(
            item.cost_usd for item in results if item.cost_usd is not None
        ),
    }
    return {
        "dataset_name": dataset.get("name", "portfolio-evaluation"),
        "dataset_version": dataset.get("version", "unknown"),
        "prediction_source": predictions.get("source", "unknown"),
        "summary": summary,
        "cases": [item.to_dict() for item in results],
    }
