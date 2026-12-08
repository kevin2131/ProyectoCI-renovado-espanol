#!/usr/bin/env bash
set -euo pipefail

RAIZ_PROYECTO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DESTINO="${TESISMCP_ZAP_URL:-http://127.0.0.1:8001}"
IMAGEN_ZAP="${TESISMCP_ZAP_IMAGEN:-ghcr.io/zaproxy/zaproxy:stable}"
EJECUTOR_CONTENEDORES="${CONTAINER_RUNTIME:-podman}"
CARPETA_INFORMES="$RAIZ_PROYECTO/var/seguridad/zap"

case "$DESTINO" in
  http://localhost:*|https://localhost:*|http://127.0.0.1:*|https://127.0.0.1:*) ;;
  *)
    echo "Por seguridad, ZAP solo acepta destinos locales (localhost o 127.0.0.1)." >&2
    exit 2
    ;;
esac

if ! command -v "$EJECUTOR_CONTENEDORES" >/dev/null 2>&1; then
  echo "No se encontró el runtime de contenedores: $EJECUTOR_CONTENEDORES" >&2
  exit 2
fi

if ! "$EJECUTOR_CONTENEDORES" info >/dev/null 2>&1; then
  echo "El runtime de contenedores no está disponible. Inicia el servicio y vuelve a ejecutar este análisis." >&2
  exit 2
fi

mkdir -p "$CARPETA_INFORMES"

"$EJECUTOR_CONTENEDORES" run --rm --network host \
  --volume "$CARPETA_INFORMES:/zap/wrk:rw" \
  "$IMAGEN_ZAP" \
  zap-baseline.py \
  -t "$DESTINO" \
  -m 1 \
  -J /zap/wrk/informe.json \
  -r /zap/wrk/informe.html
