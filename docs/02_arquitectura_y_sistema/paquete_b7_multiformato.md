# B7 — Ingesta y búsqueda de documentos multiformato

**Estado al 28/10/2026:** Docling CPU para páginas digitales seleccionadas y visor HTML de tablas con navegación física. Además de la inspección directa de tres PDF locales, pasó un recorrido real de API→worker→PostgreSQL→API en un contenedor de prueba aislado. El PDF Sampieri/Mendoza (753 páginas), páginas 52–53: 2 tablas persistidas, extractos disponibles, 0 fallos de layout; el documento conserva `OCR_REQUIRED` por 10 páginas escaneadas no seleccionadas. La puerta integral de cambios recientes y la evaluación representativa del corpus siguen pendientes; esta prueba no mide precisión general.
**Base física verificada:** 52 modelos y 40 migraciones (`0001`–`0040`).  
**Propósito:** permitir que el tesista incorpore PDF, DOCX, PPTX y XLSX al corpus del proyecto, conservar el original y recuperar texto con referencias navegables propias de cada formato.

## 1. Resultado esperado

1. El titular carga un documento mediante el endpoint de fuentes existente. El backend conserva el nombre de archivo base (sin rutas), valida extensión/cabecera, aplica por defecto el límite local configurable de 100 MiB, calcula SHA-256 por bloques, conserva el original bajo almacenamiento del proyecto y encola el extractor adecuado.
2. Los trabajos se ejecutan en el worker documental existente; no se añade una cola ni un agente alternativo. Los errores quedan visibles en `DocumentJob` y `SourceDocument.extraction_state`.
3. El extractor persiste unidades estructurales en `SourceSegment`. Cada unidad tiene tipo, orden, texto/hash, método/versión y `locator_json` con coordenadas del archivo original.
4. La búsqueda/indexación semántica acepta tanto los `SourceExcerpt` PDF legados como los nuevos segmentos. Devuelve pasaje candidato, fuente, ID de segmento y localizador. Un candidato recuperado no es una cita confirmada ni valida la afirmación.
5. `SourceExcerpt.page_no` y `EvidenceLink` permanecen intactos para evidencia PDF que ya usa el flujo de citas. No se simula una página para diapositivas u hojas de cálculo.

## 2. Formatos y localizadores

| Formato | Extractor | Unidades y localizadores | Límites explícitos |
|---|---|---|---|
| PDF digital | Poppler para el documento completo; Docling CPU opcional en las páginas físicas que el usuario selecciona | Poppler conserva extractos por página. En modo `LAYOUT`, Docling reconstruye el texto y el orden visual de las páginas elegidas, y produce tablas estructuradas como Markdown más celdas, spans, coordenadas y página física en `SourceSegment`. Las páginas no seleccionadas siguen con Poppler. | Por defecto 100 MiB y 1,000 páginas. Docling admite hasta 50 páginas seleccionadas por job (`TESISMCP_MAX_PDF_LAYOUT_PAGES_PER_JOB`). Requiere revisión visual; no certifica semántica ni exactitud de cada celda. No infiere datos bibliográficos de la portada. |
| PDF escaneado o mixto | OCRmyPDF + Tesseract, con `--skip-text`, `--deskew`, `--rotate-pages` cuando está disponible `osd.traineddata` y paralelismo acotado | Se marcan páginas sin texto digital; OCR se ejecuta solo en páginas que el motor aún no puede leer, preservando páginas digitales. El usuario puede solicitar páginas físicas concretas; la copia derivada de un OCR parcial se conserva y sirve de entrada para solicitudes posteriores. Antes de OCR se comprueba que Tesseract y todos los idiomas configurados existan. El original se valida y su hash se calcula por bloques; la copia OCR conserva hash separado. La ejecución registra motor, versiones, idiomas, preprocesamiento, trabajos paralelos y timeout. | Por defecto admite hasta 1,000 páginas y 100 MiB. Cada solicitud OCR tiene un límite inicial configurable de 50 páginas escaneadas (`TESISMCP_MAX_OCR_PAGES_PER_JOB`); 50 es un guardarraíl del prototipo, no un óptimo medido. OCR usa 2 procesos internos con timeout de 1,800 s, configurables. `TESISMCP_OCR_OPTIMIZE=0` desactiva la optimización posterior del PDF para ahorrar procesamiento; puede producir copias derivadas más grandes. Un trabajo sigue usando el worker documental único. El texto puede contener errores; no reconstruye estructura de tablas ni acredita el orden de lectura. |
| DOCX | `python-docx` | Párrafo/estilo; filas de tabla con tabla, fila y celdas; referencia de imagen dentro del párrafo cuando se detecta. | No interpreta imágenes, comentarios, cambios controlados ni campos como evidencia académica. Las referencias de imagen no se someten a OCR en B7. |
| PPTX | `python-pptx` | Diapositiva/forma; filas de tablas; nombres de forma; referencia de imagen por diapositiva/forma. | No se extraen notas del presentador ni texto dentro de imágenes. Orden nativo de diapositiva/forma se conserva en secuencia. |
| XLSX | `openpyxl` | Hoja, fila, rango/celda; cada celda conserva `value_or_formula`, bandera `is_formula` y valor almacenado en caché si existe. | No se evalúan ni recalculan fórmulas. El valor cacheado puede faltar o estar desactualizado. Gráficos/formato visual no se reconstruyen como datos. Imagen anclada se registra como referencia, sin OCR. |

