#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
PG_CONTAINER="tesismcp-storage-pg-$$"
S3_CONTAINER="tesismcp-storage-s3-$$"
PG_PORT="${TESISMCP_S3_TEST_PG_PORT:-55439}"
S3_PORT="${TESISMCP_S3_TEST_PORT:-18333}"
DATABASE_NAME="tesismcp_s3_probe"
RESTORED_DATABASE_NAME="tesismcp_s3_probe_restored"
TEST_BUCKET="tesismcp-private-test"
TEMP_ROOT="$(mktemp -d /tmp/tesismcp-s3-probe.XXXXXX)"
STARTED_AT="${SECONDS}"
S3_CONFIG="${TEMP_ROOT}/s3.json"
DATABASE_DUMP="${TEMP_ROOT}/database.dump"
OBJECT_BUNDLE="${TEMP_ROOT}/objects.tar.gz"
FIXTURE_INFO="${TEMP_ROOT}/fixture.json"
DATABASE_URL="postgresql://tesismcp:tesismcp_probe@127.0.0.1:${PG_PORT}/${DATABASE_NAME}"
RESTORED_DATABASE_URL="postgresql://tesismcp:tesismcp_probe@127.0.0.1:${PG_PORT}/${RESTORED_DATABASE_NAME}"
S3_ENDPOINT="http://127.0.0.1:${S3_PORT}"
S3_ACCESS_KEY="$(.venv/bin/python -c 'import secrets; print(secrets.token_hex(12))')"
S3_SECRET_KEY="$(.venv/bin/python -c 'import secrets; print(secrets.token_hex(32))')"

cleanup() {
  status=$?
  if [ "${status}" -ne 0 ]; then
    podman logs "${S3_CONTAINER}" >&2 2>/dev/null || true
    podman logs "${PG_CONTAINER}" >&2 2>/dev/null || true
  fi
  podman rm --force "${S3_CONTAINER}" "${PG_CONTAINER}" >/dev/null 2>&1 || true
  rm -rf "${TEMP_ROOT}"
  return "${status}"
}
trap cleanup EXIT

command -v podman >/dev/null || { echo "Se requiere Podman" >&2; exit 2; }
test -x "${ROOT_DIR}/.venv/bin/python" || { echo "Falta .venv/bin/python" >&2; exit 2; }

cat >"${S3_CONFIG}" <<EOF
{"identities":[{"name":"tesismcp-local-test","credentials":[{"accessKey":"${S3_ACCESS_KEY}","secretKey":"${S3_SECRET_KEY}"}],"actions":["Admin","Read","Write","List","Tagging"]}]}
EOF
chmod 644 "${S3_CONFIG}"

podman run --detach --name "${PG_CONTAINER}" \
  --publish "127.0.0.1:${PG_PORT}:5432" \
  --tmpfs /var/lib/postgresql/data:rw,size=1536m \
  --env POSTGRES_DB="${DATABASE_NAME}" \
  --env POSTGRES_USER=tesismcp \
  --env POSTGRES_PASSWORD=tesismcp_probe \
  --env PGDATA=/var/lib/postgresql/data/pgdata \
  docker.io/pgvector/pgvector:pg16 >/dev/null

podman run --detach --name "${S3_CONTAINER}" \
  --publish "127.0.0.1:${S3_PORT}:8333" \
  --tmpfs /data:rw,size=1024m \
  --volume "${S3_CONFIG}:/tmp/s3.json:ro" \
  ghcr.io/chrislusf/seaweedfs:4.53 \
  server -dir=/data -ip=0.0.0.0 -master.volumeSizeLimitMB=128 \
  -volume.max=1 -filer -s3 -s3.port=8333 -s3.config=/tmp/s3.json \
  -s3.allowedOrigins=http://localhost:5173,http://127.0.0.1:5173 \
  -master.telemetry=false >/dev/null

for intento in $(seq 1 60); do
  if podman exec "${PG_CONTAINER}" pg_isready -U tesismcp -d "${DATABASE_NAME}" >/dev/null 2>&1; then break; fi
  sleep 1
done
podman exec "${PG_CONTAINER}" pg_isready -U tesismcp -d "${DATABASE_NAME}" >/dev/null

for intento in $(seq 1 60); do
  if curl --silent --output /dev/null --max-time 2 "${S3_ENDPOINT}/"; then break; fi
  estado_s3="$(podman inspect "${S3_CONTAINER}" --format '{{.State.Running}}' 2>/dev/null || true)"
  if [ "${estado_s3}" != "true" ]; then
    podman logs "${S3_CONTAINER}" >&2 2>/dev/null || true
    exit 1
  fi
  sleep 1
done
curl --silent --output /dev/null --max-time 2 "${S3_ENDPOINT}/" || {
  podman logs "${S3_CONTAINER}" >&2
  exit 1
}

