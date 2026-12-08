#!/usr/bin/env bash
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ENGINE="${TESISMCP_CONTAINER_ENGINE:-docker}"
OUTPUT="${1:-$ROOT/docs/02_arquitectura_y_sistema/datos_brutos_ensayo_busqueda_semantica_2026-11-11.json}"
PDF="$ROOT/docs/antecedentes_descargados/INT1_ARIA_Multi_LLM_Framework_2025.pdf"
TMP="$(mktemp -d /tmp/tesismcp-semantic.XXXXXX)"
SUFFIX="$(date -u +%Y%m%d%H%M%S)-$$"
NETWORK="tesismcp-semantic-net-$SUFFIX"
PG="tesismcp-semantic-pg-$SUFFIX"
MODEL_VOLUME="tesismcp-semantic-model-$SUFFIX"
BASE_IMAGE="tesismcp-semantic-base:$SUFFIX"
IMAGE_MODEL="tesismcp-semantic-embedded:$SUFFIX"
MEDIA="$TMP/media"
mkdir -p "$MEDIA"
chmod 0777 "$MEDIA"

cleanup() {
  status=$?
  "$ENGINE" rm -f "$PG" >/dev/null 2>&1 || true
  "$ENGINE" volume rm "$MODEL_VOLUME" >/dev/null 2>&1 || true
  "$ENGINE" network rm "$NETWORK" >/dev/null 2>&1 || true
  if [[ "$status" != 0 ]]; then
    failure_dir="/tmp/tesismcp-semantic-failure-$SUFFIX"
    mkdir -p "$failure_dir"
    find "$TMP" -maxdepth 1 -type f ! -name pages.json -exec cp {} "$failure_dir" \;
    printf 'Logs de fallo preservados en %s\n' "$failure_dir" >&2
  fi
  if "$ENGINE" image inspect "$BASE_IMAGE" >/dev/null 2>&1 && [[ -d "$MEDIA" ]]; then
    "$ENGINE" run --rm --user 0:0 --network none --volume "$MEDIA:/cleanup" \
      "$BASE_IMAGE" sh -c 'chmod -R a+rwX /cleanup && rm -rf /cleanup/*' >/dev/null 2>&1 || true
  fi
  rm -rf "$TMP"
  exit "$status"
}
trap cleanup EXIT

if [[ ! -f "$PDF" ]]; then
  printf 'No existe la muestra PDF local: %s\n' "$PDF" >&2
  exit 2
fi
if [[ -e "$OUTPUT" ]]; then
  printf 'El archivo de salida ya existe; no se sobrescribe: %s\n' "$OUTPUT" >&2
  exit 2
fi
command -v "$ENGINE" >/dev/null
command -v pdfinfo >/dev/null
command -v pdftotext >/dev/null
command -v python3 >/dev/null
command -v /usr/bin/time >/dev/null

python3 - "$PDF" "$TMP/pages.json" "$ROOT" <<'PY'
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

pdf = Path(sys.argv[1])
root = Path(sys.argv[3])
info = subprocess.run(["pdfinfo", str(pdf)], check=True, capture_output=True, text=True).stdout
match = re.search(r"^Pages:\s+(\d+)\s*$", info, re.MULTILINE)
if not match:
    raise SystemExit("pdfinfo no informó el conteo físico")
count = int(match.group(1))
text = subprocess.run(["pdftotext", "-layout", str(pdf), "-"], check=True, capture_output=True, text=True).stdout
pages = text.split("\f")
while len(pages) > count and not pages[-1].strip():
    pages.pop()
if len(pages) != count:
    raise SystemExit(f"pdftotext devolvió {len(pages)} páginas; pdfinfo verificó {count}")
raw = pdf.read_bytes()
Path(sys.argv[2]).write_text(json.dumps({
    "pdf_sha256": hashlib.sha256(raw).hexdigest(),
    "pdf_bytes": len(raw),
    "repository_path": str(pdf.relative_to(root)),
    "pdf_filename": pdf.name,
    "physical_pages": count,
    "pages": pages,
}, ensure_ascii=False), encoding="utf-8")
print(json.dumps({"pdf_bytes": len(raw), "pdf_sha256": hashlib.sha256(raw).hexdigest(),
                  "physical_pages_pdfinfo": count,
                  "pages_with_text": sum(bool(page.strip()) for page in pages)}))
