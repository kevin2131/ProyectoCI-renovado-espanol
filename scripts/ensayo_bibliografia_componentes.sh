#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"

COMPONENTS_ENV="${TESISMCP_BIBLIOGRAPHY_COMPONENTS_ENV:-/tmp/tesismcp-bibliography-components}"
CONTAINER_CLI="${TESISMCP_CONTAINER_CLI:-docker}"
ANYSTYLE_IMAGE="${TESISMCP_ANYSTYLE_IMAGE:-tesismcp-anystyle-probe:20261112}"
OUTPUT="${TESISMCP_COMPONENTS_RAW_OUTPUT:-docs/02_arquitectura_y_sistema/datos_brutos_componentes_bibliografia_2026-11-12.json}"

if [[ ! -x "$COMPONENTS_ENV/bin/python" ]] || ! "$COMPONENTS_ENV/bin/python" -c 'import pdfplumber, refextract; assert pdfplumber.__version__ == "0.11.10"' >/dev/null 2>&1; then
  python3 -m venv "$COMPONENTS_ENV"
  "$COMPONENTS_ENV/bin/python" -m pip install --disable-pip-version-check -r requirements-bibliografia-experimento.txt
fi

if ! "$CONTAINER_CLI" image inspect "$ANYSTYLE_IMAGE" >/dev/null 2>&1; then
  "$CONTAINER_CLI" build -f scripts/AnystyleExperiment.Dockerfile -t "$ANYSTYLE_IMAGE" .
fi

"$COMPONENTS_ENV/bin/python" scripts/ensayo_bibliografia_componentes.py \
  --refextract-python "$COMPONENTS_ENV/bin/python" \
  --anystyle-image "$ANYSTYLE_IMAGE" \
  --docker "$CONTAINER_CLI" \
  --output "$OUTPUT"
