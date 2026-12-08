# Guía de continuidad del backend

> **Estado del código al 08/11/2026:** la carpeta madre `main` incorporó cuentas por invitación, recuperación, Axes, rutas del frontend y migraciones `0050`–`0051`; esa puerta histórica pasó 8/8 controles y 260 pruebas en una base aislada. **Actualización 10/11/2026:** migraciones hasta `0055` en el árbol; recuperación e invitaciones administrativas usan el outbox PostgreSQL, con token de invitación cifrado y estados visibles en Django Admin. La base local activa solo tiene la evidencia histórica de migraciones hasta `0049`: no atribuirle el estado de la base desechable. SMTP externo y despliegue público siguen pendientes. Ver [registro de integración](../07_desarrollo_prototipo/registro_integracion_main_2026-11-08.md). Los párrafos de operación local fechados antes de este corte permanecen como historial.


**Alcance del prototipo acordado:** detener el recorrido antes de elaborar y aplicar instrumentos. P30–P32 no son obligatorios para la demostración; P26/P27 mencionan instrumentos previstos y deben decidirse en el recorrido concreto. Conservar pasos disponibles y recorridos editables, sin afirmar que se completa toda la tesis. IEEE es el estilo priorizado para el piloto; APA 7 sigue admitido por compatibilidad histórica. La web usa sesión Django y exige CSRF; las cuentas nuevas se crean por invitación administrativa, sin registro público. Recuperación e invitaciones guardan eventos en outbox y se envían después de responder; las pruebas locales no verifican SMTP externo ni el despliegue del worker.
**Estado operativo local tras la reparación:** la base `tesismcp` de `tesismcp-local-pg` recibió `0024`–`0048` después de respaldar DB+media, restaurar en aislamiento y ensayar ambas actualizaciones. El registro B10 conserva la evidencia de cada corte. `migrate --check`, `manage.py check`, lectura de datos/media y comparación de filas previas pasaron tras `0048`; el backend local responde en `127.0.0.1:8000/health/`. B10 y el producto siguen abiertos. Consultar el [registro B10](./paquete_b10_operacion_local_y_despliegue.md) para comandos y límites.

**Actualizada:** 07/11/2026
**Propósito:** que el equipo y el siguiente agente sepan qué está realmente implementado, cuál fue el último avance y qué hacer después sin repetir bloques.  
**Fuente de verdad:** código y migraciones vigentes; este documento resume su estado para navegación. B3.1–B3.6, B4.1–B4.5, B6.1–B6.4, B7 y B8.1–B8.4 están verificados. B8 pasó puerta integral 7/7, total 479.66 s, pytest 457.26 s, exit code 0 el 26/10/2026. B9 se evaluó: búsqueda asistida manual vigente; conectores Scopus/WoS API condicionados a autorización y caso de uso, sin implementación activa. B10 sigue parcial: backup conjunto DB+media, restore aislado y actualización de la base activa hasta `0048` están documentados; faltan periodicidad/retención, copia independiente y configuración de despliegue. La puerta BYOA posterior pasó 8/8 con 227 pruebas; OAuth real Zotero requiere credenciales externas no disponibles.

**Cierre de reparación operativa local:** la puerta posterior a BYOA pasó dos ejecuciones consecutivas 8/8 y 227 pruebas; el comando directo `python3 scripts/verificar_proyecto.py` terminó en 386.76 s con exit code 0 (pytest 371.54 s). El [registro B10](./paquete_b10_operacion_local_y_despliegue.md) contiene backup, restauración, migraciones, evidencia y pendientes. B10 completo permanece abierto.

**Organización del código:** la API agrupa operaciones en `backend/thesis/api/routes_*.py` y contratos en `schemas.py`; `projects.py` conserva la fachada y el orden de registro. Se extrajeron funciones de presentación de capítulos, recorridos, trabajos IA y fuentes a módulos `*_serialization.py`; las funciones anteriores siguen disponibles en los servicios de origen. Esta reorganización no altera por sí sola funcionalidades, persistencia ni rendimiento. Las consultas de capítulos están en `chapter_queries.py`, el envío transaccional íntegro en `chapter_submission.py`, el contexto de IA en `ai_job_context.py` y las decisiones de propuestas en `ai_proposal_decisions.py`; `steps.py` y `ai_jobs.py` conservan sus nombres públicos anteriores. El guardado de pasos, el cuerpo del envío y los borradores de recorridos todavía contienen funciones extensas; dividirlas internamente requiere verificar sus transacciones y concurrencia, no solo mover líneas. La validación y la ejecución de tareas personalizadas se encuentran respectivamente en `workflow_validation.py` y `workflow_execution.py`, reexportadas desde `workflows.py`; sus funciones y transacciones conservan el comportamiento anterior.

