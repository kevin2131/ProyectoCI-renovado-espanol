#!/usr/bin/env bash
set -Eeuo pipefail

RAIZ_REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$RAIZ_REPO"

PYTHON="$RAIZ_REPO/.venv/bin/python"
if [[ ! -x "$PYTHON" ]]; then
  PYTHON="$(command -v python3)"
fi

PG_IMAGEN="${TESISMCP_PG_TEMP_IMAGE:-pgvector/pgvector:pg16}"
PG_CONTENEDOR="tesismcp-reinicio-api-$RANDOM-$$"
DIRECTORIO_TEMP="$(mktemp -d /tmp/tesismcp-reinicio-api.XXXXXX)"
PUERTO_PG="$("$PYTHON" -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1]); s.close()')"
PUERTO_API="$("$PYTHON" -c 'import socket; s=socket.socket(); s.bind(("127.0.0.1", 0)); print(s.getsockname()[1]); s.close()')"
USUARIO_PG="tesismcp_restart"
CLAVE_PG="restart_test_only"
BASE_PG="tesismcp_restart"
CORREO_SINTETICO="restart-20261112@example.invalid"
CLAVE_SINTETICA="Synthetic-Only-20261112!"
NOMBRE_PROYECTO="Proyecto sintético persistente tras reinicio"
PID_API=""
MARCA_NANO=""

limpiar() {
  if [[ -n "$PID_API" ]] && kill -0 "$PID_API" 2>/dev/null; then
    kill -TERM "$PID_API" 2>/dev/null || true
    wait "$PID_API" 2>/dev/null || true
  fi
  docker rm -f "$PG_CONTENEDOR" >/dev/null 2>&1 || true
  rm -rf "$DIRECTORIO_TEMP"
}
trap limpiar EXIT INT TERM

export DJANGO_DEBUG=1
export DJANGO_SECRET_KEY="local-only-restart-test-key-not-for-deployment"
export DATABASE_URL="postgresql://${USUARIO_PG}:${CLAVE_PG}@127.0.0.1:${PUERTO_PG}/${BASE_PG}"
export TESISMCP_URL_APLICACION="http://127.0.0.1:${PUERTO_API}"
export DJANGO_ALLOWED_HOSTS="127.0.0.1,localhost"
export TESISMCP_EMAIL_HOST="mailpit"
export TESISMCP_EMAIL_FROM="TesisMCP <no-responder@localhost>"
export TESISMCP_EMAIL_USE_TLS=0
export TESISMCP_EMAIL_USE_SSL=0

docker run --detach --rm \
  --name "$PG_CONTENEDOR" \
  --tmpfs /var/lib/postgresql/data:rw,size=512m \
  --env POSTGRES_DB="$BASE_PG" \
  --env POSTGRES_USER="$USUARIO_PG" \
  --env POSTGRES_PASSWORD="$CLAVE_PG" \
  --publish "127.0.0.1:${PUERTO_PG}:5432" \
  "$PG_IMAGEN" >"$DIRECTORIO_TEMP/postgres-id"

for _ in $(seq 1 120); do
  if docker exec "$PG_CONTENEDOR" pg_isready -U "$USUARIO_PG" -d "$BASE_PG" >/dev/null 2>&1; then
    break
  fi
  sleep 0.25
done
docker exec "$PG_CONTENEDOR" pg_isready -U "$USUARIO_PG" -d "$BASE_PG" >/dev/null

MARCA_NANO="$(date +%s%N)"
"$PYTHON" backend/manage.py migrate --noinput >"$DIRECTORIO_TEMP/migrate.log"
echo "MIGRACION_SEGUNDOS=$("$PYTHON" -c 'import sys; print(round((int(sys.argv[1])-int(sys.argv[2]))/1e9, 3))' "$(date +%s%N)" "$MARCA_NANO")"

SALIDA_SEMILLA="$("$PYTHON" backend/manage.py shell -c '
from django.contrib.auth import get_user_model
from thesis.models import Project, ProjectParticipant
u = get_user_model().objects.create_user(
    email="restart-20261112@example.invalid",
    password="Synthetic-Only-20261112!",
    display_name="Cuenta sintética de reinicio",
)
p = Project.objects.create(
    name="Proyecto sintético persistente tras reinicio",
    title="Ensayo local aislado de reemplazo API",
)
ProjectParticipant.objects.create(project=p, user=u, role=ProjectParticipant.Role.OWNER)
print(p.id)
')"
ID_PROYECTO="$(printf '%s\n' "$SALIDA_SEMILLA" | tail -n 1 | tr -d '\r')"
if [[ ! "$ID_PROYECTO" =~ ^[0-9a-fA-F-]{36}$ ]]; then
  echo "No se obtuvo el UUID del proyecto sintético." >&2
  exit 1
