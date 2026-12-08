# Ensayo local de OCR, Docling, FastEmbed y carga API/worker

**Corte:** 13/11/2026. **Alcance:** mediciones locales con motores reales, sin mocks. PostgreSQL/pgvector fue aislado en un contenedor temporal y `MEDIA_ROOT`/temporales en `/tmp`; la base activa no se conectó ni migró. No se subieron archivos del repositorio a API externas. El primer Docling descargó modelos de Hugging Face; los siguientes procesos Docling y FastEmbed se ejecutaron sin red, usando artefactos locales. No hubo despliegue ni medición cloud.

El [JSON bruto](./datos_brutos_cargas_pendientes_2026-11-13.json) conserva versiones, comandos, hashes, inventario, salidas estructuradas, planes SQL y fallos. Los ejecutores quedaron en [`scripts/ensayo_cargas_pendientes.py`](../../scripts/ensayo_cargas_pendientes.py), [`scripts/ensayo_docling_completo.py`](../../scripts/ensayo_docling_completo.py), [`scripts/ensayo_docling_servicio.py`](../../scripts/ensayo_docling_servicio.py) y el [perfilador de proceso](../../scripts/medir_arbol_proceso.py). La matriz [A–G](./matriz_optimizacion_backend_2026-11-10.md) registra este corte como evidencia local.

## Entorno y método

- Host: Intel Core i5-7200U, 2 núcleos/4 hilos visibles; 11,866,775,552 B de RAM física. Las corridas no tuvieron cuota de CPU/RAM del sistema operativo. PostgreSQL 16.15 + pgvector 0.8.7 estuvo en `pgvector/pgvector:pg16`, loopback, DB `tesismcp_cargas` y `PGDATA` en `tmpfs` con tamaño configurado de 1 GiB. Docker declaró memoria y CPU sin límite explícito. La falta de cgroup limitado impide traducir estos resultados a una instancia cloud.
- Muestreo cada 20 ms: CPU de proceso por ticks `/proc`, PSS por `smaps_rollup`, RSS por `VmRSS`/`statm`, tamaños bajo `TMPDIR`; PostgreSQL por `memory.current` y `cpu.stat` del cgroup y conexiones de `pg_stat_activity` (el observador se excluye). PSS y RSS se publican por separado; sus máximos se muestrean independientemente y no se suman entre sí. La ventana corta puede perder picos breves.
- Cold/warm significa proceso nuevo frente a proceso/modelo ya preparado en disco, salvo el reindexado explícitamente repetido en el proceso FastEmbed. No se vació la caché del sistema operativo. Cada resultado es observación de ruta, no muestra estadística ni garantía de latencia.
- PDF y Office del repositorio se copiaron a un `MEDIA_ROOT` temporal y se leyeron localmente. Los originales quedaron intactos. Solo se persisten tamaños, hashes, contadores, páginas/localizadores y resultados; el JSON no incluye texto del OCR ni de documentos.

## Inventario, calidad y rendimiento