## BYOA local: tres adaptadores CLI y conexión desde la UI (corte 28/10/2026)

El código añade `AgentConnection` (por proyecto), credenciales de conector y MCP revocables, `AIGenerationJob.execution_mode` (`SERVER`/`BYOA`), leases de 300 s, eventos de progreso, procedencia y validación de salida antes de dejar una propuesta en `PENDING_ACCEPTANCE`. Migraciones BYOA: `0045`–`0048`; el modelo conserva 59 entidades Django y el verificador espera 48 migraciones. `0048` registra las opciones de runtime nuevas y no crea tablas. El worker server-side solo reclama jobs `SERVER`.

El runtime se selecciona mediante `AgentRuntimeAdapter` y un registro en `backend/thesis/entornos_agente/`; hoy hay adaptadores para Antigravity CLI, OpenAI Codex CLI y OpenCode CLI. El comando es `python backend/manage.py run_byoa_connector`; requiere tokens emitidos por `POST /api/v1/integrations/agents` y la CLI elegida instalada y autenticada. Codex se ejecuta con su configuración de usuario ignorada, conserva la autenticación local y recibe un MCP temporal; OpenCode recibe una configuración inline temporal y una política de denegación general con permiso para el servidor MCP acotado. El frontend permite crear/revocar la conexión y seleccionar BYOA para la generación. Los adaptadores tienen pruebas de contrato, pero no se probó una ejecución real autenticada, cuotas ni modelo. La CLI Codex local es distinta de la sesión de ChatGPT. No llamar “universal” al soporte: cada runtime futuro requiere adaptador propio. Ver [contrato BYOA](./contrato_conector_byoa.md), [arquitectura BYOA](./arquitectura_byoa_api_mcp.md) y la sección del [README backend](../../backend/README.md).

## Sesión web, cuentas y configuración IA

`backend/config/vistas_autenticacion.py` ofrece consulta de sesión, inicio y cierre de sesión con autenticación Django por correo y cookie de sesión. El cliente solicita primero CSRF en `GET /api/v1/auth/session/`; para iniciar/cerrar envía el token en `X-CSRFToken` y conserva cookies. `backend/config/vistas_cuentas.py` añade invitación administrativa de un solo uso, revocación, recuperación de contraseña, verificación de buzón y límites compartidos de recuperación en PostgreSQL. No hay registro público ni CORS; la web debe usar mismo origen/proxy en desarrollo. Axes conserva la protección del login JSON y Django Admin. El correo usa `TESISMCP_EMAIL_*`; `compose.local.yaml` añade Mailpit solo al entorno local, y el Compose base falla cerrado si falta configuración de producción. El worker consume el outbox después de responder; para invitaciones, `201` significa persistencia en cola, `503` significa aceptación durable no confirmada, y el panel Admin muestra el estado. SMTP externo y despliegue del worker no se probaron. El modelo de IA acordado sigue BYOA: el cliente del usuario ejecuta la IA y llama al servidor MCP; el backend determinista valida y persiste. B5.1 mantiene aparte una vía opcional de jobs que llama desde servidor a Gemini y está deshabilitada por defecto; su credencial/llamada real no se verificó. Compose no inyecta la clave de Gemini en `web` por defecto ni la requiere para BYOA.

## 1. En qué punto estamos

El backend ya tiene una base amplia: Django + Django Ninja + PostgreSQL/pgvector; P01–P32; recorridos editables/versionados; jobs de IA y worker; documentos canónicos por capítulo; revisión/aprobación por snapshot y exportación DOCX congelada. B3.1–B3.6 cubren importaciones manuales, búsqueda abierta/peruana, estrategias versionadas, selección y procedencia de candidatos, y decisiones humanas sobre posibles duplicados.

**Último corte integral:** 59 modelos y 48 migraciones (`0001`–`0048`); `TESISMCP_DB_CONTAINER=tesismcp-local-pg ./scripts/verificar_podman.sh` aprobó 8/8 controles y 227 pruebas, en 420.37 s, exit code 0. La migración `0048` se ensayó en restauración aislada, se aplicó a la base activa y pasó `migrate --check`; se preservaron 70 tablas previas y se leyeron 15 proyectos, 25 fuentes y nueve archivos. Totales metodológicos: 32 pasos, 34 herramientas MCP y 35 prompts. Esta puerta no acredita una ejecución real de los tres runtimes CLI.

