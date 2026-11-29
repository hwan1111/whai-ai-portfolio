"""Keep existing package-level imports compatible with lazy loading."""

from importlib import import_module

import pytest

import src.llm_utils as package


@pytest.mark.parametrize("name,module", [
    ("GatewayClient", "gateway_client"),
    ("MLflowLogger", "mlflow_logger"),
    ("RougeMetrics", "evaluation_metrics"),
    ("BertScoreMetrics", "evaluation_metrics"),
    ("QualitativeMetrics", "evaluation_metrics"),
    ("RougeScores", "evaluation_metrics"),
    ("BertScores", "evaluation_metrics"),
    ("QualitativeScore", "evaluation_metrics"),
    ("NewsEvaluator", "evaluation_engine"),
    ("EvaluationResult", "evaluation_engine"),
])
def test_public_import_preserves_original_class(name, module):
    assert getattr(package, name) is getattr(import_module(f"src.llm_utils.{module}"), name)
