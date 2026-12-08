# Ensayo reproducible de trabajos documentales

**Fecha local:** 10/11/2026. **Estado:** ensayo local aislado, sin despliegue ni proveedor cloud. Datos brutos: [JSON](./datos_brutos_ensayo_documental_2026-11-10.json). Ejecutor: [`ensayo_documental.py`](../../scripts/ensayo_documental.py) y [`ensayo_documental_local.sh`](../../scripts/ensayo_documental_local.sh).

## Muestras y método

El inventario recorrió 64 archivos locales de documentación, código e informes; no encontró archivos binarios de prueba reutilizables en `backend/thesis/tests`. Las muestras reales fueron el PDF académico `INT1_ARIA_Multi_LLM_Framework_2025.pdf` (1,116,073 bytes, 34 páginas físicas verificadas con `pdfinfo`, texto por página comprobado con `pdftotext`) y el informe DOCX `informe_reducido_semana_10_IEEE.docx` (648,615 bytes, 503 párrafos, 16 tablas y 55 secciones). Se generaron PDFs sintéticos: uno digital de 1 página, uno de imagen escaneada de 1 página y uno mixto de 2 páginas; también DOCX, PPTX y XLSX sintéticos. `pdfinfo` verificó las páginas físicas. Office no tiene paginación física estable, así que se registraron sus unidades estructurales. El PDF real con una página sin texto inspeccionable no se clasificó como escaneo: `pdfimages -list` no encontró imágenes.

Cada tipo tuvo una ejecución con proceso de worker nuevo, un trabajo de calentamiento y otro trabajo posterior en el mismo proceso. Se crearon documentos/proyectos distintos para evitar que la idempotencia de cada fuente convierta la ejecución posterior en una lectura de caché. `queue_wait_seconds` viene de las marcas temporales persistidas del trabajo. Se registran duración del trabajo, inicio frío del proceso, CPU, RSS/PSS pico del árbol de procesos y bytes pico bajo el `TMPDIR` del worker. Para el CPU resumido abajo se usa el mayor entre los ticks del árbol muestreados y `RUSAGE` del proceso y sus hijos, para no perder subprocesos cortos de OCR; ambos valores se conservan en el JSON. PostgreSQL se excluye de la memoria por trabajo. El `TMPDIR` del contenedor GROBID no se midió y queda **NO MEDIDO**.

El wrapper levanta PostgreSQL/pgvector en loopback, con datos en `tmpfs`, ejecuta migraciones únicamente allí y destruye el contenedor y el directorio temporal al terminar. Los originales del repositorio se leen; la base de ensayo y `MEDIA_ROOT` son temporales. Se ejecutó el comando real `run_document_worker --once`, sin mocks. El ensayo establece `HF_HUB_OFFLINE=1`; no descargó modelos. El override `TESISMCP_OCR_LANGUAGES=eng` se usó porque el host solo tiene idiomas Tesseract `eng` y `osd`; no se cambió la configuración ni el límite del producto.

En cada muestra se contrasta SHA-256 del archivo original con base y almacenamiento. En PDF se compara el número físico de páginas del original y derivados; en OCR se comprueban además hash derivado y localizadores de páginas. Para segmentos, extractos y manuscrito se guardan conteos y huellas, no el texto académico. GROBID registra hash de entrada/TEI y conteo de referencias con nivel `MACHINE_EXTRACTED_UNVERIFIED`.

Cada fila tiene **n=1 frío, n=1 calentamiento y n=1 posterior**. Son observaciones de ruta, no una muestra estadística. `frío` y `posterior` muestran `cola / trabajo / CPU / PSS pico / tmp pico`; los tiempos están en segundos, memoria en MiB (PSS) y disco temporal en bytes. La espera posterior puede incluir el trabajo de calentamiento que se procesó antes en el mismo worker.

## Resultados por tipo

