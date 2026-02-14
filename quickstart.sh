#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "$0")" && pwd)"
ENV_FILE="$ROOT_DIR/.env"

has_placeholder() {
  local file="$1"
  grep -Eq '^(MS_CLIENT_ID=your-client-id|MS_CLIENT_SECRET=your-client-secret|ADMIN_PASSWORD=change-me|APP_SECRET_KEY=change-this-secret)$' "$file"
}

create_env_interactive() {
  echo "[WineSnap] .env를 생성합니다. Enter를 누르면 기본값을 사용합니다."

  read -rp "APP_BASE_URL [http://localhost:8000]: " app_base_url
  app_base_url="${app_base_url:-http://localhost:8000}"

  read -rsp "ADMIN_PASSWORD [필수]: " admin_password
  echo
  if [[ -z "$admin_password" ]]; then
    echo "ADMIN_PASSWORD는 비워둘 수 없습니다."
    exit 1
  fi

  read -rp "MS_TENANT_ID [common]: " ms_tenant_id
  ms_tenant_id="${ms_tenant_id:-common}"

  read -rp "MS_CLIENT_ID [필수]: " ms_client_id
  if [[ -z "$ms_client_id" ]]; then
    echo "MS_CLIENT_ID는 비워둘 수 없습니다."
    exit 1
  fi

  read -rsp "MS_CLIENT_SECRET [필수]: " ms_client_secret
  echo
  if [[ -z "$ms_client_secret" ]]; then
    echo "MS_CLIENT_SECRET는 비워둘 수 없습니다."
    exit 1
  fi

  app_secret_key="$(LC_ALL=C tr -dc 'A-Za-z0-9' </dev/urandom | head -c 48 || true)"
  if [[ -z "$app_secret_key" ]]; then
    app_secret_key="change-this-secret-manually"
  fi

  cat > "$ENV_FILE" <<EOV
APP_HOST=0.0.0.0
APP_PORT=8000
APP_BASE_URL=${app_base_url}
APP_SECRET_KEY=${app_secret_key}
ADMIN_PASSWORD=${admin_password}

# Microsoft Entra App Registration
MS_TENANT_ID=${ms_tenant_id}
MS_CLIENT_ID=${ms_client_id}
MS_CLIENT_SECRET=${ms_client_secret}
MS_REDIRECT_PATH=/auth/microsoft/callback

# Persistent files
TOKEN_CACHE_FILE=/app/data/token_cache.bin
DATABASE_FILE=/app/data/winesnap.db
EOV

  echo "[WineSnap] .env 생성 완료: $ENV_FILE"
}

start_local_python() {
  if ! command -v python3 >/dev/null 2>&1; then
    echo "python3가 설치되어 있지 않습니다. Python 3.10+ 설치 후 다시 실행하세요."
    exit 1
  fi

  echo "[WineSnap] Docker를 찾지 못해 로컬 Python 모드로 실행합니다..."
  cd "$ROOT_DIR"

  if [[ ! -d .venv ]]; then
    python3 -m venv .venv
  fi

  # shellcheck disable=SC1091
  source .venv/bin/activate
  python3 -m pip install --upgrade pip >/dev/null
  python3 -m pip install -r requirements.txt

  if [[ -f "$ENV_FILE" ]]; then
    set -a
    # shellcheck disable=SC1090
    source "$ENV_FILE"
    set +a
  fi

  # Docker 전용 경로가 들어있으면 로컬 실행 경로로 자동 보정
  if [[ "${DATABASE_FILE:-}" == /app/* ]]; then
    export DATABASE_FILE="$ROOT_DIR/data/winesnap.db"
  fi
  if [[ "${TOKEN_CACHE_FILE:-}" == /app/* ]]; then
    export TOKEN_CACHE_FILE="$ROOT_DIR/data/token_cache.bin"
  fi
  mkdir -p "$ROOT_DIR/data"

  local host="${APP_HOST:-0.0.0.0}"
  local port="${APP_PORT:-8000}"
  echo "[WineSnap] 로컬 서버 시작: http://localhost:${port}/login"
  exec python3 -m uvicorn app.main:app --host "$host" --port "$port"
}

start_docker_or_local() {
  if command -v docker >/dev/null 2>&1 && docker compose version >/dev/null 2>&1; then
    echo "[WineSnap] Docker 모드로 빌드/실행합니다..."
    cd "$ROOT_DIR"
    exec docker compose up --build
  fi

  start_local_python
}

if [[ ! -f "$ENV_FILE" ]]; then
  create_env_interactive
elif has_placeholder "$ENV_FILE"; then
  echo "[WineSnap] .env에 기본 placeholder 값이 남아 있습니다."
  read -rp "지금 .env를 다시 생성할까요? [Y/n]: " answer
  answer="${answer:-Y}"
  if [[ "$answer" =~ ^[Yy]$ ]]; then
    create_env_interactive
  else
    echo "먼저 .env 값을 수정한 뒤 다시 실행하세요."
    exit 1
  fi
fi

echo "[WineSnap] 실행 후 접속: http://localhost:8000/login"
start_docker_or_local