**Cambio prioritario posterior (28/10/2026):** `0049_reviewcomment_stable_block_anchors` añade anclas por bloque/segmento para observaciones nuevas de snapshots canónicos; el historial previo permanece intacto. Se aplicó a la base local después de un backup DB+media y restauración aislada verificada (`backup-20261028T200156Z-f1a2a0c0`). La puerta integral posterior pasó 8/8 con 231 pruebas, 375.02 s y exit code 0. La compilación frontend pasó. No se hizo una sesión visual autenticada en navegador.

## 2. Bloques ya cubiertos

| Bloque | Resultado actual | Límite que sigue vigente |
|---|---|---|
| B1.1 | `ChapterSnapshot` inmutable, manifest/procedencia, consulta autorizada y envío transaccional. | No congela automáticamente evidencia que no está en el manifest implementado. |
| B1.2 | Comentarios, decisiones y aprobaciones nuevas ancladas al snapshot; historial legado preservado. | Código y base local incluyen anclas por bloque/segmento en 0049; verificación automatizada aprobada, inspección manual autenticada del navegador aún sin evidencia. |
| B1.3 | DOCX separado para el snapshot actualmente aprobado. | No es certificación UTP, no prueba citas ni mantiene campos Zotero vivos. |
| B1+B2.1/B2.2 | Texto P05/P29 materializado y documento canónico por capítulo con árbol JSON versionado. | Ida/vuelta real con el frontend no se ha probado; tablas/figuras no forman parte del árbol v1; B4 sí añade marcas de cita estructuradas. |
| B1+B2.3 | Preview `REPLACE_DOCUMENT` y aceptación explícita de P05/P29 usando versión/hash; solo esas salidas se aplican al documento. | No verificar verdad académica/citas. Otros pasos y `USR_...` no se aplican al árbol. |
| B5/B5.1 | Recorridos/prompts configurables, tareas `USR_...`, trabajos de generación, aceptación/rechazo, worker y adaptador Gemini. | No hay llamada Gemini real comprobada; requiere credencial de servidor. |
| B6.1 | Lotes de trabajos IA con consulta agregada y cancelación de trabajos aún `QUEUED`. | Cada salida sigue siendo propuesta independiente; no incluye síntesis ni escritura al documento. |
| B6.2 | Reclamo atómico, concurrencia por hilos dentro de un solo proceso con límite configurable y recuperación conservadora de jobs abandonados. | Verificado por puerta integral 7/7; el gasto monetario no queda limitado por este control. B6.3/B6.4 se implementan en este corte. |
| B6.3 | Síntesis de 2–8 outputs `SUCCEEDED` del mismo lote; snapshot/hash, referencias a `task_id`, validación estricta, decisión auxiliar del titular y worker B6 compartido. | Implementado y verificado por puerta integral 7/7; no se incorpora a capítulos ni convierte outputs en aprobaciones. Ver [paquete B6.3](./paquete_b6_3_sintesis_trazable.md). |
| B6.4 | Invitaciones temporales a cuentas activas para tarea y fuentes específicas; respuesta textual append-only y descarga solo de PDFs compartidos con SHA verificado. | Implementado y verificado por puerta integral 7/7; no hay envío de correo, alta de cuenta, carga invitada, acceso global ni aprobación. Ver [paquete B6.4](./paquete_b6_4_invitaciones_apoyo.md). |
| B7 | Carga PDF/DOCX/PPTX/XLSX; `SourceSegment` y localizadores nativos; búsqueda junto a pasajes PDF; OCR selectivo; modos PDF `READING_ORDER`/`LAYOUT` y selección de páginas acotada. | El 28/10 pasó un recorrido API→worker→PostgreSQL→API en contenedor aislado: PDF de 753 páginas, selección 52–53, 2 tablas persistidas y consultables, progreso `COMPLETED`, 0 fallos estructurales; 10 páginas escaneadas conservaron `OCR_REQUIRED`. La puerta integral de cambios recientes se difiere. Falta evaluación representativa con corpus autorizado; no incluye OCR de imágenes Office ni recálculo XLSX. Ver [paquete B7](./paquete_b7_multiformato.md). |
| B8.1 | Ingesta CSV UTF-8/XLSX, historial de originales/hash, esquema observado, acceso autenticado, idempotencia y descarga verificada. | Implementado y verificado; puerta 7/7, 383.36 s, exit code 0; pruebas focales 8/8. El alcance B8.1 no transforma valores; las recetas tabulares se documentan por separado en B8.2. Ver [paquete B8](./paquete_b8_datos_figuras.md). |
| B8.2 | Recetas declarativas versionadas, proyección/filtros/orden/límite, salida tabular con hash de entrada/spec/resultado; sin código libre ni análisis inferencial. | Implementado y verificado; puerta 7/7, 432.35 s, exit code 0. No inserta ni congela tablas en el manuscrito. Ver paquete B8. |
| B8.3 | Figuras BAR/LINE/SCATTER PNG desde tabla exacta; hashes, versión de renderer, texto alternativo, preview verificado, control de truncamiento e inmutabilidad. | Implementado y verificado por puerta integral 7/7. No admite inferencia, fechas, multi-series ni validez científica automática. |
| B8.4 | Bloques v2 de tabla/figura, comprobación de proyecto/hash al guardar, manifest incluido en el hash del snapshot y render DOCX aprobado desde versiones inmutables. | Implementado y verificado por puerta integral 7/7. El borrador general conserva su contrato; no hay exportación PDF. Ver [paquete B8](./paquete_b8_datos_figuras.md). |
| B4.1–B4.5 | Citas canónicas, manifest congelado, IEEE preliminar, evidencia y revisión humana, reemplazo con decisión, OAuth Zotero de solo lectura. | Ver [detalle B4](./implementacion_b4_citas_ieee_zotero.md). Falta configuración y prueba OAuth real; formato IEEE completo por tipo; no hay juicio automático de pertinencia. P20 admite IEEE y conserva APA 7 por compatibilidad; los recorridos publicados no se reescriben. |
| B3.1 | `SourceDocument` identifica proveedor y registro; conserva el hash del archivo de importación, actor, resumen y publicación/revista; no almacena el original RIS/BibTeX/CSV. Migración `0027` mantiene los registros previos. | Las fuentes candidatas enviadas por el cliente no son comprobadas de nuevo contra el proveedor. |
| B3.2 | Importación manual de RIS, BibTeX y CSV; `SCOPUS`, `WOS` u `OTHER`; idempotencia y posibles duplicados por DOI/título. | Los metadatos entran como no verificados; no se descargan PDFs ni se fusionan duplicados automáticamente. |
| B3.3 | Búsqueda peruana ALICIA/artículos expuesta en HTTP con clasificación y nivel `METADATA_ONLY`. | El dato presentado al endpoint de selección no se reconsulta ni valida automáticamente. |
| B3.4 | `SearchStrategy` crea series versionadas e inmutables; `SearchExecution` registra declaración manual, versión, actor, fecha, cantidad opcional y notas. Owner escribe; miembros leen; URL HTTPS y dominios Scopus/WoS validados. | No hay ejecución automática de bases licenciadas, prueba del acceso, adjunto de exportación ni enlace automático entre importación bibliográfica y ejecución. |
| B3.5 | Endpoint de selección de candidatos con `metadata_origin` y estado `UNVERIFIED_METADATA`, reporte de posibles duplicados y enlace inmutable fuente–ejecución. Las importaciones pueden ligarse a `execution_id`; cada relación conserva hash de archivo. Puerta integral aprobada 7/7. | Datos del candidato y ejecución son declaraciones del usuario; no se verifica autenticidad del archivo, precisión del registro ni correspondencia de la búsqueda. |
| B3.6 | Decisiones humanas inmutables/versionadas por par; registra si el indicio fue DOI, título normalizado o ambos, permite confirmar duplicidad, mantener registros separados o elegir explícitamente `primary_source_id`; historial consultable. | La coincidencia por DOI/título solo es sugerencia. No se eliminan ni fusionan fuentes, no se transfieren citas y la selección principal no certifica validez bibliográfica. |

