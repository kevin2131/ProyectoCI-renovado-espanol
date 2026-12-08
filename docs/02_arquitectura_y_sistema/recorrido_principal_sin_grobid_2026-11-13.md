# Recorrido principal de TesisMCP sin GROBID

**Corte:** 13 de noviembre de 2026.  
**Rama inspeccionada:** `codex/bibliography-extractor-ab`.  
**Resultado:** **PARCIALMENTE**. El procesamiento documental local probado (extracción, OCR e indexado) no requiere GROBID. Las pruebas del recorrido académico posterior cubren API/servicios por separado; no quedó una sesión única de navegador que recorra desde login hasta exportación. La operación documental en nube sigue sin probarse.

## Alcance y decisión

Se inspeccionaron el árbol y el código vigente con cambios locales sin commit. Se conservaron. La auditoría Grounded se ejecutó antes de escribir este informe. No se editaron código ni configuraciones.

GROBID ya es una acción explícita y opcional: la interfaz la denomina «Comparar con GROBID», las rutas ordinarias de extracción/OCR/indexado/búsqueda no la invocan y Compose solo define el servicio bajo el perfil `grobid`. No hace falta una refactorización para sacarlo del recorrido principal. Si alguien encola expresamente un trabajo GROBID y el servicio no está disponible, ese trabajo individual puede fallar; esto no bloquea los otros tipos de trabajo.

## Mapa de GROBID