| Ensayo | Entrada y versiones | Rendimiento y recursos observados | Calidad, integridad y límites |
| --- | --- | --- | --- |
| OCR español real | PDF escaneado `Auto-Scan26.pdf`, 642,106 B, SHA-256 `da4327b6f2dd8af449b5af9df3d9a28dc5c68b90b0c22e4d57f9ec56197801ae`; una página física por `pdfinfo`, texto original de 1 byte por `pdftotext`. La ficha Commons atribuye el archivo a PauletG, lo fecha el 3/6/1911 y lo licencia CC BY 4.0; la lista oficial de Tesseract reconoce `spa` como español/castellano ([ficha y licencia](https://commons.wikimedia.org/wiki/File:Auto-Scan26.pdf), [idiomas Tesseract](https://github.com/tesseract-ocr/tessdoc/blob/main/Data-Files.md)). OCRmyPDF 17.13.0, Tesseract 5.5.0, `spa.traineddata` 25,107,848 B, SHA-256 `687793a658359a9fefa78b809dc9233caa4c5f941f3fb27dc07bb5c04aef86f7`. | Una ejecución aceptada: 13.208 s de pared, 13.27 s CPU muestreada, PSS pico 176,958 KiB, RSS pico 195,784 KiB, `TMPDIR` pico 10,533,813 B. `--jobs 1 --skip-text --output-type pdf --optimize 0`. | El PDF resultante conserva 1 página, mide 656,084 B y tiene SHA-256 `0ced3505697cbeba15f754c78df3d0f02955c8d59d24a8a9ddbf47329ab0a5a6`. `pdftotext`: 14,612 caracteres, 624 tokens separados por espacios, 73 caracteres diacríticos españoles y cero `�`. Son controles de presencia/formato, **no** precisión OCR; CER/WER/juicio humano: **NO MEDIDO**. Se inspeccionaron 32 PDFs bajo `docs/`; 4 tienen páginas solo imagen y páginas con texto nativo. Sus metadatos locales no acreditan permiso de reutilización, por eso no se procesaron; mixto real licenciable: **NO MEDIDO**. |
| Docling directo, primer proceso y caché fría | PDF digital real de 1,116,073 B, 34 páginas físicas, SHA-256 `e86b33fd430337669f7c4ae9c012412be6b73e3d5fb67de751ae3466d969140a`. `docling==2.144.0`, `docling-slim==2.144.0`, `docling-parse==7.24.1`, `docling-core==2.107.0`, Torch 2.9.0 CPU y Torchvision 0.24.0 CPU. Revisión de `docling-models`: `fc0f2d45e2218ea24bce5045f58a389aed16dc23`; `docling-layout-heron`: `8f39ad3c0b4c58e9c2d2c84a38465abf757272d8`. Los pesos/caché medidos sumaron 530,004,638 B; tamaño y SHA-256 de los tres pesos grandes están en el JSON. | `ConversionStatus.SUCCESS`; 165 elementos, 0 tablas emitidas, Markdown 46,865 B con SHA-256 `7de80f216d1df6f89dc61254d207bcaf67e59dfa33b12701d1124942c5bd1051`. 165.681 s de pared; CPU del grupo 248.41 s; inicialización del convertidor 0.452 s y conversión 151.392 s; PSS pico 2,179,535 KiB; RSS pico 2,202,148 KiB; `TMPDIR` pico 4,993 B. La ejecución descargó modelos a la caché temporal, no el PDF. | Docling reportó páginas físicas 1–34; salida no vacía y hash repetible en la pasada posterior. Exactitud del orden/estructura, calidad de tablas o comparación humana: **NO MEDIDO**; el conteo cero de tablas no es una evaluación de recall. |
| Docling directo e integración Django, procesos posteriores | Mismo PDF, misma revisión/versión; `HF_HUB_OFFLINE=1`, modelos ya en caché. La segunda conversión directa usa el ejecutor publicado. Se corrió además `extraer_paginas_pdf_estructuradas` de la aplicación en un proceso independiente. | Directo: 145.307 s, CPU 236.27 s, PSS 1,572,363 KiB, RSS 1,571,772 KiB, temporales 2,355 B. Integración Django: 151.053 s, CPU 247.47 s, PSS 1,927,271 KiB, RSS 1,919,432 KiB, temporales 2,355 B. Son tres observaciones con distinta caché/proceso, no una mejora atribuible a un cambio. | Directo produjo los mismos 34 páginas, 165 elementos, 0 tablas y el mismo SHA Markdown. Integración informó `COMPLETED`, 34/34 páginas físicas en orden, 0 fallidas y 40 eventos de progreso; no dependió de la salida Poppler. `table_segment_count=0`. La salida valida ejecución real del motor, no fidelidad académica. |
| FastEmbed concurrente | Modelo existente sin cambios: `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`, 384 dimensiones, `faf4aa4225822f3bc6376869cb1164e8e3feedd0`; FastEmbed 0.9.1/ONNX Runtime 1.31.1; artefacto local fijado y verificado, 252,140,347 B. Corpus: PDF real 34 páginas y 120 pasajes + 128 pasajes sintéticos, 32 en cada uno de cuatro proyectos; total 248. | Proceso nuevo a modelo listo 36.098 s; inicialización del modelo 17.898 s; primera indexación del PDF 120 pasajes 12.863 s. Cuatro indexaciones simultáneas de 32 pasajes: 3.381 s de pared; reindexar Beta en caliente 1.085 s. Cuatro consultas simultáneas: 0.1304 s en conjunto; cada una 0.112–0.127 s. PSS pico 827,499 KiB (808.1 MiB); RSS pico 843,168 KiB (823.4 MiB); CPU muestreada 38.7 s; `TMPDIR` pico 80,509 B. PostgreSQL cgroup: memoria pico 101.4 MiB, CPU 0.493 s y máximo 6 otras conexiones muestreadas. | Las cuatro consultas de frase conocida devolvieron el pasaje esperado y únicamente fuentes de su proyecto; un usuario externo recibió `NOT_FOUND`. Reindexación preservó hashes y localizadores, las 384 dimensiones y páginas físicas; el hash del archivo fuente se verificó. No se midió recall/precisión con corpus humano gold. |
| `EXPLAIN (ANALYZE, BUFFERS)` de búsqueda | Consulta de 5 resultados en el corpus anterior; PostgreSQL recién creado, buffers calientes. | DB: 15,760,407 B antes y 16,473,111 B después; `source_passage` 761,856 B total y 450,560 B heap. Tiempo de ejecución 2.00 ms, 5 filas, 901 shared-hit y 0 shared-read buffers. El plan hace `Seq Scan` de 248 pasajes, joins con filtro de proyecto y top-N sort; no hay HNSW. | Plan y SQL completos en JSON. Este tamaño no permite extrapolar a producción ni cambiar el índice. Sin cambio de modelo, dimensión, consulta o índice vectorial. |
| PDF y Office mediante trabajos reales | PDF anterior: Poppler, 34 páginas. DOCX `informe_reducido_semana_10_IEEE.docx`, 648,615 B, SHA-256 `f8af44d79172d3de2fe420bc5275871eb594f92bc1f0524288f583308f2e71c6`, 503 párrafos/16 tablas/55 secciones. PPTX `TesisMCP_Avance3_hasta_6_3.pptx`, 7,116,026 B, SHA-256 `6d83dbe501c48f23199a6517bde1f7c186ccb6bcae2177767af9f076707dc9fc`, 15 diapositivas. Django 5.2.19, Python-docx 1.2.0, python-pptx 1.0.2. | Tres workers procesaron simultáneamente jobs distintos: PDF 0.267 s de trabajo, DOCX 0.879 s, PPTX 0.477 s. Espera registrada: 4.516–4.726 s; incluye arranque/warmup de API y no representa espera estable de la cola. PSS/RSS por grupo worker: PDF 60,069/79,664 KiB; DOCX 83,781/102,852 KiB; PPTX 81,327/104,656 KiB. CPU por job (RUSAGE del worker y descendientes): PDF 0.239 s, DOCX 0.832 s, PPTX 0.409 s. `TMPDIR` máximo conjunto de la carga: 3,148,243 B. | 3/3 jobs `SUCCEEDED`, un intento cada uno. PDF: 34 extractos, páginas físicas 1–34. DOCX: 601 segmentos; PPTX: 122. Hashes de fuente/extractos/segmentos y secuencia/localizadores verificados. XLSX real disponible: **NO** (no se encontró `.xls/.xlsx` local); por ello extracción XLSX real **NO MEDIDO**. |
| API local + exportación DOCX | Django `runserver` sobre loopback, no servidor de producción. 40 GET concurrentes a `/health/` y `/api/v1/auth/session/`, concurrencia 4. Sin mutaciones HTTP ni llamadas externas. Exportación de prueba con 62,674 caracteres Markdown derivados del DOCX real. | Arranque API 2.508 s; 40/40 respuestas 200 con contrato válido; latencia combinada p50 32.8 ms, p95 78.1 ms, máximo 78.5 ms. PSS pico combinado API+3 workers 313,234 KiB (305.9 MiB); PostgreSQL cgroup 97.8 MiB, CPU 0.120 s y hasta 4 otras conexiones. Exportación de servicio: 0.327 s, CPU 0.298 s (RUSAGE), PSS/RSS 77,968/92,948 KiB, `TMPDIR` 4,434 B; DOCX 60,850 B, 611 párrafos, 2 secciones. | La carga HTTP es pequeña y cubre solo dos GET, no todo el API ni autenticación mutante. El DOCX exportado abrió como ZIP válido, conservó marcador/hash, pero no se midió descarga HTTP ni exportación masiva en streaming. No usar estos p95 como SLO. |

## Reproducción y fallos de preparación

La dependencia PDF de `docling-slim` declara `docling-parse` dentro del extra `format-pdf-docling`; el [README oficial](https://github.com/docling-project/docling/blob/main/packages/docling-slim/README.md) lo describe como parser PDF avanzado. La versión instalada de Docling está publicada en su [release 2.144.0](https://github.com/docling-project/docling/releases/tag/v2.144.0). El ensayo añadió `docling-parse==7.24.1` a `requirements-pdf-layout.txt` y usó un venv temporal separado. `uv pip check` verificó 103 paquetes sin incompatibilidades. La lista congelada completa y los hashes de modelos están en los datos brutos. No se alteró el entorno `.venv` del proyecto.

Comandos principales ejecutados (las variables con claves solo se definieron en el shell; no se incluyen en archivos):

```bash
BENCH_DB_PASSWORD="$(python3 -c 'import secrets; print(secrets.token_hex(24))')"
docker run --detach --rm --name tesismcp-cargas-pg-20261113 \
  --publish 127.0.0.1:55449:5432 \
  --tmpfs /var/lib/postgresql/data:rw,size=1g \
  --env POSTGRES_DB=tesismcp_cargas --env POSTGRES_USER=tesismcp \
  --env POSTGRES_PASSWORD="$BENCH_DB_PASSWORD" pgvector/pgvector:pg16
export DATABASE_URL=postgresql://tesismcp@127.0.0.1:55449/tesismcp_cargas \
  PGPASSWORD="$BENCH_DB_PASSWORD" DJANGO_DEBUG=1 \
  DJANGO_SECRET_KEY=local-benchmark-not-secret
# Esperar pg_isready y migrar exclusivamente esta DB efímera antes del ensayo.
.venv/bin/python backend/manage.py migrate --noinput
python3 -m core.grounding.auditoria_cli
UV_CACHE_DIR=/tmp/tesismcp-cargas-real-20261113/uv-cache uv pip install \
  --python /tmp/tesismcp-cargas-real-20261113/docling-venv/bin/python \
  --index-url https://pypi.org/simple \
  --extra-index-url https://download.pytorch.org/whl/cpu \
  --index-strategy unsafe-best-match \
  -r requirements-pdf-layout.txt docling-parse==7.24.1
HF_HUB_OFFLINE=1 HF_HOME=/tmp/tesismcp-cargas-real-20261113/docling-hf \
  /tmp/tesismcp-cargas-real-20261113/docling-venv/bin/python \
  scripts/medir_arbol_proceso.py \
  /tmp/tesismcp-cargas-real-20261113/docling-venv/bin/python \
  scripts/ensayo_docling_completo.py \
  docs/antecedentes_descargados/INT1_ARIA_Multi_LLM_Framework_2025.pdf
HF_HUB_OFFLINE=1 DJANGO_SETTINGS_MODULE=config.settings \
  .venv/bin/python scripts/medir_arbol_proceso.py \
  .venv/bin/python scripts/ensayo_docling_servicio.py "$PWD"
HF_HUB_OFFLINE=1 python3 scripts/ensayo_cargas_pendientes.py \
  --mode fastembed --expected-db tesismcp_cargas \
  --db-container tesismcp-cargas-pg-20261113 \
  --media-root /tmp/tesismcp-cargas-real-20261113/media-fastembed \
  --tmp-root /tmp/tesismcp-cargas-real-20261113/tmp-fastembed \
  --output /tmp/tesismcp-cargas-real-20261113/fastembed.json
python3 scripts/ensayo_cargas_pendientes.py --mode api-workers \
  --expected-db tesismcp_cargas --db-container tesismcp-cargas-pg-20261113 \
  --media-root /tmp/tesismcp-cargas-real-20261113/media-api3 \
  --tmp-root /tmp/tesismcp-cargas-real-20261113/tmp-api3 \
  --output /tmp/tesismcp-cargas-real-20261113/api-workers-run3.json
```

El comando OCR exacto y todos los flags están en el JSON. El primer OCR falló con código 9 porque `TESSDATA_PREFIX` apuntaba a una carpeta temporal sin la configuración `hocr`; el stderr se conserva. Se corrigió la ruta de configuración copiando `configs/` y `tessconfigs/` del Tesseract instalado, no cambiando páginas, límites o motor; la ejecución profilada posterior pasó. En la preparación Docling, `python -m pip check` no pudo ejecutarse porque el entorno administrado por `uv` no instala `pip`; se usó `uv pip check`. Un primer bootstrap Django omitió `DJANGO_SETTINGS_MODULE` antes de iniciar conversión; el traceback completo de ese intento de harness no quedó en archivo bruto. El posterior pasó con `config.settings`, incluido el ejecutor versionado.

## Lectura para separar servicios y pendientes

- Mantener API ligera y sesiones/operaciones cortas separadas de jobs documentales. La mezcla local sostuvo tres jobs distintos y cuatro GET de concurrencia, pero no prueba estabilidad con peticiones de escritura, tráfico sostenido ni presión real de cola. La espera medida incluye el warmup del harness.
- OCR/Tesseract y FastEmbed justifican procesos de worker separados de Django por CPU/memoria y tiempo de ejecución. Una página OCR ya usó ~173 MiB PSS; FastEmbed ~808 MiB PSS. Docling registró entre ~1.50 y ~2.08 GiB PSS entre tres procesos y superó dos minutos de pared; es el candidato más claro a worker/servicio con memoria y plazo mayores que API serverless pequeño. GROBID ya registró ~3.48 GiB PSS en el ensayo anterior del 10/11; mantenerlo aislado si se necesita.
- DOI/OpenAlex, correo SMTP, un proveedor OCR/Docling/FastEmbed remoto, Object Storage cloud, carga sostenida, restauración remota, despliegue y costo cloud siguen **NO PROBADOS/NO MEDIDOS**. Enviar una tesis privada a APIs externas requeriría decisión de privacidad/consentimiento y verificación contractual; aquí no se hizo.
- Sin PDF mixto real licenciable, XLSX real ni gold humano para OCR/Docling/búsqueda, esas preguntas permanecen abiertas. Esta ronda no justifica dividir OCR por rangos, modificar límites, cambiar embeddings o añadir HNSW. Ninguna medición local demuestra que la solución completa quepa en un plan gratuito.

## Puerta de verificación

| Comando / observación | Tiempo | Exit code | Resultado |
| --- | ---: | ---: | --- |
| `python3 -m core.grounding.auditoria_cli` antes del informe/matriz | 7.91 s | 0 | 9/9 documentos Grounded. |
| OCR español aceptado, perfilador `scripts/medir_arbol_proceso.py` + OCRmyPDF | 13.208 s | 0 | Una página procesada; hashes y páginas conservados. |
| Primer intento OCR con configuración Tesseract incompleta | 19.20 s | 9 | Fallo `Can't open hocr`, stderr preservado en JSON; corregida la configuración, no el límite/motor. |
| Docling directo, modelo descargado en caché local | 165.681 s | 0 | `SUCCESS`, 34/34 páginas. |
| Docling directo, ejecutor publicado, proceso nuevo y caché offline | 145.307 s | 0 | 34/34 páginas; SHA de Markdown igual al primer run. |
| Integración Docling Django, ejecutor publicado y offline | 151.053 s | 0 | `COMPLETED`, 34/34 páginas, cero fallidas. |
| `uv pip check` en entorno Docling temporal | 0.001 s reportado por `uv` | 0 | 103 paquetes compatibles. |
| FastEmbed concurrente, `scripts/ensayo_cargas_pendientes.py --mode fastembed` | 41.24 s | 0 | Corpus 248 pasajes, concurrencia 4, aislamientos y hashes válidos. |
| API + tres DocumentJobs, `scripts/ensayo_cargas_pendientes.py --mode api-workers` | 9.54 s | 0 | 40 GET válidos y 3/3 trabajos distintos completados. |
| `python3 backend/manage.py migrate --noinput` con `tesismcp_cargas` temporal | 4.03 s | 0 | No había migraciones pendientes. |
| Pruebas dirigidas: `test_fuentes.py`, `test_fuentes_multiformato.py`, `test_trabajos_documentales.py`, `test_busqueda_grobid.py`, `test_incrustaciones.py` | 80.43 s | 0 | 53 pasaron en 77.92 s. |

La ejecución integral `python3 scripts/verificar_proyecto.py`, `git diff --check` y su tiempo/código quedan reportados en la entrega final, después de ejecutarse contra PostgreSQL temporal. La base activa no se tocó. Esta matriz y el informe no afirman despliegue cloud, prueba con proveedor externo ni funcionamiento gratuito integral.
