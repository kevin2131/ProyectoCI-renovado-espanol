#!/usr/bin/env bash
set -Eeuo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"
PYTHON="$ROOT_DIR/.venv/bin/python"
if [[ ! -x "$PYTHON" ]]; then PYTHON="$(command -v python3)"; fi
CONTAINER_CLI="${TESISMCP_CONTAINER_CLI:-docker}"
PG_IMAGE="${TESISMCP_PG_TEMP_IMAGE:-pgvector/pgvector:pg16}"
CONTAINER="tesismcp-docx-bench-$$"
RUN_DIR="$(mktemp -d /tmp/tesismcp-docx-bench.XXXXXX)"
PG_PORT="$(python3 -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1]); s.close()')"
RAW_OUTPUT="${TESISMCP_DOCX_RAW_OUTPUT:-$ROOT_DIR/docs/02_arquitectura_y_sistema/datos_brutos_ensayo_exportacion_docx_2026-11-15.jsonl}"

if [[ -e "$RAW_OUTPUT" ]]; then
  echo "El archivo de datos ya existe; define TESISMCP_DOCX_RAW_OUTPUT con una ruta nueva." >&2
  exit 2
fi

limpiar() {
  local estado=$?
  if [[ "$estado" != 0 ]]; then
    "$CONTAINER_CLI" logs "$CONTAINER" >&2 2>/dev/null || true
  fi
  "$CONTAINER_CLI" rm -f "$CONTAINER" >/dev/null 2>&1 || true
  rm -rf "$RUN_DIR"
}
trap limpiar EXIT INT TERM

mkdir -p "$RUN_DIR/tmp"
export TMPDIR="$RUN_DIR/tmp"
export DJANGO_DEBUG=1
# DATABASE_URL apunta siempre a un puerto loopback aleatorio del PostgreSQL efímero.
export DATABASE_URL="postgresql://tesismcp:docx_bench_only@127.0.0.1:${PG_PORT}/tesismcp_docx_bench"
export DJANGO_SECRET_KEY="local-only-docx-benchmark-key"
export TESISMCP_URL_APLICACION="http://127.0.0.1:8444"
export TESISMCP_EMAIL_HOST="mailpit"
export TESISMCP_EMAIL_FROM="TesisMCP <no-responder@localhost>"
export TESISMCP_EMAIL_USE_TLS=0
export TESISMCP_EMAIL_USE_SSL=0

if [[ "$CONTAINER_CLI" == "podman" ]]; then
  "$CONTAINER_CLI" image exists "$PG_IMAGE" || {
    echo "La imagen PostgreSQL temporal no está local; este ensayo no descarga imágenes." >&2
    exit 2
  }
else
  "$CONTAINER_CLI" image inspect "$PG_IMAGE" >/dev/null 2>&1 || {
    echo "La imagen PostgreSQL temporal no está local; este ensayo no descarga imágenes." >&2
    exit 2
  }
fi

"$PYTHON" - "$PG_IMAGE" "$CONTAINER_CLI" >"$RUN_DIR/environment.json" <<'PY'
import hashlib, json, os, platform, subprocess, sys
from datetime import datetime, timezone
from pathlib import Path
import django, docx, psycopg
image, cli = sys.argv[1:]
inspect = subprocess.run(
    [cli, "image", "inspect", image, "--format", "{{.Id}} {{.Size}}"],
    check=True, capture_output=True, text=True,
)
git_head = subprocess.run(["git", "rev-parse", "--short", "HEAD"], check=True, capture_output=True, text=True).stdout.strip()
git_dirty = bool(subprocess.run(["git", "status", "--porcelain"], check=True, capture_output=True, text=True).stdout)
root = Path.cwd()
def sha256(path):
    return hashlib.sha256((root / path).read_bytes()).hexdigest()
print(json.dumps({
    "record_type": "environment",
    "captured_at_utc": datetime.now(timezone.utc).isoformat(),
    "host_os": platform.platform(),
    "machine": platform.machine(),
    "processor": platform.processor(),
    "logical_cpu_count": os.cpu_count(),
    "git_head": git_head,
    "git_worktree_dirty": git_dirty,
    "benchmark_script_sha256": sha256("scripts/ensayo_exportacion_docx.py"),
    "runner_script_sha256": sha256("scripts/ensayo_exportacion_docx_local.sh"),
    "python": platform.python_version(),
    "django": django.get_version(),
    "python_docx": docx.__version__,
    "psycopg": psycopg.__version__,
    "postgres_image": image,
    "postgres_image_id_size": inspect.stdout.strip(),
}, ensure_ascii=False))
PY
cat "$RUN_DIR/environment.json" | tee "$RAW_OUTPUT"

