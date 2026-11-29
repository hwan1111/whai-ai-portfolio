#!/usr/bin/env python3
"""Capture bounded, explicit chat-completions evaluations on synthetic inputs."""
from __future__ import annotations

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import time
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.llm_utils.portfolio_evaluator import evaluate_dataset
from script.evaluate_portfolio_outputs import render_markdown

PROMPT_VERSION = "portfolio-evaluation-v1"
SYSTEM_PROMPT = """당신은 금융 정보의 이해를 돕는 분석 도우미입니다.
제공된 합성 입력만 사용하고 입력에 없는 사실이나 수치를 만들지 마세요.
뉴스는 합성 근거이며 실제 시장 사실로 표현하지 마세요. 누락된 정보는 명시하세요.
투자 성향과 집중 위험을 설명하고 매수·매도 지시나 수익 보장을 하지 마세요.
답변은 한국어 JSON 객체 하나로 작성하세요:
overall_summary: 문자열, per_holding: [{ticker: 문자열, comment: 문자열}],
risk_alignment: 문자열, suggestions: 문자열 배열, confidence: 0~1 숫자,
sources: [{ticker: 문자열, title: 문자열, url: 문자열}].
sources에는 사용한 입력 근거 URL만 넣으세요. 근거가 없다면 빈 배열을 사용하세요."""


def save(path, value):
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def digest(value):
    return hashlib.sha256(json.dumps(value, ensure_ascii=False, sort_keys=True).encode()).hexdigest()


def make_requests(dataset, model, max_tokens):
    ids = [case["id"] for case in dataset["cases"]]
    if not ids or len(set(ids)) != len(ids):
        raise ValueError("Evaluation requires nonempty, unique case IDs")
    return [{"case_id": case["id"], "request": {
        "model": model, "temperature": 0, "max_tokens": max_tokens,
        "messages": [{"role": "system", "content": SYSTEM_PROMPT},
                     {"role": "user", "content": json.dumps(case["input"], ensure_ascii=False)}],
    }} for case in dataset["cases"]]


def parse_output(raw):
    content = raw["choices"][0]["message"]["content"]
    if not isinstance(content, str):
        raise ValueError("Nontext response")
    text = content.strip()
    match = re.fullmatch(r"```(?:json)?\s*(.*?)\s*```", text, re.DOTALL)
    if match:
        text = match.group(1)
    output = json.loads(text)
    if not isinstance(output, dict):
        raise ValueError("Response must be a JSON object")
    return output


def capture(requests, send, out_dir, source="live_chat_completions"):
    """One request per case; preserve errors and raw data, never retry silently."""
    predictions = {"source": source, "predictions": []}
    for index, item in enumerate(requests):
        start = time.perf_counter()
        metadata = {"requested_model": item["request"]["model"]}
        record = {"case_id": item["case_id"], "output": None, "metadata": metadata}
        try:
            raw = send(item["request"])
            save(out_dir / f"response_{index:03d}.json", raw)
            if isinstance(raw, dict):
                metadata["returned_model"] = raw.get("model")
                metadata["response_id"] = raw.get("id")
                usage = raw.get("usage") or {}
                for source_key, target in [("prompt_tokens", "input_tokens"), ("completion_tokens", "output_tokens"), ("cost", "cost_usd")]:
                    value = usage.get(source_key) if isinstance(usage, dict) else None
                    if isinstance(value, (int, float)) and not isinstance(value, bool) and value >= 0:
                        metadata[target] = value
            try:
                record["output"] = parse_output(raw)
                record["status"] = "response_parsed"
            except (KeyError, IndexError, TypeError, ValueError):
                record["status"] = "parse_error"
        except Exception as error:
            # Exception messages/HTTP error bodies may contain credentials; omit them.
            record["status"] = "request_error"
            record["error_type"] = type(error).__name__
        metadata["latency_ms"] = round((time.perf_counter() - start) * 1000, 2)
        predictions["predictions"].append(record)
        save(out_dir / "outputs.json", predictions)
    return predictions


