import json
import os
from pathlib import Path
import subprocess
import sys

import pytest

from script import run_portfolio_evaluation as runner
from script.evaluate_portfolio_outputs import render_markdown
from src.llm_utils.portfolio_evaluator import evaluate_dataset

ROOT = Path(__file__).resolve().parents[2]


def dataset():
    return {"name": "synthetic-test", "version": "1", "cases": [
        {"id": "one", "input": {"invest_type": "위험중립형"},
         "expected": {"required_term_groups": [["SECRET_EXPECTATION"]]}}
    ]}


def test_expected_answers_never_enter_model_request():
    requests = runner.make_requests(dataset(), "explicit-model", 100)
    assert "SECRET_EXPECTATION" not in json.dumps(requests)
    assert requests[0]["request"]["temperature"] == 0


def test_duplicate_case_ids_rejected():
    data = dataset()
    data["cases"] *= 2
    with pytest.raises(ValueError):
        runner.make_requests(data, "model", 100)


def test_capture_preserves_raw_usage_and_parse_failure(tmp_path):
    raw = {"model": "returned-model", "choices": [{"message": {"content": "not JSON"}}],
           "usage": {"prompt_tokens": 10, "completion_tokens": 0, "cost": 0}}
    result = runner.capture(runner.make_requests(dataset(), "route", 100),
                            lambda request: raw, tmp_path, source="test_transport_stub")
    record = result["predictions"][0]
    assert record["status"] == "parse_error"
    assert record["output"] is None
    assert record["metadata"]["returned_model"] == "returned-model"
    assert record["metadata"]["cost_usd"] == 0
    assert json.loads((tmp_path / "response_000.json").read_text()) == raw
    assert evaluate_dataset(dataset(), result)["summary"]["schema_success_rate"] == 0
    assert evaluate_dataset(dataset(), result)["summary"]["cost_usd_total"] == 0


def test_no_retry_or_exception_secret_leak(tmp_path):
    calls = []
    def fail(request):
        calls.append(request)
        raise RuntimeError("sensitive-auth-value")
    result = runner.capture(runner.make_requests(dataset(), "route", 100), fail,
                            tmp_path, source="test_transport_stub")
    assert len(calls) == 1
    assert result["predictions"][0]["status"] == "request_error"
    assert "sensitive-auth-value" not in (tmp_path / "outputs.json").read_text()


@pytest.mark.parametrize("content", ['{"confidence":0.2}', '```json\n{"confidence":0.2}\n```'])
def test_plain_and_fenced_json(content):
    assert runner.parse_output({"choices": [{"message": {"content": content}}]}) == {"confidence": 0.2}


def test_dry_run_without_dependencies_does_not_produce_model_results(tmp_path):
    out = tmp_path / "run"
    cmd = [sys.executable, "-S", str(ROOT / "script/run_portfolio_evaluation.py"),
           "--model", "test-route", "--out-dir", str(out)]
    result = subprocess.run(cmd, capture_output=True, text=True)
    assert result.returncode == 0, result.stderr
    assert "DRY RUN" in result.stdout
    assert json.loads((out / "manifest.json").read_text())["mode"] == "dry_run"
    assert not (out / "outputs.json").exists()
    assert subprocess.run(cmd, capture_output=True).returncode != 0


@pytest.mark.parametrize("url", ["", "https://user:password@example.com/v1", "http://remote.example/v1", "https://example.com/v1?key=secret"])
def test_unsafe_or_missing_connection_rejected(monkeypatch, url):
    monkeypatch.setenv("PORTFOLIO_EVAL_BASE_URL", url)
    with pytest.raises(ValueError):
        runner.connection()


def test_report_reproduction_uses_actual_run_paths():
    result = evaluate_dataset(dataset(), {"source": "test_transport_stub", "predictions": [{"case_id": "one", "output": None}]})
    report = render_markdown(result, "Test", ("run/data.json", "run/outputs.json", "run/eval.json", "run/report.md"))
    assert "--outputs run/outputs.json" in report
    assert "evaluator_smoke_outputs.json" not in report


def test_execute_writes_report_with_mock_http_transport(tmp_path, monkeypatch):
    import httpx
    source = tmp_path / "dataset.json"
    source.write_text(json.dumps(dataset()))
    out = tmp_path / "captured"
    monkeypatch.setenv("PORTFOLIO_EVAL_BASE_URL", "https://synthetic.example/v1")
    monkeypatch.setenv("PORTFOLIO_EVAL_API_KEY", "test-only-secret")
    monkeypatch.delenv("PORTFOLIO_EVAL_USERNAME", raising=False)
    monkeypatch.delenv("PORTFOLIO_EVAL_PASSWORD", raising=False)
    monkeypatch.setattr(sys, "argv", ["runner", "--dataset", str(source), "--model", "test-model",
                                    "--out-dir", str(out), "--execute"])
    calls = []
    class Client:
        def __init__(self, **kwargs):
            assert kwargs["follow_redirects"] is False
        def __enter__(self):
            return self
        def __exit__(self, *args):
            pass
        def post(self, url, json):
            calls.append(json)
            return httpx.Response(200, request=httpx.Request("POST", url), json={
                "choices": [{"message": {"content": '{"overall_summary":"synthetic"}'}}]
            })
    monkeypatch.setattr(httpx, "Client", Client)
    assert runner.main() == 0
    assert len(calls) == 1
    assert json.loads((out / "evaluation.json").read_text())["summary"]["schema_success_rate"] == 0
    assert str(out / "outputs.json") in (out / "report.md").read_text()
    assert "test-only-secret" not in "".join(path.read_text() for path in out.iterdir())