## 3. Rutas HTTP incorporadas en este avance

- `GET /api/v1/projects/{project_id}/discovery/peru?query=...&scope_filter=todos&include_articles=true&limit=5`: ejecuta el servicio peruano actual. Requiere sesión y pertenencia al proyecto. Devuelve metadatos; no es una lectura de texto completo.
- `POST /api/v1/projects/{project_id}/sources/import-bibliography`: `multipart/form-data` con `provider` (`SCOPUS`, `WOS` o `OTHER`) y `file` con extensión `.ris`, `.bib`, `.bibtex` o `.csv`. Solo el titular importa. Límite del archivo: 5 MiB y máximo 500 registros. El título es obligatorio por registro; CSV exige encabezado `title`/`titulo` y acepta columnas reconocidas de autores, año, DOI, URL, abstract/resumen y revista.
- `POST /api/v1/projects/{project_id}/search-strategies`: crea versión inicial. Campos: `provider`, `title`, `topic`, `query_text`, `search_equation`, `concepts`, `filters`, `search_url`, `idempotency_key`. Solo el titular escribe; URL opcional HTTPS, con dominio oficial exigido si el proveedor es Scopus o WoS.
- `GET /api/v1/projects/{project_id}/search-strategies`: lista versiones actuales de cada serie para miembros autorizados.
- `GET /api/v1/projects/{project_id}/search-strategies/{strategy_id}`: devuelve todas las versiones de la serie indicada.
- `POST /api/v1/projects/{project_id}/search-strategies/{strategy_id}/revisions`: crea revisión inmutable; requiere `expected_version` y `idempotency_key`.
- `POST /api/v1/projects/{project_id}/search-strategies/{strategy_id}/executions/manual`: registra una declaración manual asociada a esa versión. Guarda fecha declarada, actor, cantidad opcional y notas. La respuesta se etiqueta `MANUAL_USER_DECLARED`; no prueba que el usuario efectivamente entró a la base.
- `GET /api/v1/projects/{project_id}/search-strategies/{strategy_id}/executions`: lista las declaraciones registradas para esa versión.
- `GET /api/v1/projects/{project_id}/search-strategies/{strategy_id}/executions/{execution_id}/sources`: lista las fuentes enlazadas, tipo de vínculo, hash de archivo si aplica, actor y procedencia de metadatos.
- `POST /api/v1/projects/{project_id}/sources/select-discovery`: titular guarda proveedor, ID de registro, título, autores y metadatos opcionales recibidos del cliente. Proveedores admitidos: OpenAlex, Semantic Scholar y ALICIA. No reconsulta el proveedor, no descarga archivos y etiqueta el resultado `USER_SUPPLIED_METADATA_UNVERIFIED`; informa posibles duplicados sin fusionarlos. `search_execution_id` es opcional y debe corresponder al mismo proyecto.
- `POST /api/v1/projects/{project_id}/sources/import-bibliography` admite `execution_id` multipart opcional. Si se proporciona, cada fuente importada se relaciona con la ejecución y con la huella SHA-256 del archivo.
- `POST /api/v1/projects/{project_id}/sources/duplicate-decisions`: titular registra una decisión inmutable del par; `SET_PRIMARY` requiere el `primary_source_id` exacto. No borra ni fusiona fuentes.
- `GET /api/v1/projects/{project_id}/sources/duplicate-decisions`: participantes autorizados consultan el historial con `is_current` por par.
- La respuesta registra `file_sha256`, registros creados/repetidos, proveedor y `possible_duplicates`. Repetir exactamente archivo/proveedor no crea duplicados nuevos. Igual DOI o título produce candidatos relacionados y ambos registros permanecen disponibles.