PY

if ! "$ENGINE" image inspect pgvector/pgvector:pg16 >/dev/null 2>&1; then
  "$ENGINE" pull pgvector/pgvector:pg16
fi

/usr/bin/time -f '%e' -o "$TMP/build-base-seconds" \
  "$ENGINE" build --file "$ROOT/Dockerfile.api" \
    --build-arg TESISMCP_INCLUIR_MODELO_EN_IMAGEN=0 \
    --tag "$BASE_IMAGE" "$ROOT" >"$TMP/build-base.log" 2>&1
/usr/bin/time -f '%e' -o "$TMP/build-embedded-seconds" \
  "$ENGINE" build --file "$ROOT/Dockerfile.api" \
    --build-arg TESISMCP_INCLUIR_MODELO_EN_IMAGEN=1 \
    --tag "$IMAGE_MODEL" "$ROOT" >"$TMP/build-embedded.log" 2>&1

BASE_IMAGE_BYTES="$("$ENGINE" image inspect --format '{{.Size}}' "$BASE_IMAGE")"
EMBEDDED_IMAGE_BYTES="$("$ENGINE" image inspect --format '{{.Size}}' "$IMAGE_MODEL")"
MODEL_BYTES="$(python3 -c 'import json,sys; x=json.load(open(sys.argv[1])); print(sum(i["size"] for i in x["files"]))' "$ROOT/backend/thesis/integraciones/modelo_embeddings.lock.json")"

"$ENGINE" volume create "$MODEL_VOLUME" >/dev/null
/usr/bin/time -f '%e' -o "$TMP/preparation-volume-seconds" \
  "$ENGINE" run --rm --volume "$MODEL_VOLUME:/app/var/models" \
    --env HF_HOME=/tmp/tesismcp-huggingface --env HF_HUB_DISABLE_TELEMETRY=1 \
    "$BASE_IMAGE" python scripts/preparar_modelo_embeddings.py \
      --output-dir /app/var/models/fastembed/pinned >"$TMP/preparation-volume.json" 2>"$TMP/preparation-volume.log"
"$ENGINE" run --rm --network none --volume "$MODEL_VOLUME:/app/var/models:ro" \
  "$BASE_IMAGE" du -sb /app/var/models/fastembed/pinned >"$TMP/prepared-volume-bytes"

"$ENGINE" network create --internal "$NETWORK" >/dev/null
"$ENGINE" run --detach --rm --name "$PG" --network "$NETWORK" --network-alias pg \
  --tmpfs /var/lib/postgresql/data:rw,nosuid,nodev,size=1g \
  --env POSTGRES_DB=tesismcp_semantic_seed --env POSTGRES_USER=tesismcp \
  --env POSTGRES_PASSWORD=semantic_bench_only pgvector/pgvector:pg16 >/dev/null

ready=0
for _ in $(seq 1 120); do
  if "$ENGINE" exec "$PG" pg_isready -U tesismcp -d tesismcp_semantic_seed >/dev/null 2>&1; then
    ready=1
    break
  fi
  sleep 1
done
if [[ "$ready" != 1 ]]; then
  printf 'PostgreSQL temporal no quedó listo\n' >&2
  exit 3
fi

COMMON_ENV=(
  --env DJANGO_DEBUG=1
  --env DJANGO_SECRET_KEY=semantic-benchmark-only
  --env DATABASE_URL=postgresql://tesismcp:semantic_bench_only@pg:5432/tesismcp_semantic_seed
  --env HF_HUB_OFFLINE=1
  --env HF_HUB_DISABLE_TELEMETRY=1
  --env HF_HOME=/tmp/tesismcp-offline-hf-home
  --env PYTHONDONTWRITEBYTECODE=1
  --volume "$MEDIA:/app/var/media"
  --volume "$ROOT/scripts/ensayo_busqueda_semantica.py:/app/scripts/ensayo_busqueda_semantica.py:ro"
)
"$ENGINE" run --rm --network "$NETWORK" "${COMMON_ENV[@]}" \
  "$BASE_IMAGE" python backend/manage.py migrate --noinput >"$TMP/migrate.log" 2>&1
