# 인증 경계 보완 — Portfolio Edition

이 사례는 팀 프로젝트 이후 개인 포트폴리오 개선 단계에서 발견하고 보완한 내용이다. 당시 운영 장애를 해결한 경험이나 실제 침해 사고로 주장하지 않는다. 구현 과정에는 AI 코딩 도구의 도움을 받았으며, 면접에서는 본인이 검토하고 이해한 범위를 설명한다.

## 문제와 판단

기존 `backend/routers/auth.py`는 JWT_SECRET이 없으면 공개된 기본 문자열로 토큰을 서명했다. 일반 API 인증은 서명만 확인해 refresh token도 통과시켰다. `iss`를 발급하면서 검증할 발급자를 지정하지 않았고, 만료 정보가 없는 토큰을 명시적으로 거부하지 않았다.

서명된 데이터라도 사용 목적과 필수 조건을 검증해야 한다. 공통 `_decode_token`에서 발급자 `whai`, 필수 `exp/iat/iss/sub`, 비어 있지 않은 사용자 식별자, access/refresh 용도를 확인한다. 일반 API와 갱신 API가 동일한 검증 정책을 사용한다.

키가 없거나 공백을 제외한 UTF-8 길이가 32바이트 미만이면 인증 모듈을 불러올 때 실패한다. 길이 검사는 무작위성을 증명하지 않으므로, 운영자는 아래처럼 암호학적 난수로 키를 생성해야 한다. 테스트는 실행마다 임시 키를 생성한다.

## 적용과 호환성

1. `python -c 'import secrets; print(secrets.token_urlsafe(32))'`로 키를 생성해 비공개 환경 설정의 `JWT_SECRET`에 저장한다. 출력값을 코드·문서·PR에 붙이지 않는다.
2. 모든 API 인스턴스가 같은 키를 사용하도록 설정한다. 키를 바꾸면 기존 access/refresh token 모두 무효화된다.
3. 기존 access token에는 `type`이 없으므로 적용 후 재로그인이 필요하다. 기존 refresh token은 키가 같고 필수 정보가 유효하면 새 access token을 받을 수 있다.
4. `.env.example`의 Airflow JWT 예시 키도 비워 두었다. Airflow를 구동한다면 API와 별도로 키를 생성해야 한다.

실제 서버 배포나 운영 키 교체는 수행하지 않았다.

## 재현 가능한 검증

```bash
pytest -q test/backend test/src/llm_utils test/script/test_portfolio_demo.py
```

로컬 검증: 86 passed. 이 명령을 GitHub CI에도 연결했다. 인증 테스트는 ASGI HTTP 요청으로 정상 access/refresh 왕복, 토큰 용도 교환, 필수 정보 누락, 만료, 다른 발급자, 빈 사용자 식별자, 다른 서명 키, 손상된 토큰을 검증한다. DB와 외부 API는 사용하지 않는다. 테스트 통과는 전체 서비스 보안 감사 결과를 의미하지 않는다.

JWT 라이브러리의 `issuer`와 `require_*` 옵션 동작은 [python-jose 구현](https://github.com/mpdavis/python-jose/blob/master/jose/jwt.py)을 참고했다.

## CORS 허용 목록

`CORS_ALLOWED_ORIGINS`에 프론트엔드의 origin을 쉼표로 구분해 지정한다. 예: `http://localhost:3000,https://app.example.com`. 끝의 슬래시나 경로는 넣지 않는다. 미설정 시 교차 출처를 허용하지 않으며, 동일 출처 요청에는 CORS 설정이 필요하지 않다. `.env.example`에는 로컬 개발용 주소만 제시한다.

전체 출처를 허용하던 설정을 제거하고, 인증 정보가 포함된 요청을 명시된 출처에만 허용한다. 메서드와 요청 헤더도 명시한다. 프리플라이트 OPTIONS와 실제 GET 응답으로 허용 출처, 유사 도메인, 다른 scheme/port, null 출처를 검증했다. 잘못된 설정은 시작 시 거부한다. `pytest -q test/backend` 결과: 44 passed.

CORS는 브라우저의 응답 접근 정책이다. 비브라우저 요청 차단이나 인증을 대신하지 않으며, 허용되지 않은 단순 요청도 서버에 도달할 수 있다. 서버의 JWT 인증은 계속 필요하다. 운영 프론트엔드 주소는 배포 환경에서 직접 지정해야 한다.

## 남은 범위

refresh token 회전·폐기 저장소, 계정 삭제/비밀번호 변경 후 기존 토큰 폐기, 배포 SHA 고정과 상태 점검 실패 전파는 별도 개선 대상이다. 키를 소스에서 제거했다고 이미 배포된 키가 교체되는 것은 아니다.

면접 설명의 핵심: “어떤 입력을 신뢰했는가 → 왜 충분하지 않았는가 → 공통 검증 경계를 어떻게 바꿨는가 → 어떤 반례로 확인했는가 → 기존 사용자에게 어떤 영향이 있는가.”