def connection():
    base = os.environ.get("PORTFOLIO_EVAL_BASE_URL", "").rstrip("/")
    url = urlsplit(base)
    if url.scheme not in {"http", "https"} or not url.hostname or url.username or url.password or url.query or url.fragment:
        raise ValueError("Set PORTFOLIO_EVAL_BASE_URL without credentials, query or fragment")
    if url.scheme != "https" and url.hostname not in {"localhost", "127.0.0.1", "::1"}:
        raise ValueError("Use HTTPS or a local tunnel for a remote evaluation server")
    key = os.environ.get("PORTFOLIO_EVAL_API_KEY")
    user = os.environ.get("PORTFOLIO_EVAL_USERNAME")
    password = os.environ.get("PORTFOLIO_EVAL_PASSWORD")
    if bool(user) != bool(password) or (key and user):
        raise ValueError("Configure either an API key or a complete username/password pair")
    return base + "/chat/completions", ({"Authorization": f"Bearer {key}"} if key else {}), ((user, password) if user else None)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dataset", type=Path, default=ROOT / "evaluation/portfolio_eval_set.json")
    parser.add_argument("--model", required=True, help="Explicit provider model or Gateway route")
    parser.add_argument("--out-dir", type=Path, required=True, help="New directory; existing runs are never overwritten")
    parser.add_argument("--max-cases", type=int, default=3)
    parser.add_argument("--max-tokens", type=int, default=1000)
    parser.add_argument("--execute", action="store_true", help="Make real API calls; may incur charges")
    args = parser.parse_args()
    if not 1 <= args.max_cases <= 20 or not 1 <= args.max_tokens <= 4096:
        parser.error("max-cases must be 1..20 and max-tokens 1..4096")
    dataset = json.loads(args.dataset.read_text(encoding="utf-8"))
    if len(dataset["cases"]) > args.max_cases:
        parser.error("Dataset exceeds max-cases; no calls made (no silent truncation)")
    requests = make_requests(dataset, args.model, args.max_tokens)
    settings = connection() if args.execute else None
    args.out_dir.mkdir(parents=True, exist_ok=False)
    save(args.out_dir / "dataset.json", dataset)
    save(args.out_dir / "requests.json", requests)
    save(args.out_dir / "manifest.json", {
        "mode": "live" if args.execute else "dry_run", "created_at": datetime.now(timezone.utc).isoformat(),
        "prompt_version": PROMPT_VERSION, "prompt_sha256": digest(SYSTEM_PROMPT),
        "dataset_sha256": digest(dataset), "requests_sha256": digest(requests),
        "runner_sha256": hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
        "requested_model": args.model, "case_count": len(requests),
        "max_output_tokens_per_call": args.max_tokens, "temperature": 0,
        "scope": "Synthetic evaluation prompt, not the full production pipeline",
    })
    if not args.execute:
        print(f"DRY RUN: prepared {len(requests)} requests; no model called")
        return 0
    import httpx
    endpoint, headers, auth = settings
    with httpx.Client(timeout=60, headers=headers, auth=auth, follow_redirects=False) as client:
        def send(payload):
            response = client.post(endpoint, json=payload)
            response.raise_for_status()
            return response.json()
        predictions = capture(requests, send, args.out_dir)
    evaluation = evaluate_dataset(dataset, predictions)
    save(args.out_dir / "evaluation.json", evaluation)
    failures = sum(item["status"] != "response_parsed" for item in predictions["predictions"])
    paths = tuple(args.out_dir / name for name in ("dataset.json", "outputs.json", "evaluation.json", "report.md"))
    report = render_markdown(evaluation, "WHAi synthetic live evaluation", paths)
    coverage = sum("cost_usd" in item["metadata"] for item in predictions["predictions"])
    report += f"\n## Capture status\n\n- Request/parse failures: {failures}/{len(requests)}\n- Reported cost coverage: {coverage}/{len(requests)}\n- Prompt: {PROMPT_VERSION}; exact inputs and hashes: manifest.json / requests.json\n"
    (args.out_dir / "report.md").write_text(report, encoding="utf-8")
    print(f"Captured {len(requests)} attempts; request/parse failures: {failures}")
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