fi

iniciar_api() {
  MARCA_NANO="$(date +%s%N)"
  "$PYTHON" backend/manage.py runserver --noreload "127.0.0.1:${PUERTO_API}" >"$DIRECTORIO_TEMP/api.log" 2>&1 &
  PID_API=$!
  for _ in $(seq 1 120); do
    if curl --silent --show-error --fail "http://127.0.0.1:${PUERTO_API}/api/v1/health/" >"$DIRECTORIO_TEMP/health.json" 2>/dev/null; then
      break
    fi
    if ! kill -0 "$PID_API" 2>/dev/null; then
      cat "$DIRECTORIO_TEMP/api.log" >&2
      return 1
    fi
    sleep 0.25
  done
  curl --silent --show-error --fail "http://127.0.0.1:${PUERTO_API}/api/v1/health/" >"$DIRECTORIO_TEMP/health.json"
  echo "ARRANQUE_API_SEGUNDOS=$("$PYTHON" -c 'import sys; print(round((int(sys.argv[1])-int(sys.argv[2]))/1e9, 3))' "$(date +%s%N)" "$MARCA_NANO")"
}

verificar_sesion_y_proyecto() {
  local fase="$1"
  cp "$DIRECTORIO_TEMP/health.json" "$DIRECTORIO_TEMP/health-${fase}.json"
  "$PYTHON" - "$PUERTO_API" "$DIRECTORIO_TEMP/cookies.txt" "$DIRECTORIO_TEMP/health-${fase}.json" "$CORREO_SINTETICO" "$CLAVE_SINTETICA" "$ID_PROYECTO" "$NOMBRE_PROYECTO" "$fase" <<'PY'
import http.cookiejar
import json
import sys
import urllib.request

port, cookie_file, health_file, email, password, project_id, project_name, phase = sys.argv[1:]
base = f"http://127.0.0.1:{port}"
jar = http.cookiejar.MozillaCookieJar(cookie_file)
try:
    jar.load(ignore_discard=True, ignore_expires=True)
except FileNotFoundError:
    pass
opener = urllib.request.build_opener(urllib.request.HTTPCookieProcessor(jar))

def get(path):
    with opener.open(base + path, timeout=10) as response:
        return response.status, json.loads(response.read().decode("utf-8"))

def post(path, body, csrf):
    payload = json.dumps(body).encode("utf-8")
    request = urllib.request.Request(
        base + path,
        data=payload,
        headers={
            "Content-Type": "application/json",
            "X-CSRFToken": csrf,
            "Origin": base,
        },
        method="POST",
    )
    with opener.open(request, timeout=10) as response:
        return response.status, json.loads(response.read().decode("utf-8"))

with open(health_file, encoding="utf-8") as file:
    health = json.load(file)
assert health["status"] == "ok", health

if phase == "before":
    status, session = get("/api/v1/auth/session/")
    assert status == 200 and session["authenticated"] is False, session
    status, login = post(
        "/api/v1/auth/login/",
        {"email": email, "password": password},
        session["csrf_token"],
    )
    assert status == 200 and login["authenticated"] is True, login
    authenticated_after = login["authenticated"]
else:
    status, session = get("/api/v1/auth/session/")
    assert status == 200 and session["authenticated"] is True, session
    authenticated_after = session["authenticated"]

status, listing = get("/api/v1/projects")
assert status == 200
matches = [item for item in listing["projects"] if item["project_id"] == project_id]
assert len(matches) == 1 and matches[0]["name"] == project_name, listing
jar.save(ignore_discard=True, ignore_expires=True)
print(json.dumps({
    "phase": phase,
    "authenticated": authenticated_after,
    "project_id": project_id,
    "project_name": matches[0]["name"],
    "instance_id": health["instance_id"],
    "uptime_seconds": health["uptime_seconds"],
}))
PY
}

iniciar_api
verificar_sesion_y_proyecto before
kill -TERM "$PID_API"
wait "$PID_API" 2>/dev/null || true
PID_API=""
iniciar_api
verificar_sesion_y_proyecto after

"$PYTHON" - "$DIRECTORIO_TEMP/health-before.json" "$DIRECTORIO_TEMP/health-after.json" "$ID_PROYECTO" <<'PY'
import json
import sys

with open(sys.argv[1], encoding="utf-8") as file:
    before = json.load(file)
with open(sys.argv[2], encoding="utf-8") as file:
    after = json.load(file)
assert before["instance_id"] != after["instance_id"]
print(json.dumps({
    "api_process_replaced": True,
    "instance_id_changed": True,
    "database_container_preserved": True,
    "project_id": sys.argv[3],
}))
PY