"$ENGINE" run --rm --network "$NETWORK" "${COMMON_ENV[@]}" \
  --volume "$PDF:/bench/source.pdf:ro" --volume "$TMP/pages.json:/bench/pages.json:ro" \
  "$BASE_IMAGE" python scripts/ensayo_busqueda_semantica.py seed \
    --pdf /bench/source.pdf --pages-json /bench/pages.json --synthetic-per-project 128 \
    >"$TMP/state.json" 2>"$TMP/seed.log"

"$ENGINE" exec "$PG" createdb -U tesismcp -T tesismcp_semantic_seed tesismcp_semantic_image
"$ENGINE" exec "$PG" createdb -U tesismcp -T tesismcp_semantic_seed tesismcp_semantic_volume

IMAGE_ENV=(
  --env DATABASE_URL=postgresql://tesismcp:semantic_bench_only@pg:5432/tesismcp_semantic_image
  --env DJANGO_DEBUG=1 --env DJANGO_SECRET_KEY=semantic-benchmark-only --env HF_HUB_OFFLINE=1
  --env HF_HUB_DISABLE_TELEMETRY=1 --env HF_HOME=/tmp/tesismcp-offline-hf-home
  --env TESISMCP_FASTEMBED_MODEL_PATH=/opt/tesismcp/models/fastembed/pinned
  --volume "$MEDIA:/app/var/media"
  --volume "$TMP/state.json:/bench/state.json:ro"
  --volume "$ROOT/scripts/ensayo_busqueda_semantica.py:/app/scripts/ensayo_busqueda_semantica.py:ro"
)
/usr/bin/time -f '%e' -o "$TMP/image-run-wall-seconds" \
  "$ENGINE" run --rm --network "$NETWORK" "${IMAGE_ENV[@]}" "$IMAGE_MODEL" \
    python scripts/ensayo_busqueda_semantica.py run --state /bench/state.json \
      --variant image --query-repetitions 5 \
    >"$TMP/image-run.json" 2>"$TMP/image-run.log"

VOLUME_ENV=(
  --env DATABASE_URL=postgresql://tesismcp:semantic_bench_only@pg:5432/tesismcp_semantic_volume
  --env DJANGO_DEBUG=1 --env DJANGO_SECRET_KEY=semantic-benchmark-only --env HF_HUB_OFFLINE=1
  --env HF_HUB_DISABLE_TELEMETRY=1 --env HF_HOME=/tmp/tesismcp-offline-hf-home
  --env TESISMCP_FASTEMBED_MODEL_PATH=/app/var/models/fastembed/pinned
  --volume "$MEDIA:/app/var/media"
  --volume "$MODEL_VOLUME:/app/var/models:ro"
  --volume "$TMP/state.json:/bench/state.json:ro"
  --volume "$ROOT/scripts/ensayo_busqueda_semantica.py:/app/scripts/ensayo_busqueda_semantica.py:ro"
)
/usr/bin/time -f '%e' -o "$TMP/volume-run-wall-seconds" \
  "$ENGINE" run --rm --network "$NETWORK" "${VOLUME_ENV[@]}" "$BASE_IMAGE" \
    python scripts/ensayo_busqueda_semantica.py run --state /bench/state.json \
      --variant prepared-volume --query-repetitions 5 \
    >"$TMP/volume-run.json" 2>"$TMP/volume-run.log"

"$ENGINE" exec "$PG" pg_dump -U tesismcp --format=custom \
  --file=/tmp/tesismcp_semantic_index.dump tesismcp_semantic_image
"$ENGINE" exec "$PG" createdb -U tesismcp tesismcp_semantic_restore
"$ENGINE" exec "$PG" pg_restore -U tesismcp --exit-on-error --no-owner \
  --dbname=tesismcp_semantic_restore /tmp/tesismcp_semantic_index.dump