| Trabajo y procedencia | Tamaño; páginas/unidades | Frío: cola / trabajo / CPU / PSS / tmp | Posterior: cola / trabajo / CPU / PSS / tmp | Resultado e integridad |
| --- | --- | --- | --- | --- |
| PDF digital, real | 1,116,073 B; 34 páginas | 0.689 / 0.138 / 0.150 / 70.6 / 1,116,073 B | 0.756 / 0.128 / 0.122 / 72.2 / 1,116,073 B | `PDF_EXTRACT` completado; 34 páginas y SHA-256 preservados. |
| PDF escaneado, sintético | 66,192 B; 1 página | 0.628 / 0.071 / 0.081 / 63.8 / 66,192 B | 0.792 / 0.069 / 0.066 / 63.9 / 66,192 B | Extracción nativa lo marca `OCR_REQUIRED`, como corresponde a una página sin capa de texto. Original y página verificados. |
| PDF mixto, sintético | 76,697 B; 2 páginas | 0.628 / 0.074 / 0.081 / 63.9 / 76,697 B | 0.698 / 0.064 / 0.062 / 64.0 / 76,697 B | Una página tiene texto nativo y una es imagen; original y dos páginas preservados. |
| Office DOCX, real | 648,615 B; 503 párrafos, 16 tablas, 55 secciones | 0.627 / 0.496 / 0.500 / 84.8 / 648,615 B | 1.186 / 0.420 / 0.397 / 98.1 / 648,615 B | `FORMAT_EXTRACT` produjo 601 segmentos; hash original conservado. |
| Office DOCX, sintético | 36,856 B; 3 párrafos, 1 tabla, 1 sección | 0.605 / 0.084 / 0.092 / 74.8 / 36,856 B | 0.702 / 0.034 / 0.050 / 79.7 / 36,856 B | Completado; hash y localizadores de estructura registrados. |
| Office PPTX, sintético | 28,537 B; 1 diapositiva | 0.702 / 0.123 / 0.133 / 75.8 / 28,537 B | 0.739 / 0.023 / 0.023 / 75.9 / 28,537 B | Completado; 4 segmentos; hash conservado. |
| Office XLSX, sintético | 4,890 B; 1 hoja | 0.624 / 0.206 / 0.475 / 82.5 / 4,890 B | 0.833 / 0.058 / 0.058 / 82.7 / 4,890 B | Completado; 3 segmentos; hash conservado. |
| Procesamiento de manuscrito DOCX, real | 648,615 B; estructura indicada arriba | 0.765 / 5.260 / 3.370 / 192.9 / 648,615 B | 3.700 / 1.622 / 1.650 / 211.0 / 648,615 B | `READY`; hash del original coincide, Markdown no vacío y su hash queda registrado. |
| OCR escaneado, sintético, OCRmyPDF/Tesseract | 66,192 B; 1 página | 0.625 / 3.648 / 2.884 / 182.1 / 784,698 B | 3.182 / 2.582 / 2.874 / 182.5 / 714,849 B | OCR real en inglés; hash original y derivado, página física y localizador de página válidos. |
| OCR mixto, sintético, OCRmyPDF/Tesseract | 76,697 B; 2 páginas | 0.630 / 2.608 / 2.823 / 182.3 / 825,635 B | 3.204 / 2.561 / 2.786 / 174.6 / 825,635 B | OCR real; original y derivado conservan dos páginas, los hashes y los localizadores son válidos. |
| Indexación FastEmbed, PDF real | 1,116,073 B; 34 páginas | 0.648 / 1.365 / 0.776 / 114.9 / 51 B | 1.259 / 0.023 / 0.050 / 115.1 / 51 B | Ambos intentos fallan `EMBEDDING_UNAVAILABLE`: caché vacío en ejecución offline; cero pasajes. **Indexación exitosa: NO MEDIDO.** |
| Docling layout, PDF real | 1,116,073 B; 34 páginas; página 1 solicitada | 0.614 / 2.027 / 2.183 / 165.8 / 1,116,124 B | 2.446 / 0.136 / 0.127 / 173.8 / 1,116,124 B | El `DocumentJob` termina por extracción Poppler, pero el layout queda `PARTIAL`: 0 páginas completadas, página 1 fallida, `layout_model_used=false`. El módulo Docling es 2.149.0, pero falta `docling-parse`; una conversión real controlada devuelve `ImportError`. **Inferencia Docling exitosa: NO MEDIDO.** |
| GROBID real, PDF de 34 páginas | 1,116,073 B; 34 páginas | 0.991 / 33.823 / 44.410 / 3,563.7 / 1,116,124 B | 4.911 / 4.696 / 4.350 / 3,561.2 / 1,116,124 B | GROBID 0.9.1-CRF real, contenedor limitado a 3,500 MiB y 2 CPU. Inicio frío del servicio: 27.773 s, PSS pico 3,175,212 KiB. Dos jobs extraen 20 referencias; hashes de entrada y TEI coinciden. Resultado bibliográfico no verificado académicamente. |