Los formatos Office se validan como paquetes OOXML ZIP, con límites de cantidad de miembros, tamaño expandido, tamaño por miembro y razón de compresión. El parser solo admite los tipos OOXML indicados; un ZIP arbitrario o dañado se marca fallido.

### Prioridad de calidad para libros PDF digitales

El modo predeterminado continúa siendo Poppler para texto corrido: consume menos recursos y cubre el libro completo. La opción **Estructura avanzada** aplica Docling CPU solo a páginas físicas que el tesista selecciona (máximo configurable de 50 por job); combina texto nativo, reconstrucción de tablas y orden de lectura en dos columnas. No activa OCR. Si el PDF es mixto, páginas seleccionadas sin capa digital se informan como omitidas y se procesan por el flujo OCR separado. El original y los extractos Poppler de páginas no seleccionadas se conservan.

**Prueba puntual en PDF locales (28/10/2026):** en `METODOLOGIA-DE-LA-INVESTIGACION-Sampieri-Mendoza-2018.pdf`, páginas físicas 52–53, Docling produjo tablas Markdown de 3 columnas con 14 y 10 filas totales (incluida cabecera), además de 42 y 30 celdas con estructura; `pdfplumber` también detectó esas tablas con bordes. En `dokumen.pub_research-methods-for-business-students-9nbsped-1292402725-9781292402727.pdf`, p. 34, Docling detectó una tabla de 3 columnas y 5 filas sin bordes verticales; el texto de leyenda/título quedó parcialmente corrupto y exige cotejo visual. `pdfplumber` no detectó esa tabla de forma válida. En `informe_version_reducida_IEEE.pdf`, p. 2, Docling devolvió primero la columna izquierda y luego la derecha, en el orden visual observado; Poppler intercalaba fragmentos entre columnas y solo una separación geométrica manual lo corrigió. Es una prueba sobre páginas elegidas, no un benchmark ni una garantía para otros diseños.

La carga de modelos en frío con CPU tomó alrededor de 130 s en la primera prueba aislada; las conversiones posteriores de las páginas elegidas tardaron aproximadamente 3–8 s por documento en el entorno local probado. Son tiempos observados en esta máquina, no SLA. El primer arranque debe mostrar `INITIALIZING_MODELS`; después la UI consulta el job cada 2.5 s y muestra páginas completadas, página actual, fase, tablas detectadas y errores. No se ofrece ETA porque no se ha medido de forma general. La caché Hugging Face de Docling se guarda en el volumen `tesismcp_models`, para evitar descargar pesos en cada reinicio. Docling se instala solo en la imagen del worker documental, no en el servidor web; CPU y máximo de páginas son configurables. La primera descarga de modelos requiere red.

## 3. Estados y afirmaciones

`SourceDocument.extraction_state` distingue `NOT_STARTED`, `QUEUED`, `EXTRACTED`, `OCR_REQUIRED`, `PARTIAL`, `NO_TEXT` y `FAILED`. El campo no sustituye `verification_status`: texto extraído significa contenido disponible/localizable, no metadatos bibliográficos verificados, pertinencia, revisión por pares, corrección de fórmulas ni respaldo semántico de una afirmación.