**Importante:** importar una exportación de Scopus/WoS no implica que TesisMCP accedió, buscó o descargó desde esa base. El usuario ejecuta la búsqueda por sus medios y carga su exportación. La importación no comprueba portada, revisión por pares, texto completo o pertinencia.

## 4. Cambios físicos de B3.1–B3.3 (corte ya verificado)

- `backend/thesis/models/fuentes.py`: `RecordProvider`, `provider_record_id`, `imported_file_sha256`, `imported_by`, `abstract`, `publication_venue` y restricción de identidad por proyecto/proveedor/registro.
- `backend/thesis/migrations/0027_remove_sourcedocument_source_kind_payload_and_more.py`: aditiva; rellena las identidades OpenAlex existentes y deja los PDF cargados por el usuario sin proveedor bibliográfico.
- `backend/thesis/integraciones/importacion_bibliografica.py`: parseo acotado RIS/BibTeX/CSV.
- `backend/thesis/servicios/bibliografia.py`: permisos, límites, persistencia, idempotencia y detección de candidatos duplicados.
- `backend/thesis/api/proyectos.py`: rutas HTTP de importación y búsqueda peruana.
- `backend/thesis/servicios/fuentes.py`: representación de origen y metadatos por proveedor.
- `backend/thesis/tests/test_importacion_bibliografica.py`: pruebas de parser, importación, permisos y HTTP.

