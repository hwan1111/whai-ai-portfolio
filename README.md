# WHAi — 근거 기반 금융 AI 인사이트 플랫폼

> 시장 국면과 뉴스를 함께 분석해, 개인 투자자가 가격 변동의 이유와 포트폴리오 위험을 이해하도록 돕는 금융 AI 서비스

[![Portfolio Edition](https://img.shields.io/badge/Portfolio-Edition-6D5DFB)](https://github.com/hwan1111/whai-ai-portfolio)
[![Python](https://img.shields.io/badge/Python-3.12-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![FastAPI](https://img.shields.io/badge/FastAPI-Backend-009688?logo=fastapi&logoColor=white)](https://fastapi.tiangolo.com/)
[![MLflow](https://img.shields.io/badge/MLflow-LLMOps-0194E2?logo=mlflow&logoColor=white)](https://mlflow.org/)
[![Airflow](https://img.shields.io/badge/Airflow-Pipeline-017CEE?logo=apacheairflow&logoColor=white)](https://airflow.apache.org/)

## 이 저장소에 대하여

WHAi는 팀 프로젝트로 개발되었습니다. 저는 **팀장**으로서 서비스 통합 방향을 조율하고, **LLMOps와 서버·DB·배포 인프라를 중심으로 직접 설계·구현**했습니다.

이 저장소는 [원본 팀 저장소](https://github.com/hwan1111/whai)의 커밋과 기여자 이력을 보존한 **Portfolio Edition**입니다. 팀 전체 결과를 개인 성과로 포장하지 않고, 제가 맡은 문제와 기술적 판단을 검증 가능한 코드·PR과 함께 설명하는 것을 목적으로 합니다.

| 구분 | 내용 |
|---|---|
| 목표 직무 | AI Engineer — LLM Applications, Evaluation & Production Systems |
| 역할 | Team Lead · LLMOps & Infrastructure |
| 직접 담당 | LLM 운영 구조, 포트폴리오 분석, 서버·DB, CI/CD, 시스템 통합 |
| 협업 영역 | 시계열 모델, 뉴스 데이터 파이프라인, 프론트엔드 연동 |
| 원본 프로젝트 | [hwan1111/whai](https://github.com/hwan1111/whai) |

---

## 1. 해결하려던 문제

개인 투자자가 접하는 정보는 서로 분리되어 있습니다.

- 가격 차트는 **무슨 일이 일어났는지** 보여주지만 이유를 설명하지 않습니다.
- 뉴스 서비스는 기사를 나열하지만 **가격 흐름과의 관계**를 설명하지 않습니다.
- 포트폴리오 서비스는 수익률을 계산하지만 **현재 시장과 투자 성향을 함께 고려한 해석**이 부족합니다.

WHAi는 이를 하나의 흐름으로 연결했습니다.

```text
가격 시계열 → 상승·하락 국면 탐지 → 해당 기간 뉴스 수집
           → LLM 근거 분석 → D+5 예측·포트폴리오 인사이트
```

핵심은 단순한 LLM 호출이 아니라, **데이터 수집부터 추론·검증·관찰·실패 처리까지 운영 가능한 AI 시스템으로 만드는 것**이었습니다.

---

## 2. 핵심 기능

### 시장 국면과 뉴스 근거 분석

가격 시계열에서 상승·하락 국면을 탐지하고 해당 기간의 뉴스를 수집합니다. LLM은 가격 변화의 원인을 구조화된 JSON으로 생성하며, 원문 인용과 수치를 보존하도록 설계했습니다.

### 종목별 D+5 가격 예측

수익률·거래량·시장 지수·환율·VIX에 Markov Switching 기반 국면 피처를 결합했습니다. 팀 모델링 결과를 바탕으로 종목별로 트리·선형·PatchTST 모델을 선택해 서비스에 연결했습니다.

### 개인화 포트폴리오 분석

보유 비중, 진입가, 현재가, 손익, 섹터, 최근 뉴스와 투자 성향을 결합해 다음을 생성합니다.

- 포트폴리오 전체 요약
- 종목별 코멘트
- 투자 성향과 위험 수준의 정합성
- 주의사항과 개선 제안
- 분석 생성 이후 검색한 관련 최신 뉴스 링크 (본문의 직접 인용 근거와 구분)

### AI 운영 자동화

Airflow가 시장 데이터, 뉴스, 국면 분석, 예측과 재학습 흐름을 오케스트레이션합니다. MLflow는 프롬프트 버전, LLM trace, 토큰과 비용을 관리하고 GitHub Actions–ECR–EC2 흐름으로 서비스를 배포했습니다.

---

## 3. 시스템 구조

```mermaid
flowchart LR
    U[사용자] --> FE[Next.js]
    FE --> API[FastAPI]

    API --> DB[(MySQL<br/>회원·포트폴리오·예측)]
    API --> PA[포트폴리오 분석]

    subgraph AI[AI Serving & LLMOps]
        PA --> PR[MLflow Prompt Registry]
        PA --> GW[MLflow Gateway]
        GW --> OR[OpenRouter LLM]
        PA --> EV[근거 URL 교차검증]
        GW --> TR[Trace·Token·Cost]
    end

    subgraph PIPE[Daily Airflow Pipelines]
        MD[시장 데이터] --> RG[국면 탐지]
        NW[뉴스 수집·전처리] --> RA[국면 뉴스 분석]
        RG --> RA
        RG --> PRED[D+5 예측]
    end

    NW --> S3[(S3)]
    RA --> S3
    RA --> DB
    PRED --> DB
    S3 --> PA
```

상세 아키텍처와 AI 워크플로는 [프로젝트 제출 문서](Submit.md)에서 확인할 수 있습니다.

---

## 4. 나의 기여

기여 범위를 `Led`, `Built`, `Collaborated`로 구분했습니다.

### Led — 팀장으로서 주도

- 모델·뉴스·백엔드·프론트엔드가 연결되는 서비스 흐름과 컴포넌트 인터페이스 조율
- LLM 기능의 프롬프트 관리, 관찰 가능성, 실패 처리 원칙 수립
- 팀 결과물의 통합, 배포 우선순위와 기술 부채 정리
- 시스템 및 AI 워크플로 문서화

### Built — 직접 설계·구현

#### 1) MLflow 기반 LLMOps 계층

- MLflow Gateway로 모델과 API key를 애플리케이션 코드에서 분리
- Prompt Registry로 프롬프트를 버전 관리하고 로컬 fallback 경로 구성
- 입력·출력 token과 비용을 trace에 기록
- 저비용 운영 모델과 평가·레퍼런스 모델을 endpoint로 분리

근거: [PR #16](https://github.com/hwan1111/whai/pull/16), [PR #20](https://github.com/hwan1111/whai/pull/20), [PR #21](https://github.com/hwan1111/whai/pull/21)

#### 2) 개인화 포트폴리오 LLM 분석

- 투자 성향, 종목별 진입가·현재가·손익·최근 뉴스를 일관된 payload로 구성
- 운영 응답의 JSON 파싱과 필수 키 존재 확인 (별도 평가기는 타입·범위도 검사)
- 분석 실패가 사용자 스냅샷 저장 실패로 전파되지 않도록 트랜잭션 경계 분리
- 보유 수량과 평가액 등 민감 정보를 trace 입력에서 제외

근거: [PR #22](https://github.com/hwan1111/whai/pull/22), [PR #28](https://github.com/hwan1111/whai/pull/28)

#### 3) 관련 뉴스 링크 대조

당시 PR에는 MLflow Gateway가 OpenRouter의 web search server tool을 거부한 제약이 기록돼 있습니다. 검색만 별도 OpenRouter client로 분리하고 URL을 응답 annotation과 대조했습니다. Portfolio Edition에서는 annotation이 없는 경우의 검증 우회도 제거했습니다. 이는 링크가 인용 목록에 있는지 확인하는 기능이며, 뉴스가 분석의 모든 주장을 입증한다는 뜻은 아닙니다.

근거: [PR #34](https://github.com/hwan1111/whai/pull/34)

#### 4) 서버·DB·CI/CD 운영

- Docker 기반 서비스 구성과 EC2 운영 환경 통합
- GitHub Actions에서 변경 컴포넌트만 ECR에 빌드·배포하도록 범위 분리
- Docker Compose 프로젝트 차이로 발생한 container name 충돌 해결
- 수동 배포 target과 컴포넌트별 배포 흐름 구성

근거: [PR #23](https://github.com/hwan1111/whai/pull/23), [PR #25](https://github.com/hwan1111/whai/pull/25), [PR #26](https://github.com/hwan1111/whai/pull/26), [PR #27](https://github.com/hwan1111/whai/pull/27)

### Collaborated — 팀원과 공동 작업

- 종목별 시계열 모델을 서비스 예측 파이프라인에 연결
- 뉴스 수집·전처리 산출물과 LLM 요약의 데이터 계약 조율
- 프론트엔드 대시보드와 포트폴리오 분석 응답 연동
- Airflow DAG 간 실행 순서와 외부 저장소 연결 검토

모델별 실험과 프론트엔드 구현은 각 담당 팀원의 기여이며, 전체 이력은 [Contributors](https://github.com/hwan1111/whai-ai-portfolio/graphs/contributors)에서 확인할 수 있습니다.

---

## 5. 핵심 기술적 의사결정

| 문제 | 결정 | 이유와 결과 |
|---|---|---|
| 프롬프트와 API key가 서비스 코드에 결합 | MLflow Gateway·Prompt Registry 도입 | 모델·프롬프트 변경과 애플리케이션 배포를 분리하고 호출 이력을 추적 |
| LLM이 존재하지 않는 뉴스 URL을 만들 가능성 | web search annotation과 생성 URL 교차검증 | 실제 검색 응답에서 확인된 링크만 사용자에게 노출 |
| LLM 장애가 포트폴리오 저장까지 실패시킬 위험 | 스냅샷 선저장 후 분석 결과 업데이트 | 외부 AI 의존성이 핵심 사용자 데이터 저장을 막지 않도록 격리 |
| 모든 변경에서 Airflow까지 재빌드 | 변경 경로 기반 컴포넌트 배포 | 불필요한 빌드와 실패 전파 범위를 축소 |
| 보유 정보가 trace에 기록될 위험 | 최소 메타데이터만 관찰 | 디버깅 가능성과 개인정보 최소화 사이의 균형 확보 |

---

## 6. 품질과 신뢰성

### 현재 코드에 적용된 장치

- 구조화 출력 필수 키 검증
- JSON parsing 실패 및 외부 서비스 예외 처리
- Airflow 작업 재시도와 단계별 산출물 저장
- LLM 실패 시 핵심 기능을 유지하는 graceful degradation
- mock 기반 포트폴리오 분석·근거 뉴스 단위 테스트
- LLM 호출별 token·cost trace

### 팀 모델링 결과

종목별 예측 모델 실험은 팀 모델링 담당자의 성과이며 제 개인 모델 성과로 주장하지 않습니다. 당시 보고된 모델·피처·종목별 결과는 [팀 모델 문서](docs/model_summary.md)에 보존했습니다. Portfolio Edition에서는 해당 학습과 평가를 재실행하지 않았으므로, 과거 문서의 수치를 이번에 검증한 성능으로 제시하지 않습니다.

### Portfolio Edition에서 보완 중인 평가

기존 프로젝트는 LLM 기능에 비해 재현 가능한 정량 평가 자료가 부족했습니다. 이 저장소에서는 합성 포트폴리오로 구성한 작은 고정 평가셋과 외부 API가 필요 없는 deterministic evaluator를 추가했습니다.

- 출력 구조 검사 통과율
- 허용 URL 목록 기준 citation precision·recall
- 답변에서 추출한 숫자와 허용 숫자 목록의 일치 여부
- 필수 표현 포함 여부 (의미적 정확성과 구분)
- 실제 호출 시 처리 시간·사용량·공급자가 보고한 비용 수집

기사와 주장의 의미적 일치, 숫자가 올바른 종목·기간에 연결됐는지, 사용자에게 유용한 설명인지는 별도의 사람 검토가 필요합니다.

[평가 계약과 smoke report](docs/LLM_EVALUATION.md)는 정상 답변, 가짜 URL·수치, 스키마 오류를 evaluator가 구분하는지 검증합니다. smoke 수치는 **실제 운영 LLM 성능이 아닙니다**.

[실제 baseline 리포트](docs/LIVE_BASELINE.md)는 OpenRouter의 GPT-4.1 mini를 합성 사례 3개에 호출한 결과입니다. 구조·URL·숫자 목록 검사는 모두 통과했지만, 입력에 없는 인과 설명과 단정이 발견됐습니다. 응답 보고 비용은 총 **0.0026772 USD**, 평균 처리 시간은 **7.82초**였습니다. 원본 출력과 재채점 명령을 공개하며 전체 운영 파이프라인 평가와 구분합니다.

---

## 7. 기술 스택

| 영역 | 기술 |
|---|---|
| AI·ML | Markov Switching AR, LightGBM, XGBoost, ExtraTrees, ElasticNet, Huber, PatchTST |
| LLMOps | MLflow 3.12, Gateway, Prompt Registry, Tracing, OpenRouter |
| Data Pipeline | Apache Airflow, AWS S3, pykrx, FinanceDataReader |
| Backend | FastAPI, SQLAlchemy, Pydantic, JWT, slowapi |
| Frontend | Next.js 16, React 19 |
| Database | Aiven MySQL, PostgreSQL |
| Infra | Docker, AWS EC2·ECR, GitHub Actions |

---

## 8. 저장소 구조

```text
airflow/           일일 데이터·뉴스·예측·재학습 DAG
backend/           FastAPI API, 인증, 포트폴리오·뉴스·가격 라우터
frontend/          Next.js 대시보드와 마이리포트
model/             LLM prompt와 시계열 모델 실험
src/llm_utils/     Gateway, Prompt Registry, 평가, 포트폴리오 분석
script/            데이터 수집·전처리·평가·운영 스크립트
test/              백엔드와 LLM 파이프라인 테스트
docs/              모델·MLflow·CI/CD 상세 문서
```

---

## 9. 10분 오프라인 데모

외부 DB, S3, MLflow, API key 없이 포트폴리오 분석의 핵심 계약을 실행할 수 있습니다.

```bash
python script/run_portfolio_demo.py
```

데모는 프로덕션과 같은 보유 종목 집계와 prompt fallback을 사용해 `집계 → prompt 렌더링 → 구조화 mock 출력 → 근거·수치 평가`를 수행합니다. **LLM 생성만 curated mock으로 대체**하며 실제 모델 품질로 주장하지 않습니다.

실행 후 `demo/output/`에서 렌더링된 prompt, 분석 JSON, 평가 JSON을 확인할 수 있습니다. 상세 범위는 [오프라인 데모 문서](docs/DEMO.md)에 정리했습니다.

---

## 10. 현재 한계와 개선 범위

이 프로젝트를 완성된 상용 투자 서비스로 포장하지 않습니다.

- 전체 실행은 외부 DB, S3, MLflow와 모델 artifact에 의존해 초기 설정 비용이 큽니다.
- LLM 품질을 비교할 고정 evaluation set과 공개 리포트가 아직 부족합니다.
- 프론트엔드 자동화 테스트와 API 전체 coverage가 충분하지 않습니다.
- 일부 운영 설정은 환경변수화·권한 축소·immutable 배포가 더 필요합니다.
- 가격 예측은 제한된 종목과 평가 기간의 결과이며 미래 수익을 보장하지 않습니다.

Portfolio Edition은 전체 재개발 대신 다음 범위에 집중합니다.

- [x] 팀 결과와 개인 기여를 구분한 포트폴리오 README
- [x] 고정 평가 계약과 offline evaluator smoke report
- [x] 샘플 데이터 기반 10분 오프라인 데모
- [x] 실제 모델의 소규모 baseline 평가와 원본 출력 공개
- [OpenRouter 직접 호출 결과](docs/LIVE_BASELINE.md)를 공개했습니다. Gateway·DB·S3를 포함한 전체 운영 경로는 평가하지 않았습니다. [실행 방법](docs/LIVE_EVALUATION.md)도 제공합니다.
- [ ] 핵심 보안·배포 취약점 보완
- 인증 개선: 기본 JWT 키 제거, 토큰 용도·발급자·필수 정보 검증 및 명시적 CORS 허용 목록 추가 ([검증 및 적용 조건](docs/AUTH_HARDENING.md)).
- 배포 제어 개선: SHA 일치, 대상 저장소 확인, 실패 전파와 모의 테스트 추가 ([검증 범위와 미완료 조건](docs/DEPLOYMENT.md)). 실제 서버 배포와 Airflow 이미지 검증은 미완료입니다.
- [x] 대표 기술 사례 세 개의 근거와 면접 초안 정리
- [면접 사례 안내](docs/INTERVIEW_CASES.md): 평가 설계, LLM 추적·뉴스 링크 검증, 배포 제어를 다룹니다. 당시 기여와 AI 도구를 활용한 이번 보완을 구분하며, 본인의 설명 연습과 답변 검토는 남아 있습니다.

---

## 11. 관련 문서

- [면접 사례 세 개와 기여 근거](docs/INTERVIEW_CASES.md)
- [개방형 답변의 평가 기준 설계 회고](docs/EVALUATION_CASE_STUDY.md)
- [프로젝트 전체 설명과 AI 워크플로](Submit.md)
- [자격증명 없는 10분 오프라인 데모](docs/DEMO.md)
- [LLM 평가 계약과 재현 가능한 smoke report](docs/LLM_EVALUATION.md)
- [종목별 모델 구조와 평가](docs/model_summary.md)
- [MLflow 워크플로](docs/MLFLOW_WORKFLOW.md)
- [CI/CD 구성](docs/CI_CD_SETUP.md)
- [Token tracking](docs/TOKEN_TRACKING.md)

---

## Disclaimer

이 프로젝트는 교육·연구 및 포트폴리오 목적으로 제작되었습니다. 제공되는 분석과 예측은 투자 자문이나 매수·매도 권유가 아니며, 실제 투자 판단의 근거로 사용할 수 없습니다.