"$CONTAINER_CLI" run --detach --rm --name "$CONTAINER" \
  --publish "127.0.0.1:${PG_PORT}:5432" \
  --pull=never \
  --tmpfs /var/lib/postgresql/data:rw,nosuid,nodev,size=1g \
  --env POSTGRES_DB=tesismcp_docx_bench \
  --env POSTGRES_USER=tesismcp \
  --env POSTGRES_PASSWORD=docx_bench_only \
  "$PG_IMAGE" >/dev/null

for _attempt in $(seq 1 120); do
  if "$CONTAINER_CLI" exec "$CONTAINER" psql -U tesismcp -d tesismcp_docx_bench -Atc "select 1" >/dev/null 2>&1; then
    break
  fi
  sleep 0.25
done
"$CONTAINER_CLI" exec "$CONTAINER" psql -U tesismcp -d tesismcp_docx_bench -Atc "select 1" >/dev/null
POSTGRES_VERSION="$("$CONTAINER_CLI" exec "$CONTAINER" psql -U tesismcp -d tesismcp_docx_bench -Atc 'select version()' | cut -d' ' -f1-2)"

INICIO_MIGRACION="$(date +%s%N)"
"$PYTHON" backend/manage.py migrate --noinput >"$RUN_DIR/migrate.log"
SEGUNDOS_MIGRACION="$(python3 - "$INICIO_MIGRACION" <<'PY'
import sys, time
print(round((time.time_ns() - int(sys.argv[1])) / 1e9, 3))
PY
)"
printf '{"record_type":"database","postgres_version":"%s","migration_seconds":%s}\n' \
  "$POSTGRES_VERSION" "$SEGUNDOS_MIGRACION" | tee -a "$RAW_OUTPUT"

"$PYTHON" scripts/ensayo_exportacion_docx.py seed >"$RUN_DIR/seed.json"
"$PYTHON" - "$RUN_DIR/seed.json" <<'PY' | tee -a "$RAW_OUTPUT"
import json, sys
print(json.dumps({"record_type": "seed", "data": json.load(open(sys.argv[1]))}, ensure_ascii=False))
PY

while read -r scenario project_id; do
  for mode in baseline select1_preflight; do
    "$PYTHON" scripts/medir_arbol_proceso.py \
      "$PYTHON" scripts/ensayo_exportacion_docx.py measure "$project_id" "$mode" \
      >"$RUN_DIR/sample.json"
    "$PYTHON" - "$scenario" "$RUN_DIR/sample.json" <<'PY' | tee -a "$RAW_OUTPUT"
import json, sys
scenario, path = sys.argv[1:]
sample = json.load(open(path))
measurement = json.loads(sample["stdout"])
measurement.update({
    "record_type": "measurement",
    "scenario": scenario,
    "process_group_wall_seconds": sample["wall_seconds"],
    "process_group_cpu_seconds_sampled": sample["process_group_cpu_seconds_sampled"],
    "process_group_rss_peak_kib_sampled": sample["process_group_rss_peak_kib_sampled"],
    "process_group_pss_peak_kib_sampled": sample["process_group_pss_peak_kib_sampled"],
    "process_group_metrics_scope": "proceso completo del ensayo, incluida la reapertura/verificación posterior",
    "generation_rss_scope": "ru_maxrss acumulado hasta finalizar exportar_borrador_docx, antes de reabrir el DOCX",
    "export_cpu_scope": "delta getrusage alrededor de exportar_borrador_docx",
    "tmp_peak_bytes_sampled": sample["tmp_peak_bytes_sampled"],
    "sample_interval_seconds": sample["interval_seconds"],
    "sampler_exit_code": sample["exit_code"],
})
print(json.dumps(measurement, ensure_ascii=False))
PY
    cat "$RUN_DIR/sample.json"
  done
done < <("$PYTHON" - "$RUN_DIR/seed.json" <<'PY'
import json, sys
for project in json.load(open(sys.argv[1]))["projects"]:
    print(project["scenario"], project["project_id"])
PY
)

DB_SIZE_BYTES="$("$CONTAINER_CLI" exec "$CONTAINER" psql -U tesismcp -d tesismcp_docx_bench -Atc "select pg_database_size('tesismcp_docx_bench')")"
TMP_FILES_BYTES="$(find "$TMPDIR" -type f -printf '%s\n' | awk '{s+=$1} END {print s+0}')"
printf '{"record_type":"resources","database_size_bytes":%s,"tmp_files_bytes_after_runs":%s}\n' \
  "$DB_SIZE_BYTES" "$TMP_FILES_BYTES" | tee -a "$RAW_OUTPUT"
echo "RAW_OUTPUT=$RAW_OUTPUT"