Los registros incluyen hash de entrada, preservación del original, parser y versión, cantidades estructurales y flags de capacidad. Cada segmento posee SHA-256 sobre su texto extraído (vacío en referencias visuales) y datos JSON de ubicación/metadatos. La extracción se rehace reemplazando segmentos únicamente para un trabajo pendiente de extracción; las referencias históricas del PDF continúan usando el esquema existente.

## 4. Contrato API

- `POST /api/v1/projects/{project_id}/sources/upload`: multipart `label` + `file`; ahora admite `.pdf`, `.docx`, `.pptx`, `.xlsx`; PDF acepta `pdf_text_mode=READING_ORDER|LAYOUT`; devuelve `202` cuando el trabajo queda en cola. Solo titular carga.
- `GET /api/v1/projects/{project_id}/sources/{source_id}/segments?offset=0&limit=50`: lectura paginada (límite 100) de segmentos/localizadores. Requiere acceso al proyecto y fuente del mismo proyecto.
- `POST /api/v1/projects/{project_id}/sources/{source_id}/index`: indexa extractos PDF y segmentos con texto mediante el modelo embedding ya configurado.
- `POST /api/v1/projects/{project_id}/passages/search`: devuelve candidatos con `physical_page` solamente para PDF; para Office entrega `segment_id`, `locator` y `locator_kind`.
- `GET /api/v1/projects/{project_id}/jobs/{job_id}`: expone estado/resultado/error; para PDF informa fase Poppler/Docling, páginas recorridas, página física actual (si el motor la reporta), conteo de tablas y páginas fallidas; para OCR incluye etapa, páginas solicitadas y límite. No estima tiempo restante ni avance por palabra.

**Presentación en la biblioteca:** el visor permite elegir página física para leer su extracto, muestra los localizadores de segmentos, dibuja las tablas desde `metadata.columns`/`metadata.rows` en HTML accesible y permite cargar segmentos siguientes. `column_headers_detected` distingue cabeceras detectadas de etiquetas posicionales genéricas; si `cell_structure` indica spans combinados, el visor advierte que la cuadrícula no los representa. El texto Markdown original queda disponible en un panel desplegable; si el segmento exige revisión, el aviso aparece junto a la tabla. Esto es una vista de revisión; el PDF original sigue siendo la referencia visual.

El upload conserva la ruta y nombre histórico para el PDF; `subir_pdf_pendiente` se mantiene como wrapper de compatibilidad del servicio. El trabajo PDF sigue siendo `PDF_EXTRACT`; Office usa `FORMAT_EXTRACT`. La API de manuscritos DOCX sigue siendo separada: un borrador del tesista no se transforma en fuente de investigación.

**Compatibilidad DOCX del manuscrito:** `convert_docx` usa Docling cuando su importación/extra Office está disponible; si el paquete slim no ofrece ese import, usa `python-docx` para proyectar párrafos, títulos, listas y tablas. Esta ruta no procesa texto dentro de imágenes y deja un marcador explícito. Fallos reales durante una conversión de Docling instalada siguen siendo errores visibles; no se ocultan tras el fallback.

## 5. Modelos y migraciones

- `SourceSegment`: fuente, secuencia única, tipo, localizador JSON, texto/hash, método/versión y metadatos estructurales.
- `SourcePassage`: admite exactamente uno de `excerpt` o `segment`, con restricción de base de datos. `excerpt` sigue resolviendo citas PDF históricas; `segment` permite retrieval no paginado.
- `SourceDocument`: nombre original base, estados/detalles de extracción, opciones de extracción estructural y método multiformato.
- `DocumentJob.Kind.FORMAT_EXTRACT`: trabajo de Office en cola documental actual.
- `0038_multiformat_source_segments.py`, `0039_multiformat_extraction_states.py` y `0040_source_original_filename.py`: migraciones aditivas; las filas de pasajes legados mantienen `excerpt` y `segment=NULL`.

El conteo esperado del modelo de dominio pasa de 51 a 52 modelos; migraciones de 37 a 40. El verificador de proyecto debe reflejar estos conteos basándose en el código real.

## 6. Evaluación reproducible

