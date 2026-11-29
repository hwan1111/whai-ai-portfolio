# 실제 LLM 답변 수집과 평가

[2026-11-29 실제 baseline](LIVE_BASELINE.md)에 OpenRouter 직접 호출 3건의 결과를 공개했다. 아래는 추가 실행 방법이며 dry run이나 테스트 transport 결과를 실제 LLM 평가로 제시하지 않는다.

## 먼저 요청 확인

Python 3.10 이상에서 외부 서비스나 패키지 없이 실행한다. 새로운 디렉토리를 지정해야 하며 기존 실행은 덮어쓰지 않는다.

```bash
python -S script/run_portfolio_evaluation.py \
  --model mid_performance_llm \
  --out-dir evaluation/runs/preview-01
```

manifest.json에 dry_run 표시와 데이터·프롬프트·요청·실행기 hash가 남는다. requests.json에는 모델에 보낼 정확한 내용이 저장된다. dataset.json의 expected 항목은 평가에만 쓰며 모델 요청에서 제외한다. 이 단계에는 outputs.json이나 품질 리포트가 생성되지 않는다.

## 실제 호출

환경 변수 PORTFOLIO_EVAL_BASE_URL에 chat/completions 직전 경로를 지정한다. 기존 Gateway라면 /gateway/mlflow/v1, OpenAI 호환 서비스라면 해당 서비스가 제공하는 base path를 포함한다. 외부 서버는 HTTPS, 로컬 터널은 localhost HTTP를 허용한다. 저장소에 들어 있던 과거 팀 서버 주소를 자동 사용하지 않는다.

Bearer 인증은 PORTFOLIO_EVAL_API_KEY, Gateway Basic 인증은 PORTFOLIO_EVAL_USERNAME과 PORTFOLIO_EVAL_PASSWORD를 로컬 환경에 설정한다. 비밀값을 채팅·PR·실행 인자에 넣지 않는다. 실행기는 .env를 자동으로 불러오지 않는다.

모델/route와 호출 환경, 비용 한도를 확인한 뒤 실행한다. 실제 호출에는 httpx가 필요하다.

```bash
python script/run_portfolio_evaluation.py \
  --model mid_performance_llm \
  --out-dir evaluation/runs/baseline-01 \
  --max-cases 3 --max-tokens 1000 --execute
```

평가셋의 모든 사례를 실행하되 max-cases보다 크면 호출 전에 거부한다. 조용히 일부만 추출하지 않는다. 사례당 한 번 호출하고 자동 재시도나 숨겨진 연결 확인 호출은 없다. 3사례·1,000 출력 토큰 한도는 금액 제한이 아니다. 입력 토큰 과금과 공급자 과금 규칙은 별도로 확인해야 한다.

## 결과와 해석

- requests.json, dataset.json: 정확한 요청과 평가 기준
- response_000.json 등: HTTP 성공 응답의 원본 JSON; 요청 실패에는 응답 파일이 없을 수 있다
- outputs.json: 요청한 모델/route, 응답이 보고한 모델, 파싱된 답변, usage, 실패 상태
- manifest.json: 생성 시각과 버전·hash. 토큰이나 인증 정보를 저장하지 않는다
- evaluation.json, report.md: 저장된 답변에 대한 결정론적 평가

응답의 model 필드가 실제 공급자 모델명이 아니라 route일 수도 있다. 이때 운영자의 모델 매핑 기록이 별도로 필요하다. 공급자가 usage를 주지 않으면 값을 추정하지 않는다. 비용은 응답 usage.cost가 보고한 경우만 기록하며, 리포트의 cost coverage와 함께 읽는다. 보고된 0과 미보고를 구분한다. latency는 클라이언트에서 측정한 사례 처리 시간이며 모델 순수 추론 시간이 아니다.

요청·파싱 실패도 outputs.json에 남고 schema 실패로 집계한다. 이런 실패가 있으면 실행기는 1을 반환한다. 구조화 답변은 있지만 품질 검사가 실패한 경우에도 리포트가 생성되므로, 실행 코드가 0이라고 좋은 모델이라는 뜻은 아니다. 요청 예외의 상세 문자열은 인증값이 섞일 수 있어 저장하지 않고 예외 종류만 기록한다.

이 프롬프트는 고정된 합성 평가용이다. 운영 파이프라인의 DB·S3·뉴스 검색·Prompt Registry 전체를 호출하지 않는다. 따라서 결과는 **해당 모델/route + 평가 프롬프트 + 합성 사례**의 결과로 이름 붙인다. temperature=0도 공급자 변경이나 비결정적 추론까지 통제하지 못하므로 원본 출력과 hash를 보관한다.

평가기는 허용된 숫자·URL 목록과의 일치를 검사한다. 같은 숫자를 다른 종목에 잘못 연결한 답변이나 URL의 문맥상 근거 여부를 완전히 검증하지 않는다. 실패로 비어 있는 답변은 추출 숫자가 없어 numeric consistency만 높게 보일 수 있으므로 schema 성공률과 사례별 원문을 함께 확인한다. 사례 수가 3개이므로 일반 성능으로 확대 해석하지 않는다.

## 비교와 다음 실험

baseline을 보존한 뒤 프롬프트 또는 모델 한 가지를 바꾸고 새 디렉토리에 실행한다. 첫 3사례를 수정에 사용했다면 개발셋으로 명시하고, 최종 비교에는 보지 않은 추가 사례가 필요하다. 프롬프트 hash가 달라졌는지 확인하고 원문 오류·선호 이유를 사람 평가로 기록한다.

실행 결과 디렉토리는 기본적으로 Git에서 제외한다. 공개 전 합성 입력 여부와 원본 응답을 검토하고, 검증된 결과만 별도로 커밋한다. 첫 실제 결과는 evaluation/results/openrouter-baseline-20261129에 보존했다.
