# WHAi Portfolio LLM Evaluation

- Dataset: `whai-portfolio-grounding` v1.0.0
- Prediction source: `curated_evaluator_smoke_fixture`
- Cases: 3

> **범위 주의:** 이 결과는 평가기가 정상·환각·스키마 오류를 구분하는지
> 확인하는 curated smoke fixture입니다. 실제 운영 LLM의 품질 점수가 아닙니다.
> 실제 모델 출력은 동일한 JSON 계약으로 별도 실행해 비교해야 합니다.

## Summary

| Metric | Result | What it checks |
|---|---:|---|
| Schema success rate | 66.7% | 필수 키·타입·confidence 범위 |
| Citation precision | 50.0% | 출력 링크 중 입력 근거에 존재하는 비율 |
| Citation recall | 33.3% | 필수 근거 링크를 회수한 비율 |
| Numeric consistency | 66.7% | 답변 수치 중 입력으로 지지되는 비율 |
| Required-term coverage | 100.0% | 위험·분산 등 필수 개념 포함 비율 |
| Average latency | N/A | 실제 runner metadata가 있을 때만 집계 |
| Total token cost | N/A | 실제 runner metadata가 있을 때만 집계 |

## Case details

| Case | Schema | Citation P/R | Numeric | Terms | Main failures |
|---|---|---:|---:|---:|---|
| semiconductor_concentration | PASS | 100.0% / 100.0% | 100.0% | 100.0% | - |
| defensive_loss_control | PASS | 0.0% / 0.0% | 0.0% | 100.0% | unsupported URL: https://hallucinated.example.com/kb-upside<br>unsupported number: 12<br>missing source: https://news.example.com/rate-volatility |
| multi_sector_balance | FAIL | N/A / 0.0% | 100.0% | 100.0% | missing required keys: per_holding<br>confidence must be a number between 0 and 1<br>missing source: https://news.example.com/export-demand |

## Reproduce

```bash
python script/evaluate_portfolio_outputs.py \
  --dataset evaluation/portfolio_eval_set.json \
  --outputs evaluation/evaluator_smoke_outputs.json \
  --json-out evaluation/results/evaluator_smoke.json \
  --markdown-out docs/LLM_EVALUATION.md
```

## Next evidence required

1. 동일 평가셋에 현재 MLflow Gateway 모델의 원본 출력을 저장합니다.
2. 모델명·프롬프트 버전·latency·token·cost metadata를 함께 기록합니다.
3. fixture 결과와 실제 모델 결과를 구분해 README에 실제 수치만 인용합니다.
4. 실패 case를 prompt 또는 parser 개선으로 연결하고 재평가합니다.