## 5. Cambios físicos de B3.4–B3.6

- `backend/thesis/models/busquedas.py`: modelos `SearchStrategy` y `SearchExecution`; inmutabilidad exigida en PostgreSQL.
- `backend/thesis/migrations/0028_searchstrategy_searchexecution_and_more.py`: crea tablas, constraints, índices y triggers append-only.
- `backend/thesis/servicios/busqueda_strategies.py`: normalización, hash, validación de proveedor/URL/límites, control de acceso, versionado, control optimista, idempotencia y registro/listado de ejecuciones manuales.
- `backend/thesis/api/proyectos.py`: seis rutas HTTP indicadas arriba.
- `backend/thesis/tests/test_estrategias_busqueda.py`: casos de versionado, conflictos, idempotencia, ejecución manual, inmutabilidad, URL, permisos y API.
- `backend/thesis/models/fuentes.py`: `SourceDocument.metadata_origin` distingue `PROVIDER_API`, `USER_FILE_IMPORT`, `USER_SELECTED_CANDIDATE` y `USER_UPLOADED_FILE`; la migración rellena la procedencia legada.
- `backend/thesis/models/busquedas.py`: `SearchExecutionSource` relaciona fuente, ejecución, tipo de vínculo, actor, fecha y hash de importación. La base impide modificar o borrar el vínculo.
- `backend/thesis/migrations/0029_sourcedocument_metadata_origin_searchexecutionsource.py`: campo, nuevo estado `UNVERIFIED_METADATA`, relación, constraints, índice, backfill de procedencia, trigger append-only y guardia PostgreSQL contra vínculos entre proyectos.
- `backend/thesis/servicios/descubrimiento_sources.py`: validación y registro de candidatos enviados por cliente; URLs solo HTTPS; niveles no verificados; enlace opcional a ejecución.
- `backend/thesis/servicios/duplicados_fuentes.py`: detección compartida por DOI/título para candidatos y archivos importados; no fusiona.
- `backend/thesis/servicios/bibliografia.py`: acepta ejecución opcional y liga cada registro importado con la huella del archivo.
- Pruebas de selección, permisos, importación/enlace, idempotencia, posibles duplicados, separación entre proyectos y triggers en `test_discovery_sources.py` y `test_bibliography_import.py`.
- `backend/thesis/models/duplicados_fuentes.py`, `services/decisiones_duplicado_fuente.py`, `migrations/0030_source_duplicate_decisions.py` y `api/proyectos.py`: decisiones inmutables y versionadas por par; ordenamiento canónico de IDs, idempotencia, validación de mismo proyecto y tipo EXTERNAL, y comprobación de DOI/título coincidente.
- `backend/thesis/tests/test_decisiones_duplicados_fuentes.py`: versión de historial/idempotencia, permisos, error de par no coincidente, rutas HTTP, trigger append-only y trigger PostgreSQL contra cruces entre proyectos.
- Conteos del corte histórico B3.6: 40 modelos/30 migraciones. El corte B4.5 llega a 45 modelos/35 migraciones; el verificador mantiene controles exactos.

## 6. Verificación

**Puerta B8.2 ejecutada:** `TESISMCP_DB_CONTAINER=tesismcp-local-pg ./scripts/verificar_podman.sh` → código 0; 7/7 comprobaciones; duración 432.35 s; pytest completa 410.33 s. Veredicto `[APROBADO_CON_EVIDENCIA / EXIT_CODE_0]`. B8.1 pasó previamente en 383.36 s (pytest 364.62 s). B7 también pasó puerta (381.76 s; pytest 362.49 s); esa puerta no midió precisión OCR ni representatividad amplia del corpus.

**Corte B3.4:** `TESISMCP_DB_CONTAINER=tesismcp-verify-tmp ./scripts/verificar_podman.sh` → código `0`; puerta `7/7`; duración total `234.41 s`. Evidencia por paso: Grounded `7.41 s`; Django `check` `3.48 s`; migraciones `3.49 s`; pytest completa `216.76 s`; higiene `0.45 s`; consistencia doc-código `2.83 s`; auditoría adversaria `0.00 s`. Veredicto `[APROBADO_CON_EVIDENCIA / EXIT_CODE_0]`.

