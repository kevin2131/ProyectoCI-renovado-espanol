#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$ROOT_DIR"
export TESISMCP_BENCH_RAW_OUTPUT="docs/02_arquitectura_y_sistema/datos_brutos_ensayo_bibliografia_etapas_2026-11-12.json"
export TESISMCP_BIBLIOGRAPHY_BENCHMARK=1
export TESISMCP_BIBLIOGRAPHY_BENCHMARK_ONLY=1
export TESISMCP_BIBLIOGRAPHY_CROSSREF=0
export TESISMCP_GROBID_JAVA_OPTS="-Xms256m -Xmx1024m -XX:ActiveProcessorCount=2"
export TESISMCP_GROBID_CONTAINER="tesismcp-bibliography-grobid-$$"
export TESISMCP_CONTAINER_CLI="docker"
export TESISMCP_GROBID_IMAGE=docker.io/grobid/grobid:0.9.1-crf
export TESISMCP_GROBID_URL=http://127.0.0.1:8071

./scripts/ensayo_documental_local.sh
if [[ "${TESISMCP_BIBLIOGRAPHY_SKIP_COMPONENTS:-0}" != "1" ]]; then
  ./scripts/ensayo_bibliografia_componentes.sh
elif [[ ! -s docs/02_arquitectura_y_sistema/datos_brutos_componentes_bibliografia_2026-11-12.json ]]; then
  echo "No se puede omitir el ensayo de componentes: falta su JSON bruto reproducible." >&2
  exit 2
fi
./scripts/ensayo_concurrencia_bibliografia.sh
./.venv/bin/python scripts/evaluar_bibliografia_etapas.py \
  --components docs/02_arquitectura_y_sistema/datos_brutos_componentes_bibliografia_2026-11-12.json \
  --performance docs/02_arquitectura_y_sistema/datos_brutos_ensayo_bibliografia_etapas_2026-11-12.json \
  --concurrency docs/02_arquitectura_y_sistema/datos_brutos_concurrencia_bibliografia_2026-11-12.json
