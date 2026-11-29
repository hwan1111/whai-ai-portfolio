# Portfolio Edition 배포 제어 개선

이 변경은 배포 코드와 실패 처리의 검증이다. 실제 AWS 자원 생성, 서버 배포, 운영 키 교체, 무중단 배포 검증을 수행하지 않았다.

## 발견한 문제

이전 workflow는 SHA 태그 이미지를 빌드했지만 EC2에서는 latest를 내려받고 main의 최신 코드를 사용했다. 그 사이 main이나 latest가 바뀌면 빌드와 배포가 달라질 수 있었다. Airflow Compose는 또 다른 고정 이미지를 사용했다. HTTP 점검의 실패는 무시했고, 컨테이너를 강제 삭제한 뒤 시작했다.

## 바뀐 동작

- main의 수동 dispatch와 확인 입력이 있어야 시작된다. 자동 push 배포는 없다.
- 하나의 workflow 실행 SHA를 소스 checkout, 이미지 태그, Compose 환경 변수에 사용한다.
- 배포를 직렬화하고 진행 중인 배포를 새 실행이 취소하지 않는다.
- 전용 portfolio-ec2 runner와 PORTFOLIO_DEPLOY_DIR을 사용한다. 대상 checkout의 origin이 현재 GitHub 저장소인지, 추적 파일이 깨끗한지 확인한다. 팀 저장소 origin이면 거부한다.
- 모든 선택된 Compose 설정을 검사하고 이미지를 먼저 내려받는다. 강제 컨테이너 삭제와 hard reset은 제거했다.
- Compose up의 --wait/--wait-timeout으로 상태를 기다린 뒤 선택된 서비스의 HTTP 포트만 확인한다. Git·설정 해석·이미지 pull·기동·HTTP 검사 중 하나라도 실패하면 성공 메시지를 내지 않고 실패 코드로 끝난다.
- 기존 script/deploy.sh도 동일한 제어 스크립트를 호출한다.

Compose의 --wait는 서비스의 running/healthy 상태를 기다린다. healthcheck가 없는 서비스는 running 상태만 확인한다. [Docker Compose 공식 문서](https://docs.docker.com/reference/cli/docker/compose/up/)를 기준으로 사용했다. 현재 API /health는 프로세스 생존 확인이며 DB·LLM 준비 상태를 검증하지 않는다.

## 실행 전 필요한 환경

전용 서버에 이 개인 저장소의 checkout, 비공개 .env, 인증서, 외부 Docker 네트워크 whai-network, 필요한 DB가 준비되어야 한다. 고정 컨테이너 이름과 포트를 공유하므로 팀 서비스가 구동 중인 서버에 설치하지 않는다. workflow의 runner 라벨만으로 서버 격리가 보장되는 것은 아니다.

GitHub에 portfolio-production environment와 PORTFOLIO_DEPLOY_DIR 변수, AWS_ROLE_TO_ASSUME 설정 및 필요한 ECR 접근 권한이 필요하다. environment 승인 규칙과 main 보호 규칙은 별도 설정이며 이번 코드 변경으로 자동 생성되지 않는다. 배포 전 선택한 SHA의 CI 성공을 확인해야 한다.

운영 환경에는 JWT_SECRET, CORS_ALLOWED_ORIGINS 등 앱 설정을 지정한다. Airflow는 독립적인 AIRFLOW__API_AUTH__JWT_SECRET과 선택한 SHA의 AIRFLOW_IMAGE가 필요하다. 자세한 인증 전환은 [인증 개선 문서](AUTH_HARDENING.md)를 참고한다.

SHA 태그가 덮어써지지 않도록 ECR tag immutability를 설정해야 한다. SHA 태그 자체는 digest 고정과 동일하지 않다. 재빌드 시 가변 의존성으로 바이너리가 달라질 가능성도 남아 있다.

## 검증

```bash
bash -n script/deploy.sh script/deploy_release.sh
pytest -q test/script/test_deploy_release.py
```

로컬 결과: 18 passed. Git·Docker·curl을 가짜 실행 파일로 대체하여 대상 선택, 동일 SHA 전달, pull-before-start 순서, 실패 전파, 팀 저장소 거부, 변경된 checkout 거부를 확인했다. 별도 테스트에서는 실제 Docker Compose CLI로 임시 합성 설정을 해석하여 backend/frontend/Airflow 이미지 변수가 동일 SHA로 반영됨을 확인했다. 이 검사는 컨테이너를 실행하거나 레지스트리에 접속하지 않는다. Compose CLI가 없는 환경에서는 이 설정 해석 테스트만 skip된다.

이 테스트를 CI에 추가했다. 통과해도 AWS 권한, 네트워크, 이미지 실행, DAG 실행 성공을 증명하지는 않는다.

## 알려진 미완료와 복구

현재 Airflow Dockerfile에는 mlflow가 설치되어 있지 않다. 과거 Compose의 고정 이미지 주석도 이 의존성 차이를 언급하고 있었다. workflow에 실제 빌드 이미지의 import 검사를 넣어 이 상태의 이미지가 배포로 넘어가지 않도록 했다. Airflow/all 배포는 이미지 의존성 보완 및 DAG 실행 검증 전까지 준비되지 않은 상태다. backend/frontend만 선택할 수 있다.

여러 컴포넌트의 교체는 원자적이지 않다. 뒤쪽 컴포넌트 실패 시 일부만 새 버전일 수 있다. 자동 rollback은 구현하지 않았다. 이전 성공 SHA와 ECR 이미지가 남아 있고 DB 스키마 호환성이 확인된 경우에 한해, 운영자가 동일 release 스크립트에 이전 RELEASE_SHA와 필요한 COMPONENTS를 지정하여 복구할 수 있다. DB migration은 이미지 되돌리기만으로 복구되지 않는다.

당시 운영 장애를 해결한 사례로 포장하지 않는다. 팀 프로젝트 이후 코드에서 배포 불일치와 실패 무시를 발견하고, 제어 흐름·검증·남은 운영 조건을 보완한 사례다.
