FROM python:3.14-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PYTHONPATH=/app/backend:/app
WORKDIR /app

RUN apt-get update && apt-get install -y --no-install-recommends \
    poppler-utils tesseract-ocr tesseract-ocr-spa tesseract-ocr-eng \
    ghostscript pngquant unpaper \
    && rm -rf /var/lib/apt/lists/*

COPY requirements-backend.txt /app/
RUN python -m pip install --no-cache-dir -r requirements-backend.txt
ARG TESISMCP_INCLUIR_MODELO_EN_IMAGEN=0
ARG INSTALL_PDF_LAYOUT_ENGINE=0
COPY requirements-pdf-layout.txt /app/
RUN if [ "$INSTALL_PDF_LAYOUT_ENGINE" = "1" ]; then \
    python -m pip install --no-cache-dir -r requirements-pdf-layout.txt; \
    fi
COPY backend /app/backend
COPY mcp_server /app/mcp_server
COPY core /app/core
COPY scripts/preparar_modelo_embeddings.py /app/scripts/preparar_modelo_embeddings.py

RUN if [ "$TESISMCP_INCLUIR_MODELO_EN_IMAGEN" = "1" ]; then \
    python /app/scripts/preparar_modelo_embeddings.py --output-dir /opt/tesismcp/models/fastembed/pinned; \
    elif [ "$TESISMCP_INCLUIR_MODELO_EN_IMAGEN" != "0" ]; then \
    echo "TESISMCP_INCLUIR_MODELO_EN_IMAGEN debe ser 0 o 1" >&2; exit 1; \
    fi

RUN DJANGO_DEBUG=1 python backend/manage.py collectstatic --noinput
RUN useradd --system --create-home --uid 10001 tesismcp \
    && mkdir -p /app/var/media /app/var/models \
    && chown -R tesismcp:tesismcp /app
USER tesismcp
EXPOSE 8000
CMD ["gunicorn", "--chdir", "backend", "config.wsgi:application", "--bind", "0.0.0.0:8000", "--workers", "2", "--access-logfile", "-"]
