#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"
CONTAINER_CLI="${TESISMCP_CONTAINER_CLI:-docker}"
PG_PORT="${TESISMCP_CONCURRENCY_PG_PORT:-55447}"
PG_CONTAINER="tesismcp-biblio-concurrency-$$"
PG_STARTED=0
RUN_DIR="$(mktemp -d /tmp/tesismcp-biblio-concurrency.XXXXXX)"
cleanup() {
  if [[ "$PG_STARTED" == "1" ]]; then
    "$CONTAINER_CLI" stop "$PG_CONTAINER" >/dev/null 2>&1 || true
  fi
  rm -rf "$RUN_DIR"
}
trap cleanup EXIT

"$CONTAINER_CLI" run --detach --rm --name "$PG_CONTAINER" \
  --publish "127.0.0.1:${PG_PORT}:5432" --tmpfs /var/lib/postgresql/data:rw,size=1g \
  --env POSTGRES_DB=tesismcp_concurrency --env POSTGRES_USER=tesismcp \
  --env POSTGRES_PASSWORD=tesismcp_bench_only docker.io/pgvector/pgvector:pg16 >/dev/null
PG_STARTED=1
ready=""
for _attempt in $(seq 1 90); do
  ready=$("$CONTAINER_CLI" exec "$PG_CONTAINER" pg_isready -U tesismcp -d tesismcp_concurrency 2>&1 || true)
  if [[ "$ready" == *"accepting connections"* ]]; then
    break
  fi
  sleep 1
done
printf '%s\n' "$ready"
if [[ "$ready" != *"accepting connections"* ]]; then
  exit 2
fi

export DATABASE_URL="postgresql://tesismcp:tesismcp_bench_only@127.0.0.1:${PG_PORT}/tesismcp_concurrency"
export TESISMCP_CONTAINER_CLI="$CONTAINER_CLI"
"$ROOT_DIR/.venv/bin/python" scripts/ensayo_concurrencia_bibliografia.py \
  --output docs/02_arquitectura_y_sistema/datos_brutos_concurrencia_bibliografia_2026-11-12.json
