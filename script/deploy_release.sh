#!/usr/bin/env bash
set -euo pipefail

: "${DEPLOY_ROOT:?Set PORTFOLIO_DEPLOY_DIR to a dedicated checkout}"
: "${RELEASE_SHA:?Missing release SHA}"
: "${EXPECTED_REPOSITORY:?Missing repository}"
: "${REGISTRY:?Missing ECR registry}"
: "${COMPONENTS:?Missing components}"
[[ "$RELEASE_SHA" =~ ^[0-9a-f]{40}$ ]] || { echo "Invalid release SHA" >&2; exit 1; }
[[ "$DEPLOY_ROOT" = /* && "$DEPLOY_ROOT" != "/" ]] || exit 1
case "$COMPONENTS" in
  app) targets=(backend frontend) ;;
  all) targets=(backend frontend airflow) ;;
  backend|frontend|airflow) targets=("$COMPONENTS") ;;
  *) echo "Invalid components" >&2; exit 1 ;;
esac

cd "$DEPLOY_ROOT"
remote=$(git remote get-url origin)
case "$remote" in
  "https://github.com/$EXPECTED_REPOSITORY"|"https://github.com/$EXPECTED_REPOSITORY.git"|"git@github.com:$EXPECTED_REPOSITORY.git") ;;
  *) echo "Deployment checkout belongs to a different repository" >&2; exit 1 ;;
esac
[[ -z "$(git status --porcelain --untracked-files=no)" ]] || {
  echo "Deployment checkout has tracked modifications; refusing to overwrite" >&2
  exit 1
}
[[ -f .env ]] || { echo "Missing deployment .env" >&2; exit 1; }
git fetch origin "$RELEASE_SHA"
git checkout --detach "$RELEASE_SHA"
[[ "$(git rev-parse HEAD)" = "$RELEASE_SHA" ]] || exit 1

export BACKEND_IMAGE="$REGISTRY/whai-backend:$RELEASE_SHA"
export FRONTEND_IMAGE="$REGISTRY/whai-frontend:$RELEASE_SHA"
export AIRFLOW_IMAGE="$REGISTRY/whai-airflow:$RELEASE_SHA"

# Validate/pull every selected component before replacing any service.
# Quiet config validation must not print interpolated secrets.
for component in "${targets[@]}"; do
  (
    cd "$component"
    docker compose config --quiet
    docker compose pull
  )
done
for component in "${targets[@]}"; do
  (
    cd "$component"
    docker compose up -d --no-build --pull never --wait --wait-timeout 180
  )
done

# Compose checks container health; HTTP probes check published ports.
for component in "${targets[@]}"; do
  case "$component" in
    backend) url=http://localhost:8000/health ;;
    frontend) url=http://localhost:80 ;;
    airflow) url=http://localhost:8081/api/v2/version ;;
  esac
  curl --fail --silent --show-error --output /dev/null --connect-timeout 5 \
    --max-time 10 --retry 5 --retry-delay 2 --retry-connrefused "$url"
done
echo "Verified selected components for release $RELEASE_SHA"
