# WHAi 10-minute offline demo

이 데모는 자격증명, 외부 DB, S3, MLflow 또는 네트워크 없이 포트폴리오 분석의 핵심 계약을 재현합니다.

```bash
python script/run_portfolio_demo.py
```

Python 3.10 이상이 필요하며 데모를 위해 requirements.txt를 설치할 필요는 없습니다.
외부 패키지가 로드되지 않는 조건은 `python -S script/run_portfolio_demo.py`로 검증합니다.
패키지 초기화가 Gateway/MLflow를 즉시 불러오던 문제를 수정해, 필요한 서비스 클래스를 사용하는 시점에만 로드합니다.

실행 흐름은 다음과 같습니다.

1. 합성 포트폴리오와 뉴스 근거를 로드합니다.
2. 프로덕션과 같은 `aggregate_holdings`와 `build_holdings_payload`를 실행합니다.
3. 실제 로컬 fallback인 `portfolio_analysis.yaml`을 렌더링합니다.
4. LLM 호출만 명시적으로 curated mock 응답으로 대체합니다.
5. schema, citation precision·recall, numeric consistency, 필수 개념을 평가합니다.
6. `demo/output/`에 렌더링된 prompt, 분석 JSON, 평가 JSON을 저장합니다.

정상 실행 결과:

```text
WHAi offline portfolio demo
Generation mode: CURATED MOCK (no LLM or network call)
...
Result: PASS
```

## 생성 파일

- `demo/output/rendered_prompt.txt`: 실제 입력값이 치환된 prompt
- `demo/output/analysis.json`: 집계 결과와 mock 구조화 출력
- `demo/output/evaluation.json`: 결정론적 평가 결과

## 이 데모가 증명하는 것과 증명하지 않는 것

증명하는 것:

- 프로덕션 집계 로직과 LLM 입력 계약이 외부 서비스 없이 실행됨
- fallback prompt가 완전하게 렌더링됨
- 구조화 출력과 근거·수치 검증이 한 흐름으로 연결됨
- 다른 개발자가 10분 이내에 핵심 구조를 확인할 수 있음

증명하지 않는 것:

- 실제 LLM의 답변 품질
- 운영 환경의 latency, token, cost
- S3·DB·MLflow의 네트워크 통합 상태
- 투자 성과 또는 미래 가격 예측 정확도

실제 LLM baseline은 같은 계약으로 출력을 저장한 뒤 [LLM 평가 문서](LLM_EVALUATION.md)에서 별도로 비교합니다.