`backend/thesis/tests/test_fuentes_multiformato.py` genera documentos de prueba deterministas durante la ejecución para DOCX (párrafo + tabla), PPTX (diapositiva + tabla) y XLSX (hoja + valores + fórmula). Las pruebas verifican carga, hash/original, job, extracción, localizadores, búsqueda candidata, metadatos de fórmula sin recálculo, manejo OOXML inválido y permisos.

`test_sources.py` verifica extracción PDF con una o dos pasadas Poppler, un libro simulado de 500 páginas, opciones OCR, falta de idioma y OCR selectivo.

El comando `python scripts/evaluar_multiformato.py /ruta/al/corpus --output /tmp/b7.json` evalúa un corpus local elegido por el equipo y guarda nombre, extensión, MIME inferido, tamaño/hash, tiempo, versiones del parser, cantidad de páginas/segmentos, localizadores de ejemplo, fórmulas e imágenes. En PDF cuenta páginas físicas y páginas con texto digital; indica si se requiere OCR, pero no ejecuta OCR automáticamente. Los tiempos describen solo esa máquina y ese corpus. No se incluye ni redistribuye material protegido; las pruebas sintéticas no sustituyen una evaluación representativa de PDFs escaneados/mixtos reales.

No se publican cifras de rendimiento ni precisión OCR hasta ejecutar el benchmark con un conjunto representativo, autorizado y reportar su composición.

### Protocolo pendiente para calidad de extracción/OCR

1. Construir un corpus local de uso autorizado que cubra PDF digital, escaneado y mixto, además de DOCX, PPTX y XLSX. Registrar cantidad real por formato, idioma, tamaño, páginas/hojas y presencia de tablas, fórmulas e imágenes; no fijar una muestra antes de conocer el material disponible.
2. Para cada archivo, producir una referencia manual revisada: texto seleccionado, página física o localizador de Office, orden de lectura, filas/celdas de tablas y elementos que el extractor debe marcar como imagen/no textual. En OCR, conservar la transcripción de referencia de páginas seleccionadas.
3. Ejecutar el benchmark de metadatos y extracción; para OCR registrar aparte si la página requería OCR, si se procesó, si conservó el número de páginas y el texto resultante. Comparar la salida con la referencia: exactitud de localizador, cobertura de contenido, errores de caracteres/palabras para OCR y preservación de estructura tabular. Reportar fallos por archivo, no ocultarlos en un promedio.
4. Registrar motor/versión/configuración, equipo, tiempo, memoria, idioma OCR, hash del original y hash del derivado. Separar errores de parsing, ausencia de texto, OCR fallido y localizador incorrecto. Revisores humanos deben adjudicar casos dudosos.
5. Informar resultados por formato/tipo y composición exacta del corpus. No interpretar similitud textual, tiempo o éxito del proceso como precisión semántica. No incluir documentos protegidos en Git ni en reportes públicos sin permiso.

Este protocolo está preparado, pero no se ha ejecutado como evaluación de calidad. El benchmark existente y los tests sintéticos no miden precisión OCR. Los metadatos de cada ejecución llevan `quality_metric=NOT_MEASURED` y `requires_visual_review=true`; la aplicación no presenta el texto OCR como transcripción validada.

**Ejecución local observada (26/10/2026):** se ejecutó `scripts/evaluar_multiformato.py` sobre el corpus local disponible de 9 archivos, todos PDF: 971 páginas físicas y 0 fallos de archivo; 4 de los 9 PDF fueron señalados porque alguna página no tenía texto digital extraíble. El benchmark señaló posible necesidad de OCR; **no ejecutó OCR ni midió precisión**. Esta muestra no cubre DOCX/PPTX/XLSX ni se declara representativa; no sustenta cifras generales de rendimiento o calidad.

**Prueba directa del extractor estructural con documentos locales (28/10/2026):** se ejecutó `extract_structured_pdf_pages` del backend sobre cuatro páginas físicas de tres PDF de Descargas: páginas 52–53 de Sampieri/Mendoza, p. 34 de *Research Methods for Business Students* y p. 2 de un informe a dos columnas. Resultado: 3 jobs completados, 0 páginas fallidas, 3 tablas detectadas (dos en páginas 52–53 y una en p. 34), tablas de 3 columnas y celdas/localizadores serializados. Los tiempos observados fueron 22.17 s para la primera conversión de esa ejecución y 5.56 s y 2.42 s para las siguientes; no incluyen la primera descarga fría de los modelos, que en la prueba previa tomó ~130 s. El resultado confirma que la ruta del backend produce estructura y publica progreso desde `INITIALIZING_MODELS`; no verifica guardado transaccional de punta a punta, calidad general, exactitud de cada celda ni rendimiento en otra máquina. Se mantiene obligatoria la inspección visual.