export DJANGO_DEBUG=1
export DJANGO_SECRET_KEY=local-s3-probe-only
export DATABASE_URL
export TESISMCP_STORAGE_BACKEND=storages.backends.s3.S3Storage
export TESISMCP_S3_BUCKET="${TEST_BUCKET}"
export TESISMCP_S3_ENDPOINT_URL="${S3_ENDPOINT}"
export TESISMCP_S3_PUBLIC_ENDPOINT_URL="${S3_ENDPOINT}"
export TESISMCP_S3_REGION_NAME=us-east-1
export TESISMCP_S3_ACCESS_KEY="${S3_ACCESS_KEY}"
export TESISMCP_S3_SECRET_KEY="${S3_SECRET_KEY}"
export TESISMCP_S3_ADDRESSING_STYLE=path
export TESISMCP_S3_TEST=1
export TESISMCP_S3_TEST_ENDPOINT="${S3_ENDPOINT}"
export TESISMCP_S3_TEST_BUCKET="${TEST_BUCKET}"
export TESISMCP_S3_TEST_ACCESS_KEY="${S3_ACCESS_KEY}"
export TESISMCP_S3_TEST_SECRET_KEY="${S3_SECRET_KEY}"
export TESISMCP_S3_TEST_LOCAL_STORAGE="${TEMP_ROOT}/local-storage"
export TESISMCP_S3_TEST_MEDIA_ROOT="${TEMP_ROOT}/media-must-not-be-used"
mkdir -p "${TESISMCP_S3_TEST_LOCAL_STORAGE}"

cd "${ROOT_DIR}"
.venv/bin/python backend/manage.py migrate --noinput
.venv/bin/pytest --create-db -q backend/thesis/tests/test_cargas_archivos_s3.py

preflight="$(curl --silent --show-error --max-time 5 -i -X OPTIONS \
  "${S3_ENDPOINT}/${TEST_BUCKET}/upload-staging/browser-preflight" \
  -H 'Origin: http://127.0.0.1:5173' \
  -H 'Access-Control-Request-Method: PUT' \
  -H 'Access-Control-Request-Headers: content-type')"
printf '%s' "${preflight}" | rg -qi 'Access-Control-Allow-Origin: http://127\.0\.0\.1:5173'
printf '%s' "${preflight}" | rg -qi 'Access-Control-Allow-Methods:.*PUT'

.venv/bin/python - "${FIXTURE_INFO}" <<'PY'
import hashlib
import json
import os
import sys
import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
sys.path.insert(0, "backend")
django.setup()

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from thesis.models import ResearchDatasetVersion
from thesis.servicios.datos_investigacion import crear_conjunto_datos
from thesis.servicios.proyectos import crear_proyecto

usuario = get_user_model().objects.create_user(
    email="synthetic-restore@example.test", password="local-only", display_name="Synthetic Restore",
)
proyecto = crear_proyecto(usuario, "Almacenamiento sintético")
contenido = b"grupo,valor\ncontrol,17\n"
resultado = crear_conjunto_datos(
    usuario, proyecto.id, "Dataset de restauración sintético",
    SimpleUploadedFile("restore.csv", contenido, content_type="text/csv"),
    "fa2c4251-7353-4f55-a4e3-c7c2bda4cc56",
)
version = ResearchDatasetVersion.objects.get(pk=resultado["version"]["id"])
with open(sys.argv[1], "w", encoding="utf-8") as archivo:
    json.dump({
        "key": version.storage_key,
        "sha256": hashlib.sha256(contenido).hexdigest(),
        "size_bytes": len(contenido),
    }, archivo)
PY

.venv/bin/python backend/manage.py respaldar_archivos_storage \
  --storage-alias default --output "${OBJECT_BUNDLE}"
podman exec "${PG_CONTAINER}" pg_dump -U tesismcp -Fc "${DATABASE_NAME}" >"${DATABASE_DUMP}"

.venv/bin/python - "${FIXTURE_INFO}" <<'PY'
import json
import os
import sys
import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
sys.path.insert(0, "backend")
django.setup()
from django.core.files.storage import default_storage

with open(sys.argv[1], encoding="utf-8") as archivo:
    clave = json.load(archivo)["key"]
default_storage.delete(clave)
assert not default_storage.exists(clave)
PY

podman exec "${PG_CONTAINER}" createdb -U tesismcp "${RESTORED_DATABASE_NAME}"
podman exec -i "${PG_CONTAINER}" pg_restore -U tesismcp --no-owner \
  -d "${RESTORED_DATABASE_NAME}" <"${DATABASE_DUMP}"
export DATABASE_URL="${RESTORED_DATABASE_URL}"
.venv/bin/python backend/manage.py restaurar_archivos_storage \
  --storage-alias default --input "${OBJECT_BUNDLE}"

.venv/bin/python - "${FIXTURE_INFO}" <<'PY'
import json
import os
import sys
import django

os.environ.setdefault("DJANGO_SETTINGS_MODULE", "config.settings")
sys.path.insert(0, "backend")
django.setup()
from thesis.models import ResearchDatasetVersion
from thesis.servicios.almacenamiento_archivos import hash_archivo

with open(sys.argv[1], encoding="utf-8") as archivo:
    expected = json.load(archivo)
version = ResearchDatasetVersion.objects.get(storage_key=expected["key"])
assert (version.sha256, version.size_bytes) == (expected["sha256"], expected["size_bytes"])
assert hash_archivo(version.storage_key) == (version.sha256, version.size_bytes)
print("isolated_database_restore=verified object_restore=verified sha256=verified")
PY

echo "Local S3-compatible upload, migration and isolated PostgreSQL/object restore passed."
echo "elapsed_seconds=$((SECONDS - STARTED_AT))"
