"""
LLMOps 유틸리티 패키지

원격 MLflow 서버와의 상호작용, 프롬프트 관리, LLM 호출 등을 지원합니다.
"""

from importlib import import_module

# Pure contract/evaluator imports must not initialize optional service clients.
# Preserve the package's public API, loading each dependency only on demand.
_EXPORT_MODULES = {
    "GatewayClient": "gateway_client",
    "MLflowLogger": "mlflow_logger",
    "RougeMetrics": "evaluation_metrics",
    "BertScoreMetrics": "evaluation_metrics",
    "QualitativeMetrics": "evaluation_metrics",
    "RougeScores": "evaluation_metrics",
    "BertScores": "evaluation_metrics",
    "QualitativeScore": "evaluation_metrics",
    "NewsEvaluator": "evaluation_engine",
    "EvaluationResult": "evaluation_engine",
}


def __getattr__(name):
    if name not in _EXPORT_MODULES:
        raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
    value = getattr(import_module(f".{_EXPORT_MODULES[name]}", __name__), name)
    globals()[name] = value
    return value

__all__ = [
    "MLflowLogger",
    "GatewayClient",
    "RougeMetrics",
    "BertScoreMetrics",
    "QualitativeMetrics",
    "RougeScores",
    "BertScores",
    "QualitativeScore",
    "NewsEvaluator",
    "EvaluationResult",
]