## 7. Casos mínimos cubiertos

- La extracción de un PDF temporal generado con 500 páginas de texto físico conserva los 500 localizadores con una invocación Poppler real; no se reporta como una medición de rendimiento en un libro comercial escaneado.
- PDF digital sigue conservando número de página física y pipeline anterior.
- PDF sin texto pasa a `OCR_REQUIRED`; PDF mixto detecta que páginas físicas carecen de texto y habilita OCR selectivo (`--skip-text`). Original y copia OCR tienen hashes distintos.
- DOCX, PPTX y XLSX generan segmentos y localizadores distintos; tabla/celdas no se aplanan sin metadatos.
- Fórmula se conserva como expresión y no se calcula; caché se marca disponible/no disponible.
- Referencia a imagen no se presenta como texto OCR.
- El error de archivo inválido se refleja en job/extraction state; lectura de segmentos y búsqueda respetan scope del proyecto.
- La indexación reemplaza únicamente pasajes de la fuente y se mantiene idempotente; la búsqueda conserva el localizador del origen.

## 8. Decisión de extracción PDF y alternativas de análisis de diseño

La extracción se divide según el PDF: para un PDF digital se usa su capa textual nativa con Poppler, sin pasar por OCR; para un PDF escaneado/mixto se aplica OCRmyPDF + Tesseract solo donde no había texto. En tres PDFs locales se recorrieron todas las páginas para comprobar paginación: 34/34 y 40/40 tenían texto, y una tesis de 61 páginas tenía 60 con texto (la página restante quedó físicamente numerada y sin extracto). En las primeras páginas de un artículo a dos columnas, Poppler por defecto y `-layout` devolvieron resultados semejantes; `-raw` alteró espacios. Es una inspección puntual, no evaluación de contenido ni de corpus. Por ello, el modo predeterminado sigue siendo Poppler normal para texto nativo, y `-raw` queda como heurística limitada solo a las páginas OCR seleccionadas por el flujo local previo. Poppler describe `-layout` como aproximación al diseño físico y `-raw` como una opción hack que no recomienda.

OCRmyPDF + Tesseract se conserva como ruta local base porque ya está integrada con la copia derivada, OCR selectivo, idiomas locales y el worker. La ruta aplica corrección de inclinación (`--deskew`) y de orientación cardinal (`--rotate-pages`) solo si Tesseract dispone del modelo `osd`; no activa limpieza destructiva ni eliminación de fondo por defecto. OCRmyPDF advierte que la limpieza final puede quitar contenido y que ciertos preprocesamientos pueden rasterizar páginas, por lo que esas opciones no se habilitan sin revisión visual.

| Alternativa | Aporte documentado | Decisión para este bloque |
|---|---|---|
| Docling | En la prueba real reconstruyó tablas con/sin bordes verticales y ordenó una página a dos columnas. | Adoptado como ruta CPU opcional por páginas seleccionadas; no se ejecuta sobre libros completos ni se usa para OCR. La calidad sigue requiriendo revisión humana. |
| PaddleOCR PP-StructureV3 | Su guía describe recuperación de orden multicolumna, reconocimiento de tablas y salida Markdown con bloques ordenados. | Candidato para una fase específica de estructura. No está instalado ni evaluado localmente; comprobar compatibilidad, consumo y licencia del modelo concreto antes de integrarlo. |
| OCRmyPDF + Tesseract (motor actual) | OCR local, capa de texto seleccionable y opciones explícitas para rotación/inclinación. | Se conserva para reconocer texto, con preflight y preprocesamiento. No se declara reconstrucción de tablas ni lectura semántica. |