**Corte anterior B3.1–B3.3:** `TESISMCP_DB_CONTAINER=tesismcp-verify-tmp ./scripts/verificar_podman.sh` → código `0`; puerta `7/7`; tiempo total `315.00 s`. Esta evidencia antecede a B3.4 y no es la validación de sus cambios.

**B3.5:** puerta completa aprobada 7/7; duración 247.81 s; código 0. Este resultado es independiente del corte B3.4.

**B3.6:** implementación y prueba focalizada PostgreSQL (5 casos); B3 queda documentado como base previa a B4.

## 7. Siguiente bloque de trabajo

### Estado actual y siguiente paso

B7 ya tiene el recorrido API → worker → PostgreSQL → API validado con un PDF real y una base temporal de Podman. Las tablas de las páginas 52–53 quedaron persistidas y consultables; el documento conservó `OCR_REQUIRED` por 10 páginas escaneadas. La puerta integral de los cambios recientes permanece aplazada y la evaluación con corpus autorizado sigue pendiente. Ver [paquete B7](./paquete_b7_multiformato.md).

El siguiente trabajo priorizado es cerrar la integración real B1+B2 del editor y la revisión con el frontend, usando el PostgreSQL local de Podman. No se debe reimplementar la carga/guardado canónico, el diff IA o los snapshots sin comprobar las rutas que ya están conectadas en `TesisMCP/src`.

### B1+B2, en incrementos

1. Completar un recorrido integrado del editor: cargar el árbol canónico, editar un bloque, guardar con `expected_version` e `idempotency_key`, recargar y comprobar que la revisión visible coincide con la API.
2. Conectar/verificar el ciclo P05/P29: obtener diff vigente, presentar claramente que `REPLACE_DOCUMENT` sustituye el capítulo entero, aceptar con versión/hash vistos y refrescar el árbol resultante. No insertar outputs de otras tareas ni `USR_...` como prosa.
3. Recorrer el envío al asesor: crear snapshot, consultar la versión enviada, comentar, resolver observaciones, aprobar y exportar exactamente el snapshot aprobado.
4. Resolver, como brecha independiente antes de adoptar un editor más rico, la correspondencia de comentarios por offsets de Markdown con los bloques canónicos. Conservar lectura y resolución de comentarios históricos; no migrar anclas sin una representación inequívoca.
5. Después del recorrido funcional, valorar localizadores estables por bloque y ampliar mappings solo si el contrato del paso lo autoriza. IEEE/Zotero, OCR de imágenes Office, integraciones licenciadas y llamadas de IA externas no son sustitutos ni prerequisitos de este bloque.

La puerta integral y la suite completa siguen aplazadas por instrucción del usuario hasta cerrar las correcciones acordadas. Las validaciones que se hagan entre tanto deben ser focalizadas y sobre la base aislada o local autorizada, sin afirmar que el backend entero está cerrado.

## 8. Archivos canónicos para orientarse

1. `AGENTS.md` — reglas y puerta de verificación.
2. `GUIA_AGENTE.md` — arquitectura y estado de alto nivel.
3. `docs/07_desarrollo_prototipo/estado_version_producto.md` — implementado frente a objetivo.
4. `docs/02_arquitectura_y_sistema/plan_entregas_backend.md` — orden y entregas.
5. `docs/02_arquitectura_y_sistema/criterio_backend_listo_para_frontend.md` — condición de salida del backend.
6. `docs/02_arquitectura_y_sistema/especificacion_busqueda_y_revision_de_evidencia.md` — alcance de fuentes y evidencia.
7. [Pendientes backend después de B4](./pendientes_backend_despues_b4.md) — brechas abiertas, prioridades y estado actual.
8. [Paquete B6 completo](./paquete_b6_completo.md) — contrato integral B6.1–B6.4 y límites.
9. [Paquete B9](./paquete_b9_conectores_licenciados.md) — decisión, requisitos de acceso, diseño condicionado y criterios para habilitar conectores licenciados.
10. [Paquete B10](./paquete_b10_operacion_local_y_despliegue.md) — desarrollo local, configuración futura por entorno, estado de backups y criterio de operación/despliegue.

Si dos documentos difieren, primero inspeccionar el modelo/servicio/ruta/migración/test actual. Corregir el documento de estado y no recrear un endpoint, modelo o flujo que ya exista.
