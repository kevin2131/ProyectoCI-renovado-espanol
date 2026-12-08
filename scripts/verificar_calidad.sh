#!/usr/bin/env bash
set -euo pipefail

RAIZ_PROYECTO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
cd "$RAIZ_PROYECTO"

if [[ -n "${TESISMCP_PYTHON:-}" ]]; then
  PYTHON_CALIDAD="$TESISMCP_PYTHON"
elif [[ -x "$RAIZ_PROYECTO/.venv/bin/python" ]]; then
  PYTHON_CALIDAD="$RAIZ_PROYECTO/.venv/bin/python"
elif command -v python3 >/dev/null 2>&1; then
  PYTHON_CALIDAD="python3"
else
  echo "No se encontró Python. Define TESISMCP_PYTHON o prepara .venv." >&2
  exit 2
fi

echo "== Revisión estática de Python (Ruff) =="
"$PYTHON_CALIDAD" -m ruff check backend core mcp_server

echo "== Pruebas backend con cobertura =="
"$PYTHON_CALIDAD" -m pytest --reuse-db -q \
  --cov=config \
  --cov=thesis \
  --cov=mcp_server \
  --cov-branch \
  --cov-report=term-missing

echo "== Auditoría de dependencias Python =="
"$PYTHON_CALIDAD" -m pip_audit --local

echo "== Verificación de tipos del frontend activo =="
pnpm --dir TesisMCP run analizar

echo "== Compilación del frontend activo =="
pnpm --dir TesisMCP run build

echo "== Pruebas de navegador =="
pnpm --dir TesisMCP run pruebas:e2e