Los libros grandes se aceptan dentro de los límites configurados y se procesan mediante jobs asíncronos. Para un PDF digital de 500 páginas, extracción de texto usa una invocación Poppler y separa páginas físicas; original y verificación SHA-256 se procesan por bloques y los extractos se insertan en lotes. La salida textual del proceso y la lista de páginas permanecen en memoria durante la extracción. Para escaneos largos, OCRmyPDF puede usar varios procesos internos y timeout configurable. El worker sigue siendo serial: un OCR de cientos de páginas puede retrasar otros jobs. Ya hay seguimiento por fases/páginas en OCR y Docling, pero producción con cargas largas aún podría requerir workers/colas separados para concurrencia. Los valores de 100 MiB/1,000 páginas son topes iniciales configurables, no garantía de procesar cualquier documento con cualquier RAM disponible.

**Seguimiento actualizado (28/10/2026):** `GET /jobs/{id}` expone estado por fase. Poppler publica inicio de extracción y, cuando termina, total de páginas procesadas; no puede dar avance interno durante su invocación única. Docling publica inicialización antes de cargar modelos y luego páginas completadas/página actual; al terminar devuelve cantidad de tablas y páginas fallidas. OCR ya presenta fases, páginas y progreso de estructura. El frontend consulta cada 2.5 segundos y muestra las alertas; no calcula tiempo restante. El worker continúa serial.

**Comprobación técnica local (28/10/2026):** OCRmyPDF 17.13.0 + Tesseract 5.5.0 procesaron un PDF temporal de una página, en español, una columna y con inclinación sintética de 0.7°. El resultado conservó una página y reconoció cuatro frases seleccionadas; registró `deskew`, `rotate-pages`, idiomas `spa+eng`, dos procesos y la marca `NOT_MEASURED`. Es un smoke test sintético, no una métrica de exactitud ni una evaluación representativa.

Una prueba técnica con PDF temporal controlado comprueba el funcionamiento del proceso, no sustituye la evaluación con un corpus autorizado y adjudicado. Para afirmar calidad se requiere referencia humana y reporte de CER/WER, cobertura, localizadores y fallos por archivo según el protocolo anterior.

Documentación primaria revisada: [opciones y cautelas de OCRmyPDF](https://ocrmypdf.readthedocs.io/en/latest/cookbook.html), [opciones de `pdftotext` en Poppler](https://manpages.debian.org/bookworm/poppler-utils/pdftotext.1.en.html), [OCR de Docling](https://docling-project.github.io/docling/concepts/OCR/), [opciones de diseño/tablas de Docling](https://docling-project.github.io/docling/usage/advanced_options/), [PP-StructureV3](https://github.com/PaddlePaddle/PaddleOCR/blob/main/docs/version3.x/pipeline_usage/PP-StructureV3.en.md) y [licencia del código PaddleOCR](https://github.com/PaddlePaddle/PaddleOCR/blob/main/LICENSE). Una licencia del repositorio de código no sustituye revisar las condiciones de los pesos concretos que se descarguen.

## 9. Fuera de alcance / trabajo futuro

- OCR de imágenes insertadas en DOCX/PPTX/XLSX, extracción de notas del presentador, figuras/gráficos con semántica y fórmulas recalculadas.
- Validación estadística de precisión de tablas/orden con corpus adjudicado, tablas complejas, fórmulas e imágenes; el modo Docling genera propuestas estructuradas y requiere cotejo humano.
- Generación de respuesta narrativa fundamentada sobre el corpus, comprobación de citas, evaluación semántica de afirmaciones o escritura automática de tesis. B7 habilita segmentos recuperables para esos flujos; no los implementa.
- OCR semántico/de diseño en nube, worker/cola documental separados para concurrencia (el seguimiento local por fase/página sí está implementado), Scopus/WoS API, concesiones/licencias y acceso público al almacenamiento.

## 10. Verificación de cierre

**Puerta integral ejecutada el 26/10/2026:** `TESISMCP_DB_CONTAINER=tesismcp-local-pg ./scripts/verificar_podman.sh` → `exit code 0`; **7/7** comprobaciones; duración total **381.76 s**. Resultados informados: auditoría grounded, chequeo Django, consistencia de migraciones, suite pytest completa (**362.49 s**), higiene de repositorio, consistencia doc-código y auditoría adversaria, todas aprobadas. El benchmark local descrito arriba es evidencia separada de esta puerta. Veredicto: `[APROBADO_CON_EVIDENCIA / EXIT_CODE_0]`. Este resultado no demuestra precisión OCR científica, rendimiento general, representatividad del corpus ni validez académica de los documentos recuperados.
