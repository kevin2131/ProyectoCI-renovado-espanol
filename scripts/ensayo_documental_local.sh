#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PG_PORT="${TESISMCP_BENCH_PG_PORT:-55444}"
RUN_SUFFIX="$$"
PG_CONTAINER="tesismcp-documental-pg-${RUN_SUFFIX}"
GROBID_CONTAINER="tesismcp-documental-grobid-${RUN_SUFFIX}"
CONTAINER_CLI="${TESISMCP_CONTAINER_CLI:-docker}"
RUN_DIR="$(mktemp -d /tmp/tesismcp-documental.XXXXXX)"
PG_STARTED=0

cleanup() {
  "$CONTAINER_CLI" stop "$GROBID_CONTAINER" >/dev/null 2>&1 || true
  if [[ "$PG_STARTED" == "1" ]]; then
    "$CONTAINER_CLI" stop "$PG_CONTAINER" >/dev/null 2>&1 || true
  fi
  rm -rf "$RUN_DIR"
}
trap cleanup EXIT

cd "$ROOT_DIR"
if [[ "$CONTAINER_CLI" == "podman" ]]; then
  "$CONTAINER_CLI" image exists docker.io/pgvector/pgvector:pg16 || {
    echo "Falta la imagen local pgvector/pgvector:pg16; el ensayo no descarga imágenes." >&2
    exit 2
  }
else
  "$CONTAINER_CLI" image inspect docker.io/pgvector/pgvector:pg16 >/dev/null 2>&1 || {
    echo "Falta la imagen local pgvector/pgvector:pg16; el ensayo no descarga imágenes." >&2
    exit 2
  }
fi

export TESISMCP_CONTAINER_CLI="$CONTAINER_CLI"

"$CONTAINER_CLI" run --detach --rm --name "$PG_CONTAINER" \
  --publish "127.0.0.1:${PG_PORT}:5432" \
  --tmpfs /var/lib/postgresql/data:rw,size=1g \
  --env POSTGRES_DB=tesismcp_documental \
  --env POSTGRES_USER=tesismcp \
  --env POSTGRES_PASSWORD=tesismcp_bench_only \
  docker.io/pgvector/pgvector:pg16 >/dev/null
PG_STARTED=1

for _attempt in $(seq 1 60); do
  if "$CONTAINER_CLI" exec "$PG_CONTAINER" pg_isready -U tesismcp -d tesismcp_documental >/dev/null 2>&1; then
    break
  fi
  sleep 1
done
"$CONTAINER_CLI" exec "$PG_CONTAINER" pg_isready -U tesismcp -d tesismcp_documental

DATABASE_URL="postgresql://tesismcp:tesismcp_bench_only@127.0.0.1:${PG_PORT}/tesismcp_documental"
export DATABASE_URL
export DJANGO_DEBUG=1
export TESISMCP_BENCH_PG_PORT="$PG_PORT"
export TESISMCP_GROBID_CONTAINER="$GROBID_CONTAINER"
export TESISMCP_GROBID_IMAGE=docker.io/grobid/grobid:0.9.1-crf
export TESISMCP_GROBID_URL=http://127.0.0.1:8071
export TESISMCP_GROBID_JAVA_OPTS="-Xms256m -Xmx1024m -XX:ActiveProcessorCount=2"
export TESISMCP_OCR_LANGUAGES=eng
export HF_HUB_OFFLINE=1
export TMPDIR="$RUN_DIR/tmp"
mkdir -p "$TMPDIR"

.venv/bin/python backend/manage.py migrate --noinput
.venv/bin/python scripts/ensayo_documental.py \
  --workdir "$RUN_DIR" \
  --raw-output "${TESISMCP_BENCH_RAW_OUTPUT:-docs/02_arquitectura_y_sistema/datos_brutos_ensayo_documental_2026-11-10.json}"