Los valores completos por observación, incluyendo RSS, inicio de cada worker, calentamiento, marcas UTC, hashes, página física, huellas y resultado, están en el [JSON bruto](./datos_brutos_ensayo_documental_2026-11-10.json). No se deben comparar estas duraciones como proporciones de mejora ni extrapolarlas a otros archivos o hardware.

## Límites, fallos y decisiones

- No había muestra escaneada real local utilizable. Los PDFs escaneado y mixto usados aquí son sintéticos, de solo 1 y 2 páginas; **no justifican cambiar límites, dividir OCR por rangos ni afirmar rendimiento representativo**. No se cambió el código o límite OCR.
- Se ejecutó OCRmyPDF/Tesseract real, pero solo con idioma inglés por disponibilidad local. OCR en español queda **NO MEDIDO**.
- En este ensayo del 10/11 FastEmbed no tenía modelo local y, con descargas deshabilitadas, el intento falló; es una observación histórica, no una medición de indexación exitosa. El ensayo posterior, sin mocks y con modelo fijado/preparado, sí midió indexación y búsqueda en muestra pequeña: [reporte y datos del 11/11](./ensayo_busqueda_semantica_2026-11-11.md). No acredita calidad ni capacidad representativa. Docling está importable, pero falta `docling-parse` (`pip install 'docling-slim[format-pdf-docling]'` es el mensaje de la excepción, no una instalación ejecutada); la extracción Poppler no demuestra que Docling haya procesado la página.
- GROBID sí ejecutó el análisis completo local. Su PSS máximo del árbol worker+servicio fue aproximadamente 3.48 GiB, y el servicio requirió más de 3 GiB durante el arranque. Esto hace que un worker de 128 MiB no sea candidato para ese trabajo según el tamaño observado. No demuestra un despliegue en la nube ni disponibilidad gratuita.
- La métrica temporal de disco mide el `TMPDIR` del worker; scratch interno del contenedor GROBID y disco/caché de PostgreSQL: **NO MEDIDO**. No se vació la caché de páginas del SO; “frío” significa proceso nuevo y, para GROBID, servicio recién iniciado, no disco frío.
- FastEmbed/Crossref/OpenAlex usan dependencias o servicios fuera del alcance local offline. DOI/Crossref y OpenAlex/PDF no se llamaron: **NO MEDIDO**. SMTP, storage cloud, proveedor cloud y operación/despliegue: **NO PROBADOS**.
- La carga de modelos, CPU/RSS, edades de cola y tiempos con archivos reales escaneados, Office representativo, corpus amplio, concurrencia y repetición estadística permanecen **NO MEDIDOS**. El ensayo no cambia modelo de 384 dimensiones, límites, política de reintentos ni concurrencia.
- El código registra `pdf_layout_engine` como `Docling 2.144.0 CPU`, mientras el módulo instalado reporta `2.149.0`; además, el metadato de distribución `docling` no está presente y `docling-parse` falta. Se deja como discrepancia/riesgo de trazabilidad para corregir cuando el motor completo esté instalado y vuelva a probarse.

## Repetición y evidencia

Comando completo (requiere las imágenes Podman locales `pgvector/pgvector:pg16` y `grobid/grobid:0.9.1-crf`; no las descarga):

```bash
/usr/bin/time -f 'BENCHMARK_ELAPSED_SECONDS=%e' ./scripts/ensayo_documental_local.sh
```

La repetición final devolvió código 0 en 177.19 s; ejecutó 13 grupos, 12 trabajos auxiliares y GROBID real. El script verifica por guardia que usa `127.0.0.1:55444/tesismcp_documental` con pgvector y borra base, `MEDIA_ROOT` y temporales al salir. La salida es sintética y metadatos de comprobación; no publica contenido de tesis. Para validar las 9 fichas Grounded se ejecutó `python3 -m core.grounding.auditoria_cli` antes de editar este informe y la matriz; resultado 9/9 y código 0. La puerta integral del proyecto se registra en la matriz al final de este corte.