RESTORE_ENV=(
  --env DATABASE_URL=postgresql://tesismcp:semantic_bench_only@pg:5432/tesismcp_semantic_restore
  --env DJANGO_DEBUG=1 --env DJANGO_SECRET_KEY=semantic-benchmark-only --env HF_HUB_OFFLINE=1
  --env HF_HUB_DISABLE_TELEMETRY=1 --env HF_HOME=/tmp/tesismcp-offline-hf-home
  --env TESISMCP_FASTEMBED_MODEL_PATH=/opt/tesismcp/models/fastembed/pinned
  --volume "$MEDIA:/app/var/media"
  --volume "$TMP/state.json:/bench/state.json:ro"
  --volume "$ROOT/scripts/ensayo_busqueda_semantica.py:/app/scripts/ensayo_busqueda_semantica.py:ro"
)
/usr/bin/time -f '%e' -o "$TMP/restore-query-wall-seconds" \
  "$ENGINE" run --rm --network "$NETWORK" "${RESTORE_ENV[@]}" "$IMAGE_MODEL" \
    python scripts/ensayo_busqueda_semantica.py restore --state /bench/state.json \
    >"$TMP/restore-query.json" 2>"$TMP/restore-query.log"

mkdir -p "$(dirname "$OUTPUT")"
python3 - "$TMP" "$OUTPUT" "$BASE_IMAGE_BYTES" "$EMBEDDED_IMAGE_BYTES" "$MODEL_BYTES" \
  "$ROOT/backend/thesis/integraciones/modelo_embeddings.lock.json" \
  "$TMP/build-base-seconds" "$TMP/build-embedded-seconds" "$TMP/preparation-volume-seconds" \
  "$TMP/image-run-wall-seconds" "$TMP/volume-run-wall-seconds" "$TMP/restore-query-wall-seconds" \
  "$TMP/prepared-volume-bytes" <<'PY'
import json
import sys
from datetime import datetime, timezone
from pathlib import Path

tmp = Path(sys.argv[1])
output = Path(sys.argv[2])
lock = json.loads(Path(sys.argv[6]).read_text(encoding="utf-8"))
read = lambda name: json.loads((tmp / name).read_text(encoding="utf-8"))
seconds = lambda name: float(Path(name).read_text(encoding="utf-8").strip())
document = {
    "generated_at_utc": datetime.now(timezone.utc).isoformat(),
    "local_only": True,
    "cloud_deployment_tested": False,
    "runtime_network": "isolated Docker internal network; app containers cannot reach external network",
    "runtime_downloads_allowed": False,
    "database": {
        "engine_image": "pgvector/pgvector:pg16",
        "temporary": True,
        "storage": "container tmpfs, no host port published",
        "active_database_used": False,
    },
    "sample": {
        "actual_pdf": read("state.json")["pdf"],
        "provenance": "one real local repository PDF; 512 deterministic synthetic passages (128 in each of 4 projects); no query corpus is a relevance gold set",
        "synthetic_passages": 512,
        "projects": 4,
        "query_repetitions_per_project_and_variant": 5,
    },
    "model_lock": lock,
    "model_artifact_bytes": int(sys.argv[5]),
    "prepared_volume_bytes_including_manifest": int(Path(sys.argv[13]).read_text().split()[0]),
    "images": {
        "base_without_model_bytes": int(sys.argv[3]),
        "image_with_model_bytes": int(sys.argv[4]),
        "base_build_seconds": seconds(sys.argv[7]),
        "model_image_build_seconds": seconds(sys.argv[8]),
        "prepared_volume_download_and_verify_seconds": seconds(sys.argv[9]),
    },
    "image_variant": {
        "run_wall_seconds": seconds(sys.argv[10]),
        "metrics": read("image-run.json"),
    },
    "prepared_volume_variant": {
        "run_wall_seconds": seconds(sys.argv[11]),
        "metrics": read("volume-run.json"),
    },
    "restored_index": {
        "run_wall_seconds": seconds(sys.argv[12]),
        "metrics": read("restore-query.json"),
        "backup_restore": "pg_dump -Fc then pg_restore into a second disposable database",
    },
}
output.parent.mkdir(parents=True, exist_ok=True)
with output.open("x", encoding="utf-8") as stream:
    json.dump(document, stream, ensure_ascii=False, indent=2)
    stream.write("\n")
print(json.dumps({"output": str(output), "image_bytes": document["images"],
                  "pdf_pages": document["sample"]["actual_pdf"]["physical_pages"],
                  "synthetic_passages": 512}))
PY

printf 'Ensayo semántico local terminado. Resultado bruto: %s\n' "$OUTPUT"