| Capa | Comportamiento vigente | Evidencia |
|---|---|---|
| Despliegue local | Servicio Compose con perfil `grobid`; no figura como dependencia de `web` ni `worker`. La URL se configura, pero se usa solo al procesar el tipo de trabajo correspondiente. | [`compose.yaml`](../../compose.yaml#L28), [`compose.yaml`](../../compose.yaml#L36) |
| Interfaz | En la biblioteca, «Comparar con GROBID» encola el análisis y «Ver análisis GROBID previo» consulta el resultado. Son botones separados de «Analizar referencias (Poppler local)», «Indexar pasajes» y «Ver extractos / pasajes». | [`PantallaBiblioteca.tsx`](../../TesisMCP/src/funcionalidades/biblioteca/PantallaBiblioteca.tsx#L918), [`PantallaBiblioteca.tsx`](../../TesisMCP/src/funcionalidades/biblioteca/PantallaBiblioteca.tsx#L930) |
| API | `POST/GET /projects/{id}/sources/{source_id}/grobid`; otras rutas encolan bibliografía, OCR e indexación o buscan pasajes sin llamar a esa ruta. | [`rutas_evidencia.py`](../../backend/thesis/api/rutas_evidencia.py#L48) |
| Trabajo/servicio | `DocumentJob.Kind.GROBID` despacha a `analyze_fuente_grobid`; este exige PDF con texto y llama al cliente HTTP local. La URL inaccesible produce error solo cuando se ejecuta ese trabajo. | [`trabajos_documentales.py`](../../backend/thesis/servicios/trabajos_documentales.py#L296), [`grobid.py`](../../backend/thesis/servicios/grobid.py#L47), [`integraciones/grobid.py`](../../backend/thesis/integraciones/grobid.py#L16) |
| Persistencia | `SourceGrobidAnalysis` conserva hash del PDF, hash y XML TEI, título, autores y referencias extraídos. El análisis es automático y no cambia el estado de verificación de la fuente. | [`fuentes.py`](../../backend/thesis/models/fuentes.py#L182), [`backend/README.md`](../../backend/README.md#L197) |

La prueba existente [`test_worker_allowed_kinds_leave_other_queues_untouched`](../../backend/thesis/tests/test_trabajos_documentales.py#L405) verifica que un worker limitado a `INDEX` procese el indexado, no llame al analizador GROBID y deje el trabajo GROBID en cola. La prueba usa un doble para la llamada que debe estar ausente: sirve como guardia de despacho, no como evidencia de extracción documental real. No hizo falta añadir otra guardia.

## Recorrido y evidencia disponible

| Paso del tesista | Herramienta/capa | Resultado observado | Límite de la evidencia |
|---|---|---|---|
| Iniciar sesión y crear proyecto | API Django con sesión/CSRF; pruebas `test_real_web_session_login_create_and_logout_with_csrf` y `test_project_list_filters_membership_and_returns_role_per_project` | Las pruebas de integración cubren login, CSRF, creación/listado y aislamiento por rol. | No se observó la interfaz React en un navegador en este corte. |
| Incorporar un PDF | API de carga de fuentes | `test_upload_audited_pdf_and_reject_cross_project_access` carga un PDF local permitido por API y ejecuta el worker de extracción. | La carga y extracción API están cubiertas por una prueba, no enlazadas a la prueba de búsqueda/cita en la misma sesión. |
| Extraer texto y página física | Poppler (`pdfinfo`/`pdftotext`) | En ensayo local aislado, el PDF académico local tenía 34 páginas físicas y texto en las 34; el trabajo `PDF_EXTRACT` terminó `SUCCEEDED`. SHA-256 original/base/almacenamiento coincidió y se registraron 34 extractos con páginas físicas. | Una muestra documental real; no prueba exactitud general en diseños variados. El documento se procesó localmente y no se envió a servicios externos. |
| Indexar | FastEmbed local + PostgreSQL/pgvector | `INDEX` terminó `SUCCEEDED`: 114 pasajes, modelo `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`; verificaciones de hash y páginas pasaron. | El ensayo de este corte probó indexación real, pero no ejecutó una consulta semántica en la misma corrida. La prueba unitaria de búsqueda pgvector usa vectores simulados y no se cuenta como prueba de embedding real. |
| PDF que requiere OCR | OCRmyPDF/Tesseract local | PDF sintético escaneado de 1 página: sin texto digital; `PDF_EXTRACT` indicó `OCR_REQUIRED`; trabajo OCR `SUCCEEDED`, conservando hash original, hash derivado y conteo/localizadores físicos. PDF mixto sintético de 2 páginas: una página digital y una con imagen; OCR concluyó y las comprobaciones de hash y paginación pasaron. | Prueba sintética de una página escaneada y una mixta; no mide legibilidad, precisión del OCR ni carga real de lotes grandes. |
| Buscar un pasaje desde una afirmación | API de búsqueda y pgvector | La ruta de código es independiente de GROBID y devuelve texto, localizador, hash y distancia como candidatos. | No se obtuvo una consulta semántica integrada con el índice recién generado en este corte. `supports_claim_verified` es falso por contrato; similitud no demuestra apoyo científico. |
| Preparar cita | Editor de capítulo y manifiesto IEEE | Pruebas cubren marcas de cita, snapshots de metadatos y exportación IEEE. | No se siguió desde el resultado de búsqueda a una cita de ese mismo pasaje en una sesión de producto. |
| Vincular y revisar evidencia | Persistencia de extracto/cita y decisión del asesor | Prueba de integración guarda un candidato, mantiene identidad/verificación separadas y registra la decisión `SUPPORTS` del asesor en una nueva revisión. | El extracto usado por esa prueba se crea en la base de test; no proviene del PDF indexado en el ensayo documental. |
| Enviar capítulo, asesorar y exportar | Servicios/API de capítulo y exportación DOCX | Pruebas cubren envío, snapshot, permisos del asesor, aprobación, descarga API y contenido del DOCX. | Verificación funcional automatizada de API/servicio, no una interacción de navegador del tesista y asesor. |

### Corrida documental local sin GROBID

El JSON [`datos_brutos_recorrido_sin_grobid_2026-11-13.json`](./datos_brutos_recorrido_sin_grobid_2026-11-13.json) conserva el inventario y los resultados. Se usó PostgreSQL/pgvector temporal en contenedor con datos en `tmpfs`; la base, medios y temporales se eliminaron al terminar. `grobid_available=false`; el grupo GROBID figura `NO MEDIDO` porque no se configuró ni arrancó contenedor. GROBID no fue llamado durante `PDF_EXTRACT`, `OCR` o `INDEX`.

La corrida incluyó un caso adicional de Docling sobre PDF real: el job terminó `SUCCEEDED`, pero `layout_requested_pages_completed=false`; por tanto, la validación completa de disposición avanzada falló. No es requisito de la ruta básica Poppler/indexado y no se usa como éxito de esta.

## Capacidades de GROBID y alternativas

| Capacidad/salida de GROBID | ¿Necesaria para recorrido principal? | Alternativa actual | Pendiente o límite demostrado |
|---|---|---|---|
| Texto por página y página física | No | Poppler para PDF digital; OCR opcional para imágenes; el ensayo conserva página física y hashes. | OCR y extracción necesitan evaluación por más formatos y calidades. GROBID tampoco se usa como buscador de pasajes del producto. |
| Embeddings, índice y búsqueda de pasajes | No | FastEmbed + pgvector, con trabajos `INDEX` y búsqueda separados de GROBID. | La búsqueda real no se probó integrada al PDF recién indexado en esta corrida. |
| Título/autores del artículo | No para extraer/buscar/citar un pasaje; sí puede facilitar catalogación | El producto importa registros aportados por el usuario desde archivos bibliográficos y Zotero; el cotejo por DOI/Crossref puede aportar otro registro; el extractor local ofrece candidatos. | No se encontró un formulario de captura manual completa de metadatos. La ruta local tiene errores de campos; ni GROBID ni Crossref verifican portada por sí solos. Los datos importados requieren revisión humana. |
| Referencias bibliográficas dentro del artículo | No para recuperar pasajes de apoyo; sí es una función auxiliar de bibliografía | Extractor local Poppler/reglas y fallback `pdfplumber`; cotejo DOI/Crossref para referencias candidatas; importación manual/bibliográfica. | No equivalentes generales ni campos garantizados. DOI/Crossref no reconstruye automáticamente referencias sin identificador; una coincidencia no certifica la cita. |
| TEI | No en el flujo de evidencia/capítulo actual | No hay alternativa equivalente de estructura TEI en el flujo local de bibliografía. | Solo GROBID produce y persiste TEI. Se conserva su ruta, modelo y XML histórico para inspección/comparación futuras. |
| Extracción estructurada de referencias/metadatos | No para flujo principal | Extractor local genera candidatos con procedencia; DOI y entrada manual ayudan parcialmente. | El informe de evaluación local documenta resultados mixtos y mantiene la salida como no verificada. No usar candidatos como bibliografía correcta sin revisión. |

El [informe por etapas](./ensayo_bibliografia_local_2026-11-12.md) compara cuatro PDFs con alcances gold diferentes: ARIA y UDEP exhaustivos, CogWriter con diez referencias muestreadas y UCV con seis referencias holdout. En ese conjunto, el extractor local ubicó 20/20 y 43/43 anclas en ARIA/UDEP, pero siete entradas UDEP unían dos referencias; en ARIA 14 de 20 títulos gold no aparecían en el campo `title`. GROBID ubicó 14/20 y 40/43 anclas en ARIA/UDEP y tuvo campos más completos en algunos resultados. En CogWriter localizó 6/10 anclas con cuatro citas completas idénticas; GROBID localizó 8/10 y ninguna de esas diez citas completas fue idéntica. Son resultados de ese corpus, no garantías de precisión ni evidencia de superioridad general.

El mismo informe especifica que el cotejo DOI/Crossref consulta cadenas candidatas y conserva registros como candidatos sin verificación humana; el PDF no se envía a Crossref. Los archivos RIS/BibTeX/CSV aportados por el usuario y la importación de Zotero pueden cubrir catalogación puntual, pero no sustituyen extracción/revisión a escala ni generan TEI.

## Experiencia de uso observada en el código

La biblioteca separa pestañas «Fuentes» y «Pasajes». Para acotar la búsqueda, el tesista selecciona fuentes en la lista y cambia de pestaña. Las tarjetas de resultados muestran página física, texto, hash y distancia, pero no título visible de la fuente ni un botón que lleve ese pasaje al compositor de cita/evidencia. Luego, la auditoría de evidencia de citas aparece en otra pantalla. Esto añade navegación y deja al usuario reconciliar manualmente fuente, pasaje y afirmación. La similitud se presenta como candidato no evaluado semánticamente, lo cual es correcto.

Propuestas para otro corte, sin cambios en este:

1. Mostrar título/etiqueta de fuente en cada resultado y permitir abrir su extracto en la página física indicada.
2. Añadir acción explícita «Vincular a afirmación/cita» que conserve `source_id`, `excerpt_id`, página y rango seleccionado; no marcarla como apoyo verificado automáticamente.
3. Mantener una navegación de retorno desde cita/evidencia a la búsqueda y a la afirmación, con estados distintos para candidato, revisión del asesor y verificación bibliográfica.

## Viabilidad cloud de este recorrido

**No demostrada en nube.** El documento de adaptación registra un piloto sintético Pages→API→Neon con sesión/proyecto y persistencia básica, pero no acredita carga, worker documental, extracción PDF, OCR, FastEmbed/pgvector, vínculo de evidencia, revisión ni exportación en despliegue. Esta conclusión coincide con la sección de pendientes del [plan cloud](./plan_adaptacion_nube_costo_cero_2026-11-09.md).

Para admitir el recorrido se requiere probar en el proveedor elegido: persistencia durable y privada de binarios; ejecución y señalización del worker que procese `PDF_EXTRACT`, `OCR` e `INDEX`; disponibilidad del modelo FastEmbed y límites de memoria/tiempo; PostgreSQL/pgvector y aislamiento; exportación DOCX; correo/alta si el recorrido lo requiere; y copia/restauración conjunta de DB y archivos. El documento actual marca worker documental cloud, SMTP externo, restauración remota y carga representativa como pendientes o no medidos. Las cuotas publicadas no prueban elegibilidad de la cuenta, persistencia, capacidad ni costo total. No se desplegó, habilitó facturación ni subió documento.

No se añadió IA ni integración MCP en este corte. MCP no implica por sí mismo un modelo gratuito; su eventual conexión requiere decidir por separado proveedor, credenciales, privacidad y costo.

## Fallos de arnés API y criterio de conteo

Tres intentos previos de un arnés HTTP compuesto fallaron antes de completar el flujo de producto: `ModuleNotFoundError: No module named 'config'` (ruta de Python del arnés); luego `ModuleNotFoundError: No module named 'reportlab'` (dependencia ausente en el virtualenv); después `DisallowedHost` para `testserver` (host de prueba no permitido). Son fallos del arnés y no evidencia de fallo o éxito del producto. Hubo un intento adicional con host corregido, pero no quedó un JSON de recorrido durable; por rigor no se contabiliza como E2E exitoso. Los tracebacks se observaron antes de intentar cada corrección.

La primera preparación del DoD también invocó `python3 backend/manage.py migrate --noinput` con el Python del sistema y falló antes de conectar: `ModuleNotFoundError: No module named 'django'`. Se preservó la salida; las siguientes ejecuciones usaron el `.venv` del proyecto y una base temporal.

Por lo tanto, la respuesta a «¿funciona el recorrido principal de principio a fin?» es **PARCIALMENTE**: las etapas de procesamiento local probadas no necesitan GROBID, y las etapas académicas posteriores cuentan con pruebas de integración independientes; falta cerrar la cadena en una sesión única y en navegador. No se deben presentar los tests con datos/vector simulado como demostración de extracción real.

## Recomendación

Mantener GROBID como herramienta avanzada, explícita y opcional para comparación bibliográfica/TEI; no incluirla como dependencia del recorrido principal. No retirarla todavía: conserva una salida TEI diferente y el corpus evaluado muestra fortalezas en algunos campos y documentos, aunque también omisiones. Reconsiderar su rol tras completar una prueba E2E de navegador sin GROBID, una prueba cloud del worker con almacenamiento/modelo durables y una evaluación bibliográfica ampliada con gold y revisión independiente.

## Evidencia de verificación

| Comando | Tiempo | Salida | Alcance |
|---|---:|---:|---|
| `python3 -m core.grounding.auditoria_cli` (repetición final tras documentar) | 8.51 s | 0 | 9/9 PDFs auditados. La ejecución obligatoria anterior a escribir también pasó 9/9 con salida 0; su duración no se conservó. |
| `python scripts/ensayo_documental.py` en runner local con PostgreSQL temporal/pgvector | 230.92 s | 0 | Extracción, OCR e indexación; GROBID no disponible ni invocado. La migración de preparación de ese runner tomó 55.82 s y terminó con 0. |
| `.venv/bin/python backend/manage.py migrate --noinput` (preparación literal del DoD) | 18.84 s | 0 | Aplicada solo a la base temporal en `tmpfs`, eliminada al finalizar. |
| `python3 scripts/verificar_proyecto.py` (invocación literal, PostgreSQL temporal) | 516.93 s | 0 | 8/8 controles; pytest 316 pasaron; auditoría Grounded 9/9; 127 Markdown con cero enlaces rotos. **`[APROBADO_CON_EVIDENCIA / EXIT_CODE_0]`**. |

El DoD se corrió además una vez con `.venv/bin/python scripts/verificar_proyecto.py` (453.14 s, salida 0, 316 pruebas); se repitió con la invocación literal requerida. `migrate --check` consultó el alias `default` apuntado al mismo PostgreSQL temporal; no se conectó ni modificó la base activa.
