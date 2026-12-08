# Auditoría de prueba en vivo local (Tesista + Asesor) sobre `main`

**Fecha:** 2026-11-19  
**Línea base auditada:** rama `main` (`76f7bb3`), evaluada en worktree aislado sobre la rama `fix/prueba-vivo-local-20261119`  
**Contexto relacionado:** [registro_integracion_main_2026-11-08.md](./registro_integracion_main_2026-11-08.md)

---

## 1. Resumen ejecutivo

Se ejecutó una verificación integral en vivo de **TesisMCP** simulando el recorrido completo de **dos cuentas reales** (**Tesista / `OWNER`** y **Asesor / `ADVISOR`**) contra un entorno local aislado (PostgreSQL 16 + `pgvector`, backend Django, worker documental `run_document_worker`, frontend Vite y navegador Chromium real controlado mediante Playwright).

La base `main` (`76f7bb3`) ya ejecutaba correctamente la autenticación CSRF estricta, creación de proyectos, asignación de asesor, flujo secuencial de pasos `P01`–`P05`, extracción PDF `READING_ORDER` (Poppler), extracción XLSX (`openpyxl`), bibliografía local Capa 3, indexación y búsqueda semántica FastEmbed de 384 dimensiones, vínculos de evidencia C4, conversión de manuscrito DOCX, flujo completo de observaciones/snapshots/decisiones del Capítulo 1 y exportación DOCX en estilos `IEEE` y `APA_7`.

Sin embargo, la prueba en vivo (especialmente en almacenamiento local `FileSystemStorage`, re-subida de PDF fallido por `LAYOUT`, OCR sobre páginas en blanco, panel de artefactos de investigación con CSV, navegador multiusuario del tesista/asesor y despachador MCP remoto) expuso **defectos reales y desajustes de contrato** que fueron diagnosticados, corregidos y re-verificados con éxito tanto por API como en Chromium real.

---

## 2. Entorno de ejecución y cuentas de prueba

- **Base de datos aislada:** contenedor temporal `pgvector/pgvector:pg16` en `127.0.0.1:55435` (`tesismcp_live`), con las 63 migraciones aplicadas (`0001` a `0063`).
- **Backend Django (`DJANGO_DEBUG="1"`):** `http://127.0.0.1:18001` con `TESISMCP_STORAGE_BACKEND="django.core.files.storage.FileSystemStorage"`.
- **Worker documental:** `python backend/manage.py run_document_worker --poll-interval 0.5` con `TESISMCP_FASTEMBED_MODEL_PATH` apuntando al modelo local pinned y `TESISMCP_OCR_LANGUAGES="eng"`.
- **Frontend Vite:** `http://127.0.0.1:18444` con proxy `/api/*` hacia `http://127.0.0.1:18001`.
- **Navegador real:** Google Chrome (`/usr/bin/google-chrome`) headless vía Playwright (`1440×900`), usando dos `BrowserContext` independientes de sesión.
- **Cuentas creadas para la prueba:**
  - **Tesista (`OWNER`):** `tesista.vivo@utp.edu.pe` (`Ana Maria Tesista`, ID usuario `"1"`).
  - **Asesor (`ADVISOR`):** `asesor.vivo@utp.edu.pe` (`Dr. Carlos Asesor`, ID usuario `"2"`).

---

## 3. Lo que funciona de fábrica en `main` (`76f7bb3`)

Los siguientes flujos pasaron desde la primera ejecución en vivo sin requerir cambios de lógica de negocio:

1. **Seguridad y sesiones (`auth` + CSRF):** obtención de sesión anónima y cookie CSRF (`200`), bloqueo estricto `403` ante omisión del token CSRF, registro, inicio de sesión y actualización de perfil (`PATCH /api/v1/auth/profile/`).
2. **Proyectos y asignación de asesor:** creación de proyecto por el tesista, asignación del asesor (`200`) y visibilidad del proyecto en el listado y panel del asesor con rol `ADVISOR`.
3. **Recorrido metodológico secuencial (`P01`–`P05`):** registro de idea (`200`) y guardado validado por esquemas Pydantic (`200`).
4. **Extracción documental local:**
   - PDF digital en modo `READING_ORDER` vía Poppler.
   - Hojas de cálculo XLSX vía `openpyxl` (`3` segmentos extraídos).
   - Detección bibliográfica local (`1` referencia con DOI detectado) y confirmación humana de ficha Capa 3 (`200`).
5. **Indexación y trazabilidad semántica (C4):**
   - Indexación local de pasajes con FastEmbed (`2` pasajes).
   - Búsqueda semántica local en modo `CANDIDATES_ONLY` (`2` resultados).
   - Creación de vínculo de evidencia C4 (`201`, `link_id=3`) y confirmación posterior (`CONFIRMED`).
6. **Manuscrito DOCX y artefactos vía API directa:** conversión de manuscrito DOCX (`READY`) y generación backend de conjunto CSV, receta tabular y figura PNG.
7. **Revisión de capítulo y exportación académica:**
   - Guardado del borrador del Capítulo 1 y envío a revisión (`submit` → Snapshot `#1`, estado `READY`).
   - Creación de observación anclada por el asesor (`200`).
   - Bloqueo determinista `412 ADVISOR_UNRESOLVED_COMMENTS` al intentar aprobar con observaciones `OPEN`.
   - Flujo completo `REQUEST_CHANGES` (`200`) → corrección y reenvío por el tesista (Snapshot `#2`) → resolución de observación y `APPROVE` (`200`).
   - Exportación DOCX aprobada en estilo `IEEE` (`53,361` bytes ZIP) y estilo `APA_7` (`53,845` bytes ZIP).

**Matices del comportamiento base observados (no defectos, dependen del modo o estado):**
- Al editar `P01` en modo secuencial heredado (`workflow_version_no: null`) sin haber inicializado un `ProjectWorkflow` versionado, `P02`–`P04` no marcan `StepProgress.status == "STALE"`.
- La invitación a usuarios cuyo correo aún no está registrado devuelve `404` de forma intencional en la búsqueda de cuenta existente.

---

## 4. Fallas detectadas en vivo y correcciones aplicadas

### Fallo 1 — Cargas de archivos bloqueadas en local (`HTTP 503 STORAGE_NOT_CONFIGURED`)
- **Síntoma en vivo:** Al operar con `FileSystemStorage` local (sin R2/S3), `POST /api/v1/projects/{id}/uploads` devolvía `503 STORAGE_NOT_CONFIGURED`, rompiendo todas las pantallas que llamaban a `cargarArchivoDirecto` (`cargarFuente`, `cargarManuscrito`, `crearConjuntoDatos`, `agregarVersionConjuntoDatos`).
- **Causa raíz:** El cliente solo intentaba el flujo presignado de sesiones de carga y propagaba el `503` sin acudir a las rutas multipart locales que ya existían en Django para `SOURCE`, `MANUSCRIPT`, `DATASET` y `DATASET_VERSION`.
- **Solución:** Se implementó `cargarViaMultipartLocal` en [cargas.ts](../../TesisMCP/src/api/cargas.ts) como respaldo automático cuando `POST /uploads` responde `503` con código `STORAGE_NOT_CONFIGURED`.
- **Verificación:** Subida de PDF, manuscrito DOCX y dataset CSV desde Google Chrome real sin errores (`UI_T3`, `UI_T6`, `UI_T7`).

### Fallo 2 — Re-subida de PDF duplicado atascada tras error y estado `ocr_required_pages` desactualizado
- **Síntoma en vivo:**
  1. Un PDF subido inicialmente en modo `LAYOUT` fallaba en local con `PDF_LAYOUT_UNAVAILABLE` (al faltar `docling_parse`), quedando en `PENDING_EXTRACTION` + `FAILED`. Al volver a subir el mismo PDF (`sha256` idéntico) seleccionando `READING_ORDER`, el backend devolvía el registro antiguo sin cambiar `pdf_text_mode` a `READING_ORDER` y volvía a fallar con `PDF_LAYOUT_UNAVAILABLE`.
  2. Al completar OCR sobre una página física totalmente en blanco, `procesar_fuente_ocr` no actualizaba `ocr_required_pages` (`len(paginas_restantes)`) y `_establecer_progreso_ocr` conservaba `last_error_code` / `last_error_message` de intentos previos en reintentos exitosos.
- **Causa raíz:** Ausencia de actualización atómica de modo/estado de extracción al re-encolar un duplicado aún en `PENDING_EXTRACTION` y cálculo incompleto de metadatos residuales tras OCR vacío.
- **Solución:** En [fuentes.py](../../backend/thesis/servicios/fuentes.py) y [trabajos_documentales.py](../../backend/thesis/servicios/trabajos_documentales.py) se incorporó `_detalles_iniciales_extraccion`, recuperación atómica de duplicados en `PENDING_EXTRACTION` (actualizando `title`, `extraction_state="QUEUED"`, `pdf_text_mode`, progreso y limpiando errores), actualización de `ocr_required_pages` al conteo real de páginas pendientes y limpieza de errores en `_establecer_progreso_ocr`. Regresiones añadidas en [test_fuentes_multiformato.py](../../backend/thesis/tests/test_fuentes_multiformato.py).
- **Verificación:** `pytest` y sonda en vivo post-fix (`PDF_LAYOUT_UNAVAILABLE` → re-subida `READING_ORDER` → `SUCCEEDED`; PDF 2 págs. con pág. 2 en blanco → OCR `SUCCEEDED`, `ocr_required_pages: 0`, `ocr_empty_pages: [2]`).

### Fallo 3 — Desajuste de localizadores multiformato y visibilidad OCR en Biblioteca/Fuentes
- **Síntoma en vivo:**
  1. [PanelPasajes.tsx](../../TesisMCP/src/aplicacion/fuentes/PanelPasajes.tsx) leía `sheet_name`/`row_index`/`slide_number`/`paragraph_index`, mientras los segmentos XLSX del backend persisten `locator: {"row": 1, "sheet": "...", "cell_range": "A1:C1"}` y las tablas PDF usan `physical_page` + `table_index`.
  2. [PantallaBiblioteca.tsx](../../TesisMCP/src/funcionalidades/biblioteca/PantallaBiblioteca.tsx) y [VistaFuentes.tsx](../../TesisMCP/src/aplicacion/VistaFuentes.tsx) no recargaban fuentes al pasar un trabajo a `FAILED`, mostraban `Extracción pendiente` en lugar de `Extracción fallida`, no listaban las páginas OCR pendientes ni vacías, permitían pulsar indexación en estado `NO_TEXT`, abrían el modal de extractos en página `1` aunque el texto empezara en otra página, y al completar OCR en un PDF con páginas mixtas (`TEXT_CHECKED` con `ocr_empty_pages: [2]`) ocultaban el aviso `OCR sin texto detectable en pág. 2` fuera del modal porque solo se renderizaba en la rama `OCR_REQUIRED`.
- **Solución:** Se alinearon tipos y utilidades de páginas/localizadores en [tipos.ts](../../TesisMCP/src/api/tipos.ts), [PanelPasajes.tsx](../../TesisMCP/src/aplicacion/fuentes/PanelPasajes.tsx), [VistaFuentes.tsx](../../TesisMCP/src/aplicacion/VistaFuentes.tsx) y [PantallaBiblioteca.tsx](../../TesisMCP/src/funcionalidades/biblioteca/PantallaBiblioteca.tsx) (incluyendo mostrar `OCR sin texto detectable en pág. ...` también en la insignia `TEXT_CHECKED`).
- **Verificación:** Comprobado en Chromium real (`UI_T4`: `OCR pendiente en 1 pág. (2)`, `UI_T5`: `OCR sin texto detectable en pág. 2`).

### Fallo 4 — Navegación inicial de revisión del tesista oculta por defecto
- **Síntoma en vivo:** Para un `OWNER`, [PantallaAsesor.tsx](../../TesisMCP/src/funcionalidades/asesoria/PantallaAsesor.tsx) abría por defecto la pestaña `"apoyos"` en vez de `"revision"`, ocultando a primera vista el botón `"Enviar capítulo a revisión"`; además, [VistaRevision.tsx](../../TesisMCP/src/aplicacion/VistaRevision.tsx) no ofrecía enlace directo hacia `/asesor`.
- **Solución:** Pestaña inicial `"revision"` para ambos roles en [PantallaAsesor.tsx](../../TesisMCP/src/funcionalidades/asesoria/PantallaAsesor.tsx) y botón de enlace `"Ir a envío y decisión del capítulo →"` en [VistaRevision.tsx](../../TesisMCP/src/aplicacion/VistaRevision.tsx).
- **Verificación:** En Chromium real, el tesista ve `"Enviar capítulo a revisión"` al entrar en `/asesor` (`UI_T8`) y el asesor navega desde `/revision` hacia `/asesor` con el nuevo enlace (`UI_A1`).

### Fallo 5 — Contrato de artefactos (`B8`) y columnas numéricas de CSV serializadas como texto
- **Síntoma en vivo:**
  1. [investigacion.ts](../../TesisMCP/src/api/investigacion.ts) esperaba nombres de propiedades (`dataset_id`, `current_version_no`, `version_id`, `column_names`, `file_sha256`, `recipe_id`, `result_columns`, `rows`, `figure_id`, `image_*`, respuestas planas) distintos de los objetos `{id, latest_version, columns: [{name}], sha256, result: {columns, rows}, mime_type, width, height}` y respuestas anidadas `{recipe, version}` / `{figure, version}` devueltas por el backend.
  2. Durante la prueba real en Chrome (`task-550`), tras crear una receta tabular desde un CSV, el botón `"Crear Figura"` permanecía permanentemente deshabilitado: `csv.DictReader` en el backend almacena las celdas de `result_json.rows` como cadenas (`"70"`, `"190"`), mientras `especificacionFiguraPara` en [PantallaArtefactosInvestigacion.tsx](../../TesisMCP/src/funcionalidades/artefactos/PantallaArtefactosInvestigacion.tsx) exigía estrictamente `typeof valor === "number"` (pese a que [figuras_investigacion.py](../../backend/thesis/servicios/figuras_investigacion.py) ya convierte cadenas numéricas con `Decimal(str(value))`).
- **Solución:** Normalizadores con caché por identificador en [investigacion.ts](../../TesisMCP/src/api/investigacion.ts) y detector `esNumeroFinito` compatible con cadenas numéricas finitas en [PantallaArtefactosInvestigacion.tsx](../../TesisMCP/src/funcionalidades/artefactos/PantallaArtefactosInvestigacion.tsx).
- **Verificación:** Subida de CSV (`3 columnas`), creación de receta tabular `v1`, habilitación automática de especificación visual y generación + renderizado real de `<img class="figura-imagen-vista-previa">` con `complete === true && naturalWidth > 0` (`UI_T7`).

### Fallo 6 — `HTTP 500 TypeError` y firmas incompatibles en el despachador MCP remoto
- **Síntoma en vivo:** Las llamadas HTTP al despachador MCP remoto ([mcp_remoto.py](../../backend/thesis/servicios/mcp_remoto.py)) fallaban con `HTTP 500 TypeError` en `listar_fuentes`, `consultar_extractos` y `consultar_observaciones`, y presentaban desajuste de parámetros en `buscar_pasajes`, `listar_borradores`, `consultar_borrador`, `consultar_citas_borrador`, `consultar_analisis_grobid`, `localizar_frase`, `listar_vinculos_evidencia` y `observar_fragmento`.
- **Solución:** Corrección completa de la firma y mapeo de argumentos hacia los servicios internos en [mcp_remoto.py](../../backend/thesis/servicios/mcp_remoto.py), respaldada por pruebas en [test_mcp_remoto.py](../../backend/thesis/tests/test_mcp_remoto.py).
- **Verificación:** `pytest` y sonda en vivo post-fix (`HTTP 200` en las 7 herramientas invocadas en vivo: `obtener_estado`, `listar_fuentes`, `consultar_extractos`, `consultar_observaciones`, `listar_borradores`, `localizar_frase`, `listar_vinculos_evidencia`).

### Fallo 7 — Conteo desactualizado en el verificador DoD y regresión previa en prueba de fábrica Gemini
- **Síntoma en vivo / verificación:**
  1. [verificar_proyecto.py](../../scripts/verificar_proyecto.py) comprobaba `67` modelos y `62` migraciones mientras `main` (`76f7bb3`) ya cuenta con `68` modelos (incluyendo `CredencialLLMUsuario`) y `63` migraciones (`0063`), y truncaba el detalle de error de pytest a los primeros 200 caracteres (ocultando el resumen de fallos tras los puntos iniciales).
  2. La prueba preexistente [test_adaptador_gemini.py](../../backend/thesis/tests/test_adaptador_gemini.py) (`test_factory_gemini_requires_api_key`) fallaba en `main` (`76f7bb3`) porque [fabrica.py](../../backend/thesis/integraciones/llm/fabrica.py) lanza `"El proveedor Gemini está configurado pero falta GEMINI_API_KEY"` mientras el `match` de la prueba exigía literalmente `"falta la variable de entorno GEMINI_API_KEY"`.
- **Solución:** Actualización de los conteos esperados (`68` modelos / `63` migraciones) y recorte al final (`[-300:]`) en [verificar_proyecto.py](../../scripts/verificar_proyecto.py), más actualización de la expresión regular del test en [test_adaptador_gemini.py](../../backend/thesis/tests/test_adaptador_gemini.py).

### Fallo 8 — Botón `Cerrar sesión` desplazado fuera del pliegue en `ModalMiCuenta.tsx`
- **Síntoma en vivo:** Durante el recorrido visual en el navegador integrado del IDE a `1440×900` sobre `http://127.0.0.1:18444`, el pie del modal `Mi cuenta` (con el botón `Cerrar sesión`) quedaba fuera de la parte visible sin hacer scroll vertical debido a los formularios superiores y `CajaApiKeyIA`.
- **Causa raíz:** El contenedor `.recorrido-modal-tarjeta` usaba `overflowY: "auto"` directamente sobre la tarjeta completa sin fijar cabecera y pie de acciones.
- **Solución:** En [ModalMiCuenta.tsx](../../TesisMCP/src/funcionalidades/acceso/ModalMiCuenta.tsx) se organizó la tarjeta en columna flex (`maxHeight: "90vh"`, `overflow: "hidden"`) dejando cabecera y pie con `flexShrink: 0` y el cuerpo intermedio con `overflowY: "auto"`, manteniendo `Cerrar sesión` visible de inmediato.
- **Verificación:** Compilación TypeScript (`tsc --noEmit`), build de Vite (`1.26s`) y pruebas de proxy (`9/9; exit 0`) ejecutadas tras la edición.

### Fallo 9 — Symlink absoluto `TesisMCP/node_modules` versionado por error en Git (`4764699`)
- **Síntoma en vivo:** Al ejecutar scripts de `pnpm` en un worktree, `pnpm` emitía `Error: × installing dependencies -> workspace hoist directory is not a real directory` seguido de `[WARN] The install that runs before scripts failed`.
- **Causa raíz:** El commit `4764699` en `main` incorporó un symlink (`mode 120000`) en `TesisMCP/node_modules` apuntando por ruta absoluta a la carpeta madre (`ProyectoCI-renovado-espanol/TesisMCP/node_modules`), lo que además habría fallado en cualquier otra máquina o runner CI.
- **Solución:** Eliminación de `TesisMCP/node_modules` del índice Git en la rama de corrección, reinstalación limpia desde la caché local de `pnpm` (`pnpm install --prefer-offline` creando un directorio real ignorado por `.gitignore`) y guarda añadida en [verificar_proyecto.py](../../scripts/verificar_proyecto.py) (`verificar_higiene_repositorio`) para impedir symlinks o `node_modules` rastreados en Git.
- **Verificación:** `./node_modules/.bin/tsc --noEmit`, `pnpm build` (`✓ built in 1.26s`, sin errores ni advertencias de `pnpm`) y `node tests/pages-proxy.test.mjs` (`9/9; exit 0`).

### Fallo 10 — Estado de ruta heredado al cerrar sesión y tarjetas bloqueadas en `"Abriendo..."` tras cambio de cuenta
- **Síntoma en vivo:** Al cerrar sesión desde una ruta protegida del Tesista e iniciar sesión inmediatamente como Asesor (o al regresar a `/proyectos`), [Aplicacion.tsx](../../TesisMCP/src/Aplicacion.tsx) conservaba `location.state.from` redirigiendo al nuevo usuario hacia la ruta de la cuenta saliente y dejaba tarjetas en `/proyectos` en estado bloqueado `"Abriendo..."` si `idProyectoAbriendo` no se limpiaba al cambiar de sesión.
- **Causa raíz:** El guardia de ruta protegida volvía a disparar `navigate("/acceso", { state: { from: ... } })` durante el desmontaje asíncrono tras `cerrarSesion`, y `idProyectoAbriendo` no se restablecía en los manejadores de autenticación, pérdida de acceso, cierre de sesión ni cuando `!idProyectoRuta`.
- **Solución:** En [Aplicacion.tsx](../../TesisMCP/src/Aplicacion.tsx) se incorporó `cierreSesionEnCursoRef`, se limpió `state: null` al navegar tras cerrar sesión y se reinició `establecerIdProyectoAbriendo(null)` en `manejarCierreSesion`, `manejarAccesoNoAutorizado`, `manejarAutenticacion`, `manejarPerdidaAcceso` y cuando `!idProyectoRuta`.
- **Verificación:** Recorrido en Chromium real tras cerrar sesión como Tesista desde rutas protegidas e ingresar como `asesor.vivo@utp.edu.pe` aterrizando limpiamente en `/proyectos` con tarjetas clickeables sin carga pegada.

### Fallo 11 — Títulos `(sin título)` en `ModalCita`, `+ Cita [N]` en capítulos vacíos y visibilidad de `Borrador IA` para el asesor
- **Síntoma en vivo:**
  1. En el selector de [ModalCita.tsx](../../TesisMCP/src/aplicacion/editor/ModalCita.tsx), las fuentes cargadas con título vacío mostraban literalmente `(sin título)` aunque contaran con `display_label` o `original_filename`.
  2. En capítulos en borrador recién inicializados sin bloques de párrafo (como Capítulo 2 antes de `"Empezar a escribir"`), [BarraSuperior.tsx](../../TesisMCP/src/aplicacion/editor/BarraSuperior.tsx) mantenía habilitado el botón `+ Cita [N]`.
  3. [VistaEditor.tsx](../../TesisMCP/src/aplicacion/VistaEditor.tsx) exponía el callback `alAbrirAsistente` (`Borrador IA`) incluso para el rol de solo lectura `ADVISOR`.
- **Solución:** En [ModalCita.tsx](../../TesisMCP/src/aplicacion/editor/ModalCita.tsx) se añadió el respaldo `f.title || f.display_label || f.original_filename || "(sin título)"` y búsqueda ampliada; en [BarraSuperior.tsx](../../TesisMCP/src/aplicacion/editor/BarraSuperior.tsx) se deshabilitó `+ Cita [N]` cuando `!borrador?.blocks.some((b) => b.type === "paragraph")`; y en [VistaEditor.tsx](../../TesisMCP/src/aplicacion/VistaEditor.tsx) se limitó `alAbrirAsistente` a `proyecto.role === "OWNER"`.
- **Verificación:** Inspección visual en vivo en `/editor` como Tesista (Capítulo 2 vacío con `+ Cita [N]` deshabilitado hasta crear párrafo y lista real de títulos en `ModalCita`) y como Asesor (banner de solo lectura y botón `Borrador IA` oculto).

### Fallo 12 — Landmarks `<main>`, solape de insignias en exportación DOCX, etiquetas de asesor y holgura inferior en `ModalMiCuenta`
- **Síntoma en vivo:** Faltaban landmarks semánticos `<main>` en `/artefactos` y `/ia`, la insignia `.tarjeta-insignia` (`position: absolute`) se superponía sobre títulos `<h3>` en la pestaña de exportación DOCX, [EspacioTrabajo.tsx](../../TesisMCP/src/aplicacion/EspacioTrabajo.tsx) mostraba etiquetas de edición (`"Continuar redactando"` / `"Comenzar paso"`) al asesor y el cuerpo interno de [ModalMiCuenta.tsx](../../TesisMCP/src/funcionalidades/acceso/ModalMiCuenta.tsx) requería un pequeño margen inferior adicional al llegar al final del scroll.
- **Solución:** Sustitución de contenedores raíz por `<main>` en [PantallaArtefactosInvestigacion.tsx](../../TesisMCP/src/funcionalidades/artefactos/PantallaArtefactosInvestigacion.tsx) y [PantallaAsistenteIA.tsx](../../TesisMCP/src/funcionalidades/ia/PantallaAsistenteIA.tsx); cambio de `.tarjeta-insignia` a flujo flex (`align-self: flex-end; margin-bottom: 10px;`) en [index.css](../../TesisMCP/src/index.css); etiquetas condicionales `"Ver documento"` / `"Ver capítulo"` para roles distintos a `OWNER` en [EspacioTrabajo.tsx](../../TesisMCP/src/aplicacion/EspacioTrabajo.tsx); y `paddingBottom: "14px"` en el contenedor desplazable de [ModalMiCuenta.tsx](../../TesisMCP/src/funcionalidades/acceso/ModalMiCuenta.tsx).
- **Verificación:** Inspección visual y geométrica en Chromium real (`ModalMiCuenta` con `"Cerrar sesión"` en `y = 804.38, height = 38` sin scroll; exportación `/artefactos` Tab 5 con insignias sobre `<h3>` sin solape; vistas de Asesor con etiquetas de lectura).

### Fallo 13 — Desalineación preexistente en `main` de 6 pruebas Playwright E2E frente a la UI actual
- **Síntoma:** Al ejecutar `TESISMCP_CHROMIUM_EXECUTABLE=/usr/bin/google-chrome pnpm pruebas:e2e`, fallaron 6 de 11 pruebas preexistentes en `main` (`76f7bb3`) sin relación con cambios de esta rama: dos por strict mode sobre `getByRole("button", { name: "Iniciar sesión" })` frente al selector de pestaña y submit de [PantallaAcceso.tsx](../../TesisMCP/src/funcionalidades/acceso/PantallaAcceso.tsx), una por `getByLabel("Título")` coincidiendo también con `"Título canónico"` y por buscar `"Consultar Crossref para esta referencia"` en lugar de `"Consultar Crossref / DataCite para esta referencia"` en [LectorReferenciasFuente.tsx](../../TesisMCP/src/funcionalidades/biblioteca/LectorReferenciasFuente.tsx), y tres por buscar etiquetas anteriores sin `#` ni traducción en [PanelPasajes.tsx](../../TesisMCP/src/aplicacion/fuentes/PanelPasajes.tsx).
- **Solución:** En [acceso.spec.ts](../../TesisMCP/tests/e2e/acceso.spec.ts) se acotó el botón de envío a `locator("form")`, y en [lector-referencias.spec.ts](../../TesisMCP/tests/e2e/lector-referencias.spec.ts) se usó `getByLabel("Título", { exact: true })` junto con las etiquetas reales actuales (`Consultar Crossref / DataCite para esta referencia`, `Artículo sintético · Página física #2`, `Abrir PDF original en página #2`, `Candidato pendiente` y `Confirmado: respalda`).
- **Verificación:** `./node_modules/.bin/tsc --noEmit`, `pnpm build` (`✓ built in 922ms`), `node tests/pages-proxy.test.mjs` (`9/9; exit 0`) y `pnpm pruebas:e2e` (`11 passed (19.6s)`, `exit code: 0`).

### Fallo 14 — Prompts de catálogo truncados a una línea y error `updated_at` al sincronizar recorridos
- **Síntoma:** `initialize_proyecto_recorrido` buscaba `instrucciones_base` en lugar de `guia_metodologica` (ausente en 31 de 32 plantillas), reduciendo el prompt almacenado a `"Instrucciones metodológicas para <paso>"`; al añadir sincronización de recorridos existentes, `WorkflowPrompt.save(update_fields=["prompt_text", "updated_at"])` falló en `tesismcp_live` con `ValueError` porque `WorkflowPrompt` no posee campo `updated_at`.
- **Solución:** Se incorporaron `construir_prompt_base_paso` y `sincronizar_prompts_catalogo_proyecto` en [plantilla_recorrido.py](../../backend/thesis/servicios/plantilla_recorrido.py) con `update_fields=["prompt_text"]`, hidratando `titulo`, `descripcion`, `guia_metodologica` y reglas de extensión/citación en las 32 tareas.
- **Verificación:** `SYNTH_WF v1 synced=31` sobre el proyecto sintético, `32/32` prompts hidratados en `ebd965e7-0e35-49d3-80f0-087e49691e1d` y regresión unitaria `test_sincronizar_prompts_catalogo_proyecto_hidrata_placeholders` en [test_plantilla_recorrido.py](../../backend/thesis/tests/test_plantilla_recorrido.py).

### Fallo 15 — Exposición de JSON crudo en UI, conteos rígidos y pérdida de encabezados `H2`/`H3` en capítulos
- **Síntoma:** `/ia` y `PanelBorradorAsistido` renderizaban propuestas mediante `<pre class="json-pre">` e incluían entrada manual de JSON; para tareas distintas de `P05`/`P29`, el manuscrito incorporaba bloques ```` ```json ````; `markdown_a_bloques` en [documentos_capitulo.py](../../backend/thesis/servicios/documentos_capitulo.py) evaluaba `linea[1] == " "` degradando encabezados `##`/`###` a párrafos planos; y [contratos_pasos.py](../../backend/thesis/servicios/contratos_pasos.py) rechazaba borradores extensos por límites cortos (`300`–`800` chars) o deriva de ±1 palabra calculada por el LLM en `P04`/`P05`/`P29`.
- **Solución:** Creación de [VisorPropuestaAcademica.tsx](../../TesisMCP/src/funcionalidades/ia/VisorPropuestaAcademica.tsx), eliminación de `<pre class="json-pre">` y del textarea JSON en [PantallaAsistenteIA.tsx](../../TesisMCP/src/funcionalidades/ia/PantallaAsistenteIA.tsx) y [PanelBorradorAsistido.tsx](../../TesisMCP/src/aplicacion/editor/PanelBorradorAsistido.tsx), proyección determinista a Markdown (`formatear_propuesta_markdown`) y diffs `APPEND_SECTION` en [decisiones_propuesta_ia.py](../../backend/thesis/servicios/decisiones_propuesta_ia.py), autocalculado de conteos y ampliación de límites en [contratos_pasos.py](../../backend/thesis/servicios/contratos_pasos.py), y soporte completo `H1`–`H6` en `markdown_a_bloques`.
- **Verificación:** `pre.json-pre === 0` en Chromium real en `/ia` y `/editor`, renderizado nativo de `H2`/`H3` en Capítulos 1, 2 y 4, y exportación DOCX sin bloques ` ```json `.

### Fallo 16 — Fuentes reales no inyectadas al LLM y fallos de parsing con modelos de razonamiento en OpenRouter
- **Síntoma:** Al solicitar generaciones IA en `/ia` o `/editor`, el worker no inyectaba el texto ni metadatos Capa 3/C4 de las fuentes `TEXT_CHECKED` del proyecto, y proveedores OpenRouter con bloques `<think>...</think>` o rechazo de `response_format` (`HTTP 400`) fallaban la extracción JSON. Además `PanelBorradorAsistido.tsx` leía propiedades obsoletas en citas/cambios (`EXPECTED_DOCUMENT_VERSION`) y [CajaApiKeyIA.tsx](../../TesisMCP/src/funcionalidades/ia/CajaApiKeyIA.tsx) no listaba modelos `:free` reales.
- **Solución:** Se agregó `construir_evidencia_fuentes_prompt` en [contexto_trabajo_ia.py](../../backend/thesis/servicios/contexto_trabajo_ia.py) e integración en [trabajos_ia.py](../../backend/thesis/servicios/trabajos_ia.py), limpieza `<think>` y reintento sin `response_format` ante `HTTP 400` en [http_proveedores.py](../../backend/thesis/integraciones/llm/http_proveedores.py), modelos `:free` en [credenciales_llm.py](../../backend/thesis/servicios/credenciales_llm.py) y [CajaApiKeyIA.tsx](../../TesisMCP/src/funcionalidades/ia/CajaApiKeyIA.tsx), y selector de fuentes verificadas en frontend.
- **Verificación:** Prueba en vivo real con 4 PDFs y `OPENROUTER` (`nvidia/nemotron-3-ultra-550b-a55b:free`) completando `P05`, `P06`, `P07` y `P19`.

### Fallo 17 — Versión obsoleta en `PanelBorradorAsistido`, `HTTP 404` en `Citas IEEE` y Markdown crudo en `/asesor` (resuelto)
- **Síntoma en vivo:**
  1. Tras usar `"Guardar versión"` en Capítulo 1 dentro de [VistaEditor.tsx](../../TesisMCP/src/aplicacion/VistaEditor.tsx), la prop de versión recibida por [PanelBorradorAsistido.tsx](../../TesisMCP/src/aplicacion/editor/PanelBorradorAsistido.tsx) conservaba `expected_state_version: 9` cuando el servidor ya estaba en `10`, provocando `HTTP 409 VERSION_CONFLICT` hasta recargar `/editor`.
  2. Cambiar hacia un capítulo recién inicializado (`Versión 0`) con la pestaña `Citas IEEE` abierta disparaba `GET .../chapters/{n}/citations/ieee -> 404`.
  3. El panel de lectura en [PantallaAsesor.tsx](../../TesisMCP/src/funcionalidades/asesoria/PantallaAsesor.tsx) imprimía marcas `##` crudas cuando no se encontraba en modo de anclaje UTF-16.
- **Solución:** Propagación de `alCambiarVersionEstado` desde [Aplicacion.tsx](../../TesisMCP/src/Aplicacion.tsx) hacia [VistaEditor.tsx](../../TesisMCP/src/aplicacion/VistaEditor.tsx), [PanelAsistencia.tsx](../../TesisMCP/src/aplicacion/editor/PanelAsistencia.tsx) y [PanelBorradorAsistido.tsx](../../TesisMCP/src/aplicacion/editor/PanelBorradorAsistido.tsx) (refresco automático tras guardar documento y consulta previa de `obtenerProyecto` antes de generar); guardia `tieneRevisionCanonica` y manejo de `404` sin error en [PanelIeee.tsx](../../TesisMCP/src/aplicacion/editor/PanelIeee.tsx); y renderizado con `RenderProsaMarkdown` de [VisorPropuestaAcademica.tsx](../../TesisMCP/src/funcionalidades/ia/VisorPropuestaAcademica.tsx) en [PantallaAsesor.tsx](../../TesisMCP/src/funcionalidades/asesoria/PantallaAsesor.tsx) cuando `!puedeComentarInstantanea` (preservando intacto el texto plano literal en `puedeComentarInstantanea` para el anclaje UTF-16).
- **Verificación:** Prueba en Chromium real sin recargar `/editor` tras guardar Capítulo 1 → Capítulo 3 en `Citas IEEE` (`0` HTTP `404`, aviso informativo) → `P08` (`29ae9bba`, `SUCCEEDED` en `18.54s` vía `OPENROUTER`, `0` HTTP `409`) y vista de lectura en `/asesor` con `5` encabezados HTML (`h4.propuesta-subtitulo-h2`, `0` marcas `## `, `0` errores de consola/HTTP).

### Fallo 18 — Trazabilidad vacía en jobs fallidos, duplicación menor de encabezados y contexto limitado a pp. 1–3 (resuelto)
- **Síntoma en vivo:**
  1. En el intento fallido `6a158ee9` de `P07` (`OUTPUT_INVALID` tras `61.30s` por devolver `5` ítems en `justificaciones` frente al máximo `4`), `AIGenerationJob.provider` y `AIGenerationJob.model` quedaron vacíos (`""`).
  2. `construir_evidencia_fuentes_prompt` solo inyectaba los primeros 3 extractos (pp. 1–3), exponiendo en tesis peruanas extensas (`NAC1`, `LOC1`) únicamente carátula, acta y declaratoria Turnitin.
  3. El modelo duplicó encabezados consecutivos en `P05`, prefijó `##` en campos de `P19` debajo del `###` de plantilla y generó etiquetas sin tilde en `P07`.
- **Solución:** Ampliación de `_fallar_trabajo` y persistencia de `provider`/`model`/`usage_data` más regla explícita de cardinalidad en [trabajos_ia.py](../../backend/thesis/servicios/trabajos_ia.py); recuperación semántica RAG mediante `CosineDistance` sobre `SourcePassage` (priorizando páginas interiores `page_no > 3` en documentos de `> 10` páginas y distinguiendo preliminares de resultados empíricos) en `construir_evidencia_fuentes_prompt` de [contexto_trabajo_ia.py](../../backend/thesis/servicios/contexto_trabajo_ia.py); y `_limpiar_encabezados_duplicados_md` más etiquetas acentuadas `Teórica`/`Práctica`/`Metodológica`/`Social` en [decisiones_propuesta_ia.py](../../backend/thesis/servicios/decisiones_propuesta_ia.py).
- **Verificación:** `3` regresiones nuevas en [test_generacion_ia.py](../../backend/thesis/tests/test_generacion_ia.py) (`30 passed in 50.52s` junto con [test_consultas_backend.py](../../backend/thesis/tests/test_consultas_backend.py)) y recuperación RAG en vivo sobre `ebd965e7-0e35-49d3-80f0-087e49691e1d` extrayendo pasajes reales de `NAC1` en pp. `59`, `138` (`dotProject` y recomendaciones) y `141` más ficha inicial en p. `1`.

---

## 5. Resultados verificados (API post-fix + Navegador Chromium real + Navegador integrado IDE)

### Sonda HTTP API post-fix (`live_test_postfix.py`)
| Caso probado | Resultado observado |
|---|---|
| `duplicate_layout_to_reading_order` | Re-subida de PDF fallido por `PDF_LAYOUT_UNAVAILABLE` cambiando a `READING_ORDER` → estado final `SUCCEEDED` |
| `ocr_blank_page` | OCR en página 2 en blanco → estado final `SUCCEEDED`, `ocr_required_pages: 0`, `ocr_empty_pages: [2]` |
| `mcp_remote` (`7` herramientas) | `obtener_estado`, `listar_fuentes`, `consultar_extractos`, `consultar_observaciones`, `listar_borradores`, `localizar_frase`, `listar_vinculos_evidencia` → todas `HTTP 200` |

### Prueba end-to-end en navegador Chromium (`live_browser_report.json`)
| Identificador | Flujo verificado en interfaz web | Estado | Detalle observado |
|---|---|---|---|
| `UI_T1_login` | Acceso Tesista e ingreso a `/proyectos` | OK | `/proyectos` |
| `UI_T2_create_project` | Creación y apertura de proyecto desde modal | OK | Proyecto `e57780dc-a85a-463d-854d-da5ae7239a47` |
| `UI_T3_source_pdf_upload_via_fallback` | Carga PDF nativo en local vía fallback multipart | OK | Estado `TEXT_CHECKED` / `Texto extraído` |
| `UI_T4_ocr_pending_page_number_visible` | PDF de 2 págs. con pág. 2 en blanco | OK | `OCR pendiente en 1 pág. (2)` |
| `UI_T5_ocr_blank_page_feedback` | Encolado manual de OCR en pág. 2 | OK | `OCR sin texto detectable en pág. 2` |
| `UI_T6_manuscript_docx_upload_via_fallback` | Subida y conversión de manuscrito DOCX | OK | `status: "READY"` |
| `UI_T7_datasets_recipes_figures_end_to_end` | CSV → Receta `v1` → Figura PNG renderizada | OK | `imgLoaded: true` (`<img>` completa) |
| `UI_T8_owner_sees_submit_chapter_button_by_default` | Tesista entra en `/asesor` | OK | Botón `"Enviar capítulo a revisión"` visible sin cambiar pestaña |
| `UI_A1_advisor_opens_assigned_project_and_review_panel` | Asesor entra al proyecto, abre `/revision` y salta a `/asesor` | OK | `/proyectos/933235dc-6276-464a-8381-9a6d8bd6c734/asesor` |
| `UI_ZERO_UNCAUGHT_ERRORS` | Errores JS o de consola en ambos navegadores | OK | `pageErrors: []`, `consoleErrors: []` |

### Recorrido visible completo en navegador (`http://127.0.0.1:18444`, proyecto `57ecaf9c-1fb0-45c4-9ea3-8e831bf4a63d`)
- **Tesista (`tesista.vivo@utp.edu.pe`):**
  - **`/acceso`, `/proyectos` y `ModalMiCuenta`:** apertura inmediata de proyectos sin recarga, guardado/eliminación de clave personal en `CajaApiKeyIA` y botón `Cerrar sesión` siempre visible en viewport sin scroll (`y = 804.38, height = 38`).
  - **`/tesis`, `/recorrido` y `/editor`:** pasos `P01`–`P05` en estado `Completado`, inspección de `Ver prompt`, formularios visuales (`FormulariosPasosP01P05`), `Editor del recorrido`, `Historial de versiones`, Capítulo 1 (`APPROVED`) en solo lectura, Capítulo 2 (`DRAFT`) editable con guardia de `+ Cita [N]` deshabilitado hasta crear párrafo, `ModalCita` con títulos reales de fuentes e inserción desde `SelectorArtefactos` (`Encuesta Piloto`, `Tabla Descriptiva`, `Puntaje por grupo`).
  - **`/fuentes` y `/artefactos`:** modal de extractos multiformato (`role="dialog"`, página 1 con texto, página 2 con aviso `OCR sin texto detectable en pág. 2` y celdas XLSX `Hoja Metricas · Fila 1..3 · Celdas A1:C1..A3:C3`), ficha Capa 3 confirmada, consulta semántica NotebookLM, manuscritos `READY`, enlace Zotero y pestañas 1–5 de `/artefactos` (citas IEEE C4 y tarjetas DOCX sin solape entre `.tarjeta-insignia` y `<h3>`).
  - **`/ia`:** pestañas `Generación y Propuestas`, `Lotes y Síntesis` y `Arquitectura BYOA & MCP` (alta de conexión `"Agente Vivo UI"` con tokens de un solo uso), además de ciclo en vivo completo sobre `P05` (`job_id=e81bccf1-a967-4142-8fcf-04b8fb624d3e`): cambio a `SUCCEEDED · Pendiente de aceptación`, render automático de `.diferencia-visor` (`Borrador Actual (v2)` vs `Propuesta Nueva`, `Hash de propuesta validada`), salida JSON (`num_parrafos: 3`, `palabras_totales: 455`) y decisión humana explícita mediante **`Rechazar Propuesta`** (`REJECTED` sin modificar el manuscrito canónico; Capítulo 1 restaurado a `APPROVED`).
  - **`/asesor`:** pestaña predeterminada `Revisión de Capítulos y Observaciones`, estado `APPROVED`, `Instantánea congelada #2` y `Auto-aprobados por IA: 0`.
- **Asesor (`asesor.vivo@utp.edu.pe`):** transición limpia desde cierre de sesión del tesista hacia `/proyectos`, `/tesis` (`Ver documento` / `Ver capítulo`), vistas de solo lectura (`/editor` con `Borrador IA` oculto, `/fuentes`, `/recorrido`, `/ia`, `/artefactos`), `/revision` (`1` observación resuelta, `2` snapshots) y salto directo a `/asesor` con `0` errores de consola y `0` respuestas HTTP `>= 400`.

---

## 6. Requisitos operativos locales para memoria del proyecto

Para reproducir o depurar el entorno local sin falsos negativos:

1. **`DJANGO_DEBUG="1"` exacto:** [settings.py](../../backend/config/settings.py) evalúa `os.getenv("DJANGO_DEBUG", "0") == "1"`; valores como `"true"` mantienen `DEBUG=False` y activan reglas de producción.
2. **Tres trabajadores locales desacoplados (`management/commands`):**
   - Documentos: `python backend/manage.py run_document_worker` para procesar `EXTRACT`, `OCR`, `INDEX`, `MANUSCRIPT_CONVERT` y `GROBID` (sin este proceso permanecen en `QUEUED`).
   - Generación IA: `python backend/manage.py run_ai_worker` para trabajos `SERVER` y síntesis de lotes (mientras `TESISMCP_LLM_PROVIDER="DEVELOPMENT_MOCK"` devuelve `{}` por defecto en [desarrollo.py](../../backend/thesis/integraciones/llm/desarrollo.py), fallando validación Pydantic salvo respuesta inyectada en pruebas, clave real en `Mi cuenta -> Clave personal de IA` o ejecución mediante conector BYOA [run_byoa_connector.py](../../backend/thesis/management/commands/run_byoa_connector.py)).
   - Correo saliente: `python backend/manage.py run_email_outbox` para despachar invitaciones y recuperaciones encoladas.
3. **Modelo FastEmbed local (`TESISMCP_FASTEMBED_MODEL_PATH`):** debe apuntar al directorio local `var/models/fastembed/pinned` para indexación y búsqueda semántica offline sin descargas en tiempo de ejecución.
4. **Idiomas Tesseract del sistema operativo:** fuera de Docker, si `/usr/share/tesseract-ocr/5/tessdata/` solo incluye `eng` y `osd` (sin `spa`), el valor por defecto `TESISMCP_OCR_LANGUAGES="spa+eng"` fallará con `OCR_UNAVAILABLE: "Faltan idiomas de Tesseract: spa"`. Solución local: configurar `TESISMCP_OCR_LANGUAGES="eng"` o instalar `tesseract-ocr-spa` en el host.
5. **Dependencia opcional `docling_parse`:** el modo `LAYOUT` requiere `docling_parse` (ausente en el `.venv` base observado), por lo que en ese entorno debe usarse `READING_ORDER` (Poppler + Tesseract OCR).
6. **Aislamiento de `PYTHONPATH` en worktrees:** dado que `.venv` apunta de forma editable al directorio raíz del repositorio, al ejecutar Python/Django/pytest desde otro worktree es obligatorio exportar `PYTHONPATH="$WORKTREE/backend:$WORKTREE"`.

---

## 7. Prueba real no sintética (4 PDFs reales + OpenRouter `:free`)

Con el objetivo de evaluar el sistema fuera de datos sintéticos en redacción extensa, citación documental y presentación sin JSON en pantalla, se ejecutó una corrida real en Chromium (`http://127.0.0.1:18444`) sobre el proyecto dedicado **`"Tesis Real — Protocolo MCP y Trazabilidad Documental"`** (`ebd965e7-0e35-49d3-80f0-087e49691e1d`, `ProjectWorkflow v2 PUBLISHED`, modo `CONFIGURABLE_GRAPH`, `32/32` prompts hidratados) usando `run_ai_worker` real conectado a **OpenRouter** (`nvidia/nemotron-3-ultra-550b-a55b:free` mediante credencial personal cifrada del tesista en BD, sin almacenar claves en el repositorio).

### Corpus real cargado y procesado en `run_document_worker`
| Fuente | PDF real | Páginas físicas | Estado inicial → final | Extractos | Pasajes FastEmbed | Alcance verificado |
|---|---|---:|---|---:|---:|---|
| `INT1` (`9f53b968`) | [INT1_ARIA_Multi_LLM_Framework_2025.pdf](../antecedentes_descargados/INT1_ARIA_Multi_LLM_Framework_2025.pdf) | 34 | `TEXT_CHECKED` | 34 | 114 | Ramírez-Medina et al. (2025): framework ARIA de 4 agentes |
| `INT3` (`7a929342`) | [INT3_CogWriter_Cognitive_Writing_2025.pdf](../antecedentes_descargados/INT3_CogWriter_Cognitive_Writing_2025.pdf) | 13 | `TEXT_CHECKED` | 24 | 118 | Wan et al. (2025): escritura cognitiva, `+22%` sobre GPT-4o, `>10,000` palabras |
| `LOC1` (`1cf74f42`) | [LOC1_UCV_Piura_Sistema_Web_Ingenieria_2024.pdf](../antecedentes_descargados/LOC1_UCV_Piura_Sistema_Web_Ingenieria_2024.pdf) | 96 | `TEXT_CHECKED` | 96 | 272 | Estrada & Navarro (2024): app facial laboral (fuera de dominio, control adversarial) |
| `NAC1` (`9ca59492`) | [NAC1_UNJBG_Sistema_Web_Control_Seguimiento_Tesis.pdf](../antecedentes_descargados/NAC1_UNJBG_Sistema_Web_Control_Seguimiento_Tesis.pdf) | 147 | `OCR_REQUIRED` (pp. `[2, 4]`) → `TEXT_CHECKED` tras OCR selectivo | 146 | 289 | Dávalos Valle (2017): sistema web control/seguimiento tesis UNJBG |

- **Observación real de OCR selectivo (`NAC1`):** `PDF_EXTRACT` extrajo `145` páginas digitales y detectó exactamente `2` páginas preliminares sin capa de texto (`[2, 4]`). Al encolar `OCR` selectivo con `OCRmyPDF/Tesseract` (`f728f2dd`, `TESISMCP_OCR_LANGUAGES="eng"`), la pág. `2` recuperó el acta escaneada del jurado (`1` extracto adicional, total `146`) y la pág. `4` quedó registrada como vacía (`empty_pages: [4]`), promoviendo `NAC1` a `TEXT_CHECKED`. Total indexado en `pgvector`: **`793` pasajes**, más **`2` vínculos C4** (`CANDIDATE`) y pasos previos `P01`–`P04`, `P14`–`P16` con citas textuales literales en `P16`.

### Resultados cuantitativos de generación LLM real (`OPENROUTER` — `nvidia/nemotron-3-ultra-550b-a55b:free`)
| Paso / Capítulo | `job_id` | Estado / Decisión | Latencia | Palabras | Párrafos (no título) | Prom. pal./párrafo | Encabezados | `pre.json-pre` / ` ```json ` |
|---|---|---|---:|---:|---:|---:|---:|---|
| `P05` (Cap. 1, `/ia`) | `454efb0b` | `SUCCEEDED` / `ACCEPTED` | 30.61 s | 689 | 5 | 133.6 | 5 `##` | `0` / `False` |
| `P06` (Cap. 2, `/editor`) | `ba471c48` | `SUCCEEDED` / `ACCEPTED` | 31.12 s | 303 | 5 | 56.2 | 6 (`##`/`###`) | `0` / `False` |
| `P07` intento 1 (`/ia`) | `6a158ee9` | `FAILED` (`OUTPUT_INVALID`, 5 ítems > máx. 4) | 61.30 s | — | — | — | — | — |
| `P07` intento 2 (Cap. 2, `/ia`) | `2211ee35` | `SUCCEEDED` / `ACCEPTED` | 60.04 s | 1,535 | 5 | 302.6 | 6 (`##`/`###`) | `0` / `False` |
| `P19` (Cap. 4, `/ia`) | `a1616aea` | `SUCCEEDED` / `ACCEPTED` | 34.99 s | 938 | 5 | 175.4 | 10 (`##`/`###`) | `0` / `False` |

- **Estado final del manuscrito y exportación:** Capítulo 1 (`689` palabras, cita `[1, p. 1]` anclada a `INT1` en `/editor`), Capítulo 2 (`1,838` palabras tras `P06` + `P07`) y Capítulo 4 (`1,025` palabras tras `P14`–`P16` + `P19`); el flujo `/recorrido` reflejó `10 de 25 tareas activas completadas` (`40%`); la exportación `exportar_borrador_docx` generó archivos ZIP OOXML válidos en **`APA_7`** (`46,163` bytes, `3,696` palabras totales) y **`IEEE`** (`45,644` bytes, `3,696` palabras totales) con `0` bloques ` ```json `.

### Auditoría crítica e imparcial del texto generado (fidelidad contra los PDFs físicos)
1. **Aciertos comprobados:**
   - **Fin de respuestas telegráficas y de JSON crudo:** los párrafos generados promediaron entre `133.6` y `302.6` palabras en `P05`, `P07` y `P19`, renderizados en `<VisorPropuestaAcademica />`, `/editor` (`H2`/`H3`) y DOCX sin exponer `<pre class="json-pre">`.
   - **Citas verificadas con respaldo textual en `INT3` e `INT1`:** `P05`, `P07` y `P19` atribuyeron con fidelidad a Wan et al. (2025) el benchmark `LongGenBench-16K` (`Qwen2.5-14B`), la mejora de `22%` sobre `GPT-4o` y la generación de textos `>10,000` palabras (confirmados en pp. `1`–`2` de `INT3`), así como la arquitectura de cuatro agentes de ARIA (p. `1`, p. `4`) y su diagrama suplementario en p. `20` de `INT1`.
   - **Control adversarial de `LOC1`:** en `P19` el modelo evitó atribuir la tesis facial laboral de Estrada y Navarro (2024) como antecedente de seguimiento de tesis, y en `NAC1` reconoció explícitamente en `P19` que `"el extracto disponible se limita a la ficha catalográfica y el acta de juramento"`.
2. **Deficiencias epistémicas y fallos reales detectados:**
   - **Confusión de nota de sustentación con eficacia empírica (`P07`, `Justificación Practica`):** al recibir el acta de p. `2` recuperada por OCR de `NAC1`, el modelo interpretó que el sistema web de la UNJBG mejoró la eficiencia administrativa `"validado por la aprobación del jurado con nota 13 (regular) [1, p. 2]"`, confundiendo la calificación académica del acta de graduación con los resultados estadísticos reales del capítulo IV de dicha tesis (pp. `100+`, no visibles por inyección restringida a pp. `1`–`3`).
   - **Extrapolación a página de carátula (`P05`):** el modelo atribuyó `"administración de plazos y actas [1, p. 1]"` a la pág. `1` de `NAC1` (portada); en la verificación de texto completo de las `147` páginas, `"plazos"` solo aparece en pp. `54`–`55` y `"actas"` tiene `0` apariciones en todo el PDF.
   - **Cita tangencial de texto preliminar (`P07`, `Justificación Social`):** al disponer de las pp. `2`–`3` de `LOC1` (`Declaratoria de Originalidad` Turnitin), citó `[2, p. 3]` para mencionar normas de originalidad UCV aun cuando el estudio trata reconocimiento facial laboral.
   - **Defectos de forma y fiabilidad del modelo `:free`:** repetición de títulos idénticos `##` en `P05`, superposición de `###` (plantilla) + `##` (LLM) en `P19`, concordancia menor (`"desarrolló e evaluó"` en `P19`), un fallo de cardinalidad en `P07` (`OUTPUT_INVALID` tras `61.30s`) y latencias elevadas (`30.61s`–`61.30s` por llamada).

---

## 8. Evolución CogWriter multi-pasada (`EXTENDED`) y RAG por subsección

### Diagnóstico de compresión en una sola llamada
El análisis directo de `AIGenerationJob.usage_data` en `tesismcp_live` confirmó por qué los borradores iniciales salían cortos (`P05`: `689` pal., `P06`: `303` pal., `P08`: `62` pal., `P19`: `938` pal.) con `nvidia/nemotron-3-ultra-550b-a55b:free`:
1. La capa HTTP ([http_proveedores.py](../../backend/thesis/integraciones/llm/http_proveedores.py)) omitía `max_tokens` y forzaba `response_format: {"type": "json_object"}` en cada paso.
2. En modelos razonadores `:free`, el razonamiento oculto consumía hasta **`76%`–`85%`** de los tokens generados (`P06`: `1,470` de `1,930`; `P08`: `765` de `895`, dejando solo `130` tokens visibles), mientras las plantillas conservaban anclas cortas heredadas (`"250 palabras"` en `P05`; `"30 a 400 caracteres"` en `P08`).

### Solución arquitectónica implementada
- **Prosa Markdown libre y presupuesto explícito ([base.py](../../backend/thesis/integraciones/llm/base.py), [http_proveedores.py](../../backend/thesis/integraciones/llm/http_proveedores.py), [gemini.py](../../backend/thesis/integraciones/llm/gemini.py), [desarrollo.py](../../backend/thesis/integraciones/llm/desarrollo.py)):** método `generar_texto(...)` sin `response_format`, con `max_tokens=4096` (`8192` en `generar_estructurado`), `reasoning: {"effort": "low"}` en OpenRouter con reintento automático ante `HTTP 400`, y limpieza de `<think>...</think>` más bloques externos.
- **RAG focalizado por subsección ([contexto_trabajo_ia.py](../../backend/thesis/servicios/contexto_trabajo_ia.py)):** `construir_evidencia_fuentes_prompt` acepta `consulta_personalizada`, `max_pasajes_por_fuente` (`5` en estándar, `7` en extenso) y `max_chars_pasaje` (`850`–`900`), preservando intactas `_construir_contexto_instantanea` y `_contexto_trabajo_es_actual`.
- **Orquestador multi-pasada ([redaccion_extensa.py](../../backend/thesis/servicios/redaccion_extensa.py), [trabajos_ia.py](../../backend/thesis/servicios/trabajos_ia.py), [contratos_pasos.py](../../backend/thesis/servicios/contratos_pasos.py)):** flujo `EXTENDED` por defecto desde UI para `P05` (`5` subsecciones), `P06` (`1` pasada estructurada con verificación de variables `P04` + `3` de prosa), `P07` (`4` dimensiones separadas + síntesis ejecutiva), `P08` (`2` campos), `P19` (`3` campos) y `P29` (`5` subsecciones), con cola de continuidad (`~150` palabras previas), marcador obligatorio `[COMPLETAR CON DATO EMPÍRICO LOCAL]`, progreso en vivo vía `AIGenerationJob.usage_data["progreso"]` (sin migraciones de BD), cancelación cooperativa y hasta `2` reintentos con espera progresiva ante `HTTP 429`/timeout (fallando cerrado sin persistir borradores incompletos).
- **Plantillas e interfaz ([capitulo_1.py](../../mcp_server/prompts/templates/capitulo_1.py), [capitulo_2.py](../../mcp_server/prompts/templates/capitulo_2.py), [capitulo_4.py](../../mcp_server/prompts/templates/capitulo_4.py), [capitulo_5.py](../../mcp_server/prompts/templates/capitulo_5.py), [capitulo_6.py](../../mcp_server/prompts/templates/capitulo_6.py), [plantilla_recorrido.py](../../backend/thesis/servicios/plantilla_recorrido.py), [PantallaAsistenteIA.tsx](../../TesisMCP/src/funcionalidades/ia/PantallaAsistenteIA.tsx), [PanelBorradorAsistido.tsx](../../TesisMCP/src/aplicacion/editor/PanelBorradorAsistido.tsx)):** `sincronizar_prompts_catalogo_proyecto(..., forzar_catalogo_base=True)` refrescó `13` prompts base en `wf=3` sin sobrescribir prompts editados manualmente; selector `"Tesis extensa por secciones (~1,500–3,000 pal.)"` vs `"Estándar (1 llamada rápida)"` y barra de progreso viva en `/ia` y `/editor`.

### Comparativa empírica antes vs. después en prueba real (`ebd965e7`, `OPENROUTER` · `nvidia/nemotron-3-ultra-550b-a55b:free`)
| Métrica medida | Modo `STANDARD` previo (JSON 1 llamada) | Modo `EXTENDED` multi-pasada (Chromium real) | Variación verificada |
|---|---:|---:|---|
| **`P05` (Cap. 1, Introducción)** | `689` pal. · `5` párr. (`30.6s`, `454efb0b`) | **`2,628` pal. · `21` párr.** (`151.3s`, `5` llamadas, `2cda2b66`) | **`3.8x`** extensión real (`Cap. 1` `Versión 4`) |
| **`P08` (Cap. 2, Originalidad y aporte)** | `62` pal. (`18.5s`, `765/895` tok. ocultos, `29ae9bba`) | **`1,208` pal.** (`466` brecha + `742` aporte; `57.6s`, `2` llamadas, `9245a9c8`) | **`19.5x`** extensión real (`Cap. 2` `Versión 3`, `3,058` pal.) |
| **Consumo / razonamiento en `P05`** | `9,227` prompt · `912/2,064` razonamiento | `56,365` prompt · `3,377/7,813` razonamiento · `64,178` totales | Prosa ampliada pese a mantener acotado el razonamiento |
| **Marcadores de vacío empírico** | Ausentes (`P08` sin detalle local) | **`8`** en `P05` (`2cda2b66`) y **`3`** en `P08` (`9245a9c8`) | Sin fabricación de cifras locales UTP Lima |
| **Exportación DOCX (`APA_7` / `IEEE`)** | `3,696` palabras XML (`46,163` / `45,644` B) | **`6,862` palabras XML** (`52,498` / `52,081` B; `0` bloques ` ```json `) | ZIP/OOXML válido en ambos estilos (`+3,166` pal.) |

### Evaluación imparcial de calidad y limitaciones residuales observadas
1. **Aciertos verificados en vivo:** cero JSON crudo (`pre.json-pre = 0`), encabezados limpios sin duplicación consecutiva, `0` errores de consola y `0` HTTP `>= 400`, citas de páginas interiores reales (`[1, pp. 16, 18, 21, 26, 27, 138, 144, 147]`, `[2, pp. 14, 15, 44, 48]`, `[3, pp. 1, 2, 4, 5, 7, 8]`, `[4, pp. 4, 5, 11, 14, 17]`), diferenciación fiel de `LOC1` como app biométrica ajena al dominio tesis y uso explícito de `[COMPLETAR CON DATO EMPÍRICO LOCAL]`.
2. **Limitaciones y hallazgos pendientes de endurecimiento humano/futuro:**
   - **Deriva arquitectónica no acotada (alucinación técnica):** sin una ficha técnica fija de la arquitectura real en `context_snapshot`, el modelo libre atribuyó al prototipo tecnologías no presentes en TesisMCP (*"blockchain Hyperledger Fabric"*, *"firmas XAdES"*, *"ISO 30300 / ISO 16363"*, *"DSpace"* en `P08`, e incluso un término alemán *"Planung"* en la subsección 4 de `P05`).
   - **Repetición temática entre subsecciones adyacentes:** las subsecciones 4 y 5 de `P05` reiteraron bloques conceptuales (*Hyperledger Fabric*, *heurísticas de Nielsen*, `[1, p. 144, 147]`) porque `_cola_continuidad` solo transfiere las últimas `150` palabras previas y no una memoria acumulativa de puntos cubiertos.
   - **Inconsistencia en el número de capítulos:** `2cda2b66` escribió *"cinco capítulos"* (y una corrida previa `af7415e7` escribió *"seis capítulos"*), frente a los **7 capítulos** reales del recorrido en TesisMCP.
   - **Gramática del marcador y estado de `/ia` al navegar:** algunos `[COMPLETAR CON DATO EMPÍRICO LOCAL]` quedaron insertos en mitad de oración (*"datos que actualmente [COMPLETAR...]"*), y en `/ia` cambiar de ruta hacia `/editor` limpia en memoria el trabajo pendiente antes de aceptar si el usuario no lo incorpora primero.
   - **Latencia y cuota en `:free`:** `2.5` min por `P05` (`64,178` tokens en `5` llamadas) incrementa la exposición a límites de tasa HTTP `429` en proveedores gratuitos, reforzando la necesidad de revisión humana obligatoria antes de aceptar cualquier cambio.

---

## 9. Fallo 19 — Títulos erróneos de 7 capítulos, pasos ocultos en Capítulos 3/5/6/7 y tareas piloto inactivas en `/editor` (resuelto)

- **Síntoma en vivo:** Al inspeccionar los Capítulos `3`, `5`, `6` y `7` en `/editor`, sus borradores figuraban legítimamente vacíos (`Versión 0`, `0` bloques) por estar aún `PENDING`, pero la barra lateral izquierda ([PanelEstructura.tsx](../../TesisMCP/src/aplicacion/editor/PanelEstructura.tsx)) mostraba subtítulos desactualizados de un modelo de 5 capítulos (por ejemplo, rotulaba al Cap. `1` como *"Planteamiento del problema"*, al Cap. `3` como *"Metodología"*, al Cap. `5` como *"Conclusiones y recomendaciones"* y dejaba sin título a Cap. `6` y `7`) e imprimía el aviso falso `"Este capítulo no tiene pasos de metodología asignados."` porque solo leía `StepProgress` completados en lugar de las tareas del recorrido. Adicionalmente, por heredarse `PILOT_LAST_ACTIVE_STEP = 25` en proyectos piloto nuevos, `P26–P32` nacían inactivos en `wf=3` sin advertencia explícita en [PanelBorradorAsistido.tsx](../../TesisMCP/src/aplicacion/editor/PanelBorradorAsistido.tsx).
- **Causa raíz y diseño preservado:** [etiquetas.ts](../../TesisMCP/src/aplicacion/editor/etiquetas.ts) (`obtenerRecursosRecorrido`) descartaba las tareas del recorrido y [useEstadoEditor.ts](../../TesisMCP/src/aplicacion/editor/useEstadoEditor.ts) no pasaba `tareasRecorrido` a [PanelEstructura.tsx](../../TesisMCP/src/aplicacion/editor/PanelEstructura.tsx). Se mantuvo `PILOT_LAST_ACTIVE_STEP = 25` intacto en [plantilla_recorrido.py](../../backend/thesis/servicios/plantilla_recorrido.py) por compatibilidad con [test_api_recorridos.py](../../backend/thesis/tests/test_api_recorridos.py).
- **Solución:**
  1. [etiquetas.ts](../../TesisMCP/src/aplicacion/editor/etiquetas.ts), [useEstadoEditor.ts](../../TesisMCP/src/aplicacion/editor/useEstadoEditor.ts) y [VistaEditor.tsx](../../TesisMCP/src/aplicacion/VistaEditor.tsx) propagan `tareasRecorrido` (`w.published?.tasks ?? w.draft?.tasks`).
  2. [PanelEstructura.tsx](../../TesisMCP/src/aplicacion/editor/PanelEstructura.tsx) y [index.css](../../TesisMCP/src/index.css) corrigen `TITULOS_CAPITULO` a los 7 títulos oficiales alineados con [catalogo_pasos.py](../../backend/thesis/catalogo_pasos.py) y renderizan todos los pasos del capítulo (`✓` completado, `•` pendiente activo, `○ (inactivo)` cuando `!t.is_active`).
  3. [PanelBorradorAsistido.tsx](../../TesisMCP/src/aplicacion/editor/PanelBorradorAsistido.tsx) etiqueta `(Inactiva)` las tareas desactivadas y deshabilita el botón de envío con aviso claro hasta habilitarlas en `/recorrido`.
  4. En el proyecto real `ebd965e7` (`wf=3`), se activaron `P26–P32` (`32/32` activas con hash recalculado).
- **Verificación:** `tsc --noEmit` (`0` errores), `vite build` (`1.07s`), `pages-proxy` (`9/9`), `pruebas:e2e` (`11 passed in 22.6s`) y comprobación en Chromium real sobre Capítulos `1`–`7` (`P09–P12`, `P21–P24`, `P25–P29` y `P30–P32` visibles sin mensaje falso, Cap. 6 + `P29` en modo `EXTENDED` habilitado, `0` errores de consola/HTTP).

---

## 10. Fallos 20 y 21 — Generación real completa de Capítulos 3, 5, 6 y 7 (`P09–P12`, `P21–P32`) y coherencia de dependencias (resuelto)

### Diagnóstico y hallazgos descubiertos en vivo
1. **Fallo 20 (Capítulos 3, 5, 6 y 7 vacíos y 4 brechas de flujo/formato):**
   - El historial de peticiones y `StepProgress` en `tesismcp_live` confirmó que nunca se habían ejecutado trabajos para Cap. `3` (`P09–P12`), Cap. `5` (`P21–P24`), Cap. `6` (`P25–P29`) ni Cap. `7` (`P30–P32`).
   - Al preparar su ejecución encadenada se identificaron 4 brechas concretas: (a) cotas `max_length` estrechas (`250`/`300`) en [contratos_pasos.py](../../backend/thesis/servicios/contratos_pasos.py) para `P09Output.objetivo_general`, `P10Output.pregunta_general`, `ItemCuestionario` y `PreguntaGuia`; (b) ausencia de inyección determinista de invariantes entre pasos en [trabajos_ia.py](../../backend/thesis/servicios/trabajos_ia.py) (`VERBOS_BLOOM_PERMITIDOS`, variables exactas de `P04`/`P11`, cardinalidades 1 a 1 con `P06`/`P09`, equivalencia `SCOPE_EQUIVALENCE` `P11 -> P25`, pares exactos `(VariableDimension, Indicator)` de `P12 -> P30`, y prohibición de inventar piloto en `P32`); (c) [redaccion_extensa.py](../../backend/thesis/servicios/redaccion_extensa.py) no pasaba al redactor `P29` (`EXTENDED`) las salidas aceptadas de `P11`, `P12` y `P25–P28`; y (d) [decisiones_propuesta_ia.py](../../backend/thesis/servicios/decisiones_propuesta_ia.py) delegaba `P10–P12`, `P21–P28` y `P30–P32` al formateador genérico con claves `snake_case`.
2. **Fallo 21 (4 dependencias rotas en `BASE_DEPENDENCIES` bloqueando `P18`, `P24`, `P27` y `P29`):**
   - Al intentar aceptar la primera propuesta válida de `P24` (`523268ad`), [pasos.py](../../backend/thesis/servicios/pasos.py) rechazó el guardado con `PREREQUISITE_LOCKED: Dependencias no satisfechas para P24: completa P23.modelo_conceptual antes de continuar` (y el reintento `1ea1f014` falló en `P24Output` con `1 < 2` ítems).
   - La auditoría cruzada de todas las dependencias de [plantilla_recorrido.py](../../backend/thesis/servicios/plantilla_recorrido.py) contra `CONTRACTS` descubrió **4 campos `required_field` inexistentes en los contratos destino**: `P17.patrones_metodologicos`, `P23.modelo_conceptual`, `P26.tecnicas` y `P28.consentimiento_informado`.

### Soluciones aplicadas y verificadas
- **Endurecimiento de contratos, coherencia, `P29` extenso y formato ([contratos_pasos.py](../../backend/thesis/servicios/contratos_pasos.py), [trabajos_ia.py](../../backend/thesis/servicios/trabajos_ia.py), [redaccion_extensa.py](../../backend/thesis/servicios/redaccion_extensa.py), [decisiones_propuesta_ia.py](../../backend/thesis/servicios/decisiones_propuesta_ia.py)):**
  - Ampliación de límites de longitud en `P09`, `P10`, `ItemCuestionario` y `PreguntaGuia`.
  - Función `_construir_reglas_consistencia_paso` (reutilizando `_obtener_salida_paso_completado` sobre `StepProgress.output_json`) para `P09–P12`, `P22`, `P25` y `P30–P32`.
  - Contexto `_construir_contexto_etapas_previas` (`P11`, `P12`, `P25–P28`) conectado a `_ejecutar_secciones_markdown` para `P29`.
  - Formateadores dedicados `_FORMATEADORES_PASO` + `_etiqueta_catalogo` para `P10–P12`, `P21–P28` y `P30–P32`, limpiando encabezados y cercas ```mermaid duplicadas.
- **Corrección de plantilla y compatibilidad legado ([plantilla_recorrido.py](../../backend/thesis/servicios/plantilla_recorrido.py), [pasos.py](../../backend/thesis/servicios/pasos.py), [ejecucion_recorrido.py](../../backend/thesis/servicios/ejecucion_recorrido.py)):**
  - Mapeo en `BASE_DEPENDENCIES` hacia campos reales: `P17.ejes_tematicos`, `P23.descripcion_relaciones`, `P26.tecnicas_seleccionadas` y `P28.principios_eticos_aplicados`.
  - Helper `resolver_campo_requerido_dependencia` para aceptar tanto campos canónicos como los 4 alias legados en recorridos publicados sin requerir migraciones; reparación explícita en `wf=3` (`content_sha256`: `538210d5c5c86f2e36fec1d3e870e750f06a5ec355d5917f9be2026de90b9247`).
- **Pruebas unitarias añadidas ([test_generacion_ia.py](../../backend/thesis/tests/test_generacion_ia.py), [test_servicio_recorridos.py](../../backend/thesis/tests/test_servicio_recorridos.py)):**
  - Cobertura determinista para `_construir_reglas_consistencia_paso`, `_construir_contexto_etapas_previas`, `formatear_propuesta_markdown` y consistencia `BASE_DEPENDENCIES <-> CONTRACTS` (`39 passed in 103.18s`).

### Ejecución real encadenada en vivo (`ebd965e7`, `OPENROUTER` · `nvidia/nemotron-3-ultra-550b-a55b:free`)
| Paso | Job ID (8 chars) | Modo | Estado final | Duración | Tokens (In / Out / Raz.) | Cap. | Palabras tras aceptar |
|---|---|---|---|---:|---|---:|---:|
| `P09` | `53c744ab` | `STANDARD` | `SUCCEEDED` · Aceptado | `26.07s` | `6,869` (`5,501`/`1,368`/`1,113`) | `3` | `159` |
| `P10` | `9b3b0a3c` | `STANDARD` | `SUCCEEDED` · Aceptado | `14.04s` | `6,350` (`5,342`/`1,008`/`760`) | `3` | `320` |
| `P11` | `41aa28a1` | `STANDARD` | `SUCCEEDED` · Aceptado | `24.05s` | `7,599` (`5,742`/`1,857`/`1,565`) | `3` | `497` |
| `P12` | `ae96901a` | `STANDARD` | `SUCCEEDED` · Aceptado | `16.04s` | `7,087` (`5,838`/`1,249`/`561`) | `3` | `869` |
| `P21` | `7e278188` | `STANDARD` | `SUCCEEDED` · Aceptado | `40.08s` | `7,558` (`5,599`/`1,959`/`896`) | `5` | `501` |
| `P22` | `1781a33d` | `STANDARD` | `SUCCEEDED` · Aceptado | `46.07s` | `8,599` (`6,118`/`2,481`/`506`) | `5` | `1,552` |
| `P23` | `2bc002bd` | `STANDARD` | `SUCCEEDED` · Aceptado | `28.06s` | `7,047` (`5,477`/`1,570`/`627`) | `5` | `2,128` |
| `P24` #1 | `523268ad` | `STANDARD` | Rechazado (`PREREQUISITE_LOCKED` Fallo 21) | `34.07s` | `7,979` (`5,811`/`2,168`/`799`) | `5` | `—` |
| `P24` #2 | `1ea1f014` | `STANDARD` | `FAILED` (`OUTPUT_INVALID`, `1 < 2`) | `24.05s` | `6,937` (`5,835`/`1,102`/`366`) | `5` | `—` |
| `P24` #3 | `6d30d36d` | `STANDARD` | `SUCCEEDED` · Aceptado (tras fix) | `20.11s` | `7,352` (`5,909`/`1,443`/`635`) | `5` | `2,623` |
| `P25` | `555b7864` | `STANDARD` | `SUCCEEDED` · Aceptado | `34.07s` | `7,255` (`5,445`/`1,810`/`682`) | `6` | `652` |
| `P26` | `c32cd1c1` | `STANDARD` | `SUCCEEDED` · Aceptado | `30.06s` | `7,047` (`5,511`/`1,536`/`515`) | `6` | `1,246` |
| `P27` | `c83d97f6` | `STANDARD` | `SUCCEEDED` · Aceptado | `12.03s` | `6,573` (`5,793`/`780`/`603`) | `6` | `1,359` |
| `P28` | `103f3f40` | `STANDARD` | `SUCCEEDED` · Aceptado | `38.08s` | `6,476` (`5,002`/`1,474`/`718`) | `6` | `1,822` |
| `P29` | `9587b866` | `EXTENDED` | `SUCCEEDED` (`5` subsecciones) · Aceptado | `118.17s` | `65,786` (`57,846`/`7,940`/`2,956`) | `6` | `2,948` |
| `P30` | `1f70fd50` | `STANDARD` | `SUCCEEDED` · Aceptado | `24.07s` | `8,354` (`6,242`/`2,112`/`1,242`) | `7` | `403` |
| `P31` | `7d77bcb7` | `STANDARD` | `SUCCEEDED` · Aceptado | `24.06s` | `7,371` (`5,915`/`1,456`/`450`) | `7` | `907` |
| `P32` | `9669ad44` | `STANDARD` | `SUCCEEDED` · Aceptado | `10.05s` | `6,394` (`5,871`/`523`/`346`) | `7` | `1,010` |

### Estado consolidado de los 7 capítulos, DOCX y verificación visual
| Capítulo | Revisión | Palabras Markdown | Marcadores `[COMPLETAR...]` | Estado en `/editor` (Chromium) |
|---|---:|---:|---:|---|
| Cap. 1 (`P01–P05`) | `rev 4` | `2,628` | `8` | Renderizado limpio (`P01–P05` `✓`) |
| Cap. 2 (`P06–P08`) | `rev 3` | `3,058` | `3` | Renderizado limpio (`P06–P08` `✓`) |
| Cap. 3 (`P09–P12`) | `rev 4` | `869` | `0` | `831` pal. DOM · `4` H2 · `9` H3 · `25` `<li>` (`✓P09–P12`, `0` JSON/`snake_case`) |
| Cap. 4 (`P14–P16, P19`) | `rev 1` | `1,025` | `0` | Renderizado limpio (`P13, P17, P18, P20` pendientes) |
| Cap. 5 (`P21–P24`) | `rev 4` | `2,623` | `0` | `2,596` pal. DOM · `4` H2 · `15` H3 · `27` `<p>` (`✓P21–P24`, `0` JSON/`snake_case`) |
| Cap. 6 (`P25–P29`) | `rev 5` | `2,948` | `8` | `2,942` pal. DOM · `1` H2 · `5` H3 · `14` `<p>` (`✓P25–P29`, `0` errores consola/HTTP) |
| Cap. 7 (`P30–P32`) | `rev 3` | `1,010` | `1` | `977` pal. DOM · `3` H2 · `6` H3 · `24` `<li>` (`✓P30–P32`, `0.0` / `REQUIERE_REVISION`) |

- **Exportación DOCX real (`exportar_borrador_docx`):** `APA_7` e `IEEE` generaron `358` párrafos y **`16,158` palabras XML** cada uno, incluyendo explícitamente los encabezados **`Capítulo 1` a `Capítulo 7`** completos.
- **Trazabilidad honesta de `P32`:** `coeficiente_confiabilidad_obtenido = 0.0`, `estado_instrumento = "REQUIERE_REVISION"`, `tamanio_muestra_piloto = 30` (planificado nominal) y ajuste explícito con `[COMPLETAR CON DATO EMPÍRICO LOCAL]` al no existir pilotaje empírico ejecutado en campo.
- **Observaciones imparciales pendientes de revisión humana:**
  1. En `Ch5` (`P21` inicial), el modelo `:free` incluyó el año dentro de `autores_principales` además de `anio_origen` (generando sufijos dobles como `(..., 2000), 2000`). **Fe de erratas respecto a la nota previa de este punto:** tras verificar `DocumentoFuente.authors_json`, se confirmó que `Joaquin Ramirez-Medina` **sí** es el primer autor real de la fuente `[1]` (*Accelerating Scientific Research Through a Multi-LLM Framework*, junto a `Mohammadmehdi Ataei` y `Alidad Amirfazli`), por lo que la referencia a `"Ramírez-Medina"` estaba respaldada por el PDF aunque persistiera el fallo de formato de año doble (corregido en Sprint 6).
  2. Tras aceptar `P30–P32` (`lock_version = 53`), capítulos previos como el `6` muestran correctamente en el editor el aviso de estado anterior (*"El documento se creó con un estado anterior del proyecto..."*) hasta que el tesista revise y guarde o genere instantánea (alcance acotado por capítulo y dependencias upstream en Sprint 6).
  3. Quedan `4` pasos opcionales/complementarios de Cap. `4` en estado pendiente en `ebd965e7` (`P13, P17, P18, P20`; `28/32` pasos completados).

---

## 11. Sprint 6 — Citas estructuradas, DOCX canónico unificado, `is_stale` por capítulo, Mermaid SVG y recuperación `/ia` (resuelto)

### Cambios implementados (sin migraciones de BD; `68` modelos / `63` migraciones sin cambios)
1. **Extracción de citas estructuradas y reemplazo in-place de secciones ([citas_ia.py](../../backend/thesis/servicios/citas_ia.py), [decisiones_propuesta_ia.py](../../backend/thesis/servicios/decisiones_propuesta_ia.py), [contexto_trabajo_ia.py](../../backend/thesis/servicios/contexto_trabajo_ia.py)):**
   - Extracción de `resolver_fuentes_ordenadas_trabajo(job)` para alinear índices `[N]` con los documentos fuente del trabajo IA.
   - Nuevo módulo `citas_ia.py` (`extraer_citas_estructuradas_arbol`, `sanear_citas_para_guardar`) que convierte referencias `[N, p. X]` dentro de bloques `paragraph` en citas estructuradas deduplicadas, preservando `[COMPLETAR CON DATO EMPÍRICO LOCAL]`, marcadores fuera de rango y puntuación limpia; las listas (`bullet_list`, `ordered_list`) conservan texto literal porque `ChapterCitationOccurrence` solo admite bloques `paragraph`.
   - `_combinar_bloques_seccion` reemplaza in-place secciones `## PXX.` existentes al aceptar regeneraciones (`obtener_ia_documento_diff` y `aceptar_ia_propuesta`).
2. **Exportación DOCX canónica sobre el borrador vivo y formato `P21` ([exportaciones.py](../../backend/thesis/servicios/exportaciones.py), [catalogo_pasos.py](../../backend/thesis/catalogo_pasos.py), [decisiones_propuesta_ia.py](../../backend/thesis/servicios/decisiones_propuesta_ia.py)):**
   - `exportar_borrador_docx` prioriza `ChapterDocument.current_revision` (con respaldo en `ChapterRevision`) y utiliza `TITULOS_CAPITULO` (`1..7`), manteniendo numeración IEEE global compartida (`mapa_numeros_ieee`, `referencias_globales`) y consolidando una sola sección final `Referencias` (`_render_referencias_ieee`, `_render_referencias_apa`).
   - `_formatear_p21` evita años duplicados cuando `autores_principales` ya incluye el año.
3. **Obsolescencia (`is_stale`) acotada por capítulo y dependencias upstream ([documentos_capitulo.py](../../backend/thesis/servicios/documentos_capitulo.py), [envio_capitulo.py](../../backend/thesis/servicios/envio_capitulo.py)):**
   - `documento_capitulo_desactualizado` aplica recorrido BFS sobre `WorkflowDependency` para evaluar únicamente pasos del mismo capítulo y predecesores upstream transitivos (evitando falsos avisos en Capítulos `1–6` al avanzar en Capítulos posteriores). Conectado en `obtener_capitulo_documento`, `guardar_capitulo_documento` y `enviar_capitulo`.
4. **Anti-deriva tecnológica, guía estructural, memoria acumulativa y recuperación `/ia` ([redaccion_extensa.py](../../backend/thesis/servicios/redaccion_extensa.py), [trabajos_ia.py](../../backend/thesis/servicios/trabajos_ia.py), [rutas_generacion.py](../../backend/thesis/api/rutas_generacion.py)):**
   - Regla anti-deriva tecnológica en `_sistema_redaccion_academica` (#5) y en prompt `STANDARD` (#6), `_construir_guia_estructura_tesis` enlazado a `P05` y memoria acumulativa `resumenes_previos` en `_ejecutar_secciones_markdown` / `_redactar_subseccion`.
   - Nuevo listado de trabajos IA del proyecto (`listar_trabajos_generacion_proyecto`, `GET /api/v1/projects/{project_id}/ai-jobs`).
5. **Frontend editorial y rehidratación `/ia` ([VisorDiagramaMermaid.tsx](../../TesisMCP/src/aplicacion/editor/VisorDiagramaMermaid.tsx), [PanelDocumento.tsx](../../TesisMCP/src/aplicacion/editor/PanelDocumento.tsx), [VisorPropuestaAcademica.tsx](../../TesisMCP/src/funcionalidades/ia/VisorPropuestaAcademica.tsx), [LienzoContinuo.tsx](../../TesisMCP/src/aplicacion/editor/LienzoContinuo.tsx), [PantallaAsistenteIA.tsx](../../TesisMCP/src/funcionalidades/ia/PantallaAsistenteIA.tsx), [generacion.ts](../../TesisMCP/src/api/generacion.ts), [index.css](../../TesisMCP/src/index.css), [package.json](../../TesisMCP/package.json)):**
   - Renderizado lazy de diagramas Mermaid (`mermaid@12.3.0`, `securityLevel: "strict"` y fallback seguro ante errores sintácticos) en `/editor` y `/ia`.
   - `LienzoContinuo` asigna índices IEEE por primera aparición única de `source_id` (`Map<string, number>`) con tooltip de página y modo APA, y `PanelDocumento` ordena las citas únicas según su aparición en `borrador.blocks`.
   - `PantallaAsistenteIA` rehidrata trabajos activos o pendientes (`QUEUED`, `RUNNING`, `PENDING_ACCEPTANCE`) al montar la vista mediante `listarTrabajosGeneracion`.

### Verificación automatizada y estado en vivo (`ebd965e7`)
- **Baterías automatizadas:**
  - Backend (5 suites: [test_generacion_ia.py](../../backend/thesis/tests/test_generacion_ia.py), [test_flujo_academico.py](../../backend/thesis/tests/test_flujo_academico.py), [test_consultas_backend.py](../../backend/thesis/tests/test_consultas_backend.py), [test_apariciones_citas.py](../../backend/thesis/tests/test_apariciones_citas.py), [test_instantaneas_capitulo.py](../../backend/thesis/tests/test_instantaneas_capitulo.py)): **`65 passed in 151.67s`**.
  - Frontend: `./node_modules/.bin/tsc --noEmit -p tsconfig.json` (**`0` errores**), `pnpm build` (**`6.55s`**, chunks lazy de Mermaid), `node tests/pages-proxy.test.mjs` (**`9/9`**), `pnpm pruebas:e2e` (**`11 passed (33.4s)`**).
- **Regeneración real (`OPENROUTER`), backfill de citas y exportación DOCX en `ebd965e7`:**
  - **`P05`** (`job=d26c86fc-86a5-41c8-b210-949a872baa18`): `292.51s`, `44,995` tokens, `33` grupos / `37` apariciones -> Cap. `1` `rev 5`, `2,576` palabras, `0` términos de deriva tecnológica.
  - **`P21`** (`job=9d2c431b-d9b4-4549-bf5a-454c0782d7ce`): `60.09s`, `9,553` tokens, `8` citas, reemplazo in-place de `## P21.` -> Cap. `5` `rev 6`, `2,586` palabras, `0` años duplicados y `0` deriva.
  - **Backfill de citas en Capítulos `2–7` (sin regenerar prosa):** Cap. `2` `rev 4` (`23` grupos / `25` filas), Cap. `3` `rev 5` (`1` grupo / `1` fila; `8` literales en listas), Cap. `4` `rev 2` (`11` grupos / `11` filas), Cap. `5` `rev 6` (`25` grupos / `27` filas totales; `6` literales en listas), Cap. `6` `rev 6` (`21` grupos / `22` filas), Cap. `7` `rev 3` (`0` grupos; `8` literales en listas). Total en BD viva: **`123` filas `ChapterCitationOccurrence`** (subiendo desde `2`).
  - **`is_stale == False`** comprobado en los **7 / 7 capítulos** (`1..7`).
  - **DOCX canónico (`exportar_borrador_docx`):** `APA_7` (`248` párrafos, **`14,553` palabras XML**) e `IEEE` (`249` párrafos, **`14,078` palabras XML**), ambos con `Capítulo 1.` a `Capítulo 7.` y **`1` única sección `Referencias`**.
- **Verificación visual en Chromium (`http://127.0.0.1:18444`, sesión `tesista.vivo@utp.edu.pe`):**
  - `0` errores de consola y `0` respuestas HTTP `>= 400` en todo el recorrido; en `/ia`, `GET /api/v1/projects/ebd965e7-0e35-49d3-80f0-087e49691e1d/ai-jobs` respondió HTTP `200`.
  - `0 / 7` capítulos mostraron el aviso falso de estado anterior en `/editor`.
  - **Capítulo `1`:** pestaña `Citas IEEE` con `4` referencias y `33` marcas (`37` chips inline usando únicamente `[1]`–`[4]`, `0` duplicados adyacentes, `0` ocurrencias de *Hyperledger*, *XAdES*, *Planung* ni *"cinco capítulos"*).
  - **Capítulo `5`:** títulos de `P21` sin años duplicados; diagrama Mermaid renderizado como `<svg>` real dentro de `.mermaid-tarjeta` (`260 × 160.66 px` en APA 7 y `122 × 75.38 px` en IEEE, `0` fallbacks de error); pestaña `Citas IEEE` con `4` referencias y `25` marcas; conmutación de selector `IEEE (2 col.)` (`33` chips inline usando exclusivamente `[1]`–`[4]`, sin numeración creciente `[1]...[25]`) <-> `APA 7 (1 col.)`. Captura final verificada: `final_step_293.png`.

### Observaciones imparciales residuales tras Sprint 6
1. Persisten **`22` citas literales `[N, p. X]`** en bloques `bullet_list`/`ordered_list` (Cap. `3`: `8`; Cap. `5`: `6`; Cap. `7`: `8`) debido a que `ChapterCitationOccurrence` solo admite bloques de tipo `paragraph`.
2. Al no haberse regenerado en vivo en Sprint 6 los pasos antiguos de Cap. `2` (`P08`) ni `P23`, el Cap. `2` conserva mención residual a `"DSpace"` y en Cap. `5` convive la cita textual heredada `(Ramírez-Medina et al., 2025, p. 11)` junto a `[4]` en párrafos previos al diagrama; adicionalmente, en modo `APA 7`, cuando falta metadato de autor en el chip, muestra el título completo y año.
3. Siguen pendientes en `ebd965e7` los `4` pasos complementarios de Cap. `4` (`P13, P17, P18, P20`; `28/32` completados), así como la curación humana de marcadores `[COMPLETAR CON DATO EMPÍRICO LOCAL]`.

---

## 12. Sprint 7 — Autores reales, DOCX profesional, UX editorial, completado `32/32`, ciclo Asesor en Cap. `1` e integración local a `main` (resuelto)

### Cambios implementados (sin migraciones de BD; `68` modelos / `63` migraciones intactos)
1. **Autores reales en PDFs subidos, formateadores `P13/P17/P18` y reglas `P20/P23` ([serializacion_fuentes.py](../../backend/thesis/servicios/serializacion_fuentes.py), [decisiones_propuesta_ia.py](../../backend/thesis/servicios/decisiones_propuesta_ia.py), [trabajos_ia.py](../../backend/thesis/servicios/trabajos_ia.py)):**
   - `_presentar` expone `"title"` cuando `kind == EXTERNAL` o `bibliography_confirmed`, y expone `"authors"` cuando `kind == EXTERNAL`, `bibliography_confirmed` o `authors_json` está poblado (preservando `None` en cargas sin metadatos ni confirmación y manteniendo `title_verified_against_cover: False`).
   - Registro de `_formatear_p13`, `_formatear_p17` y `_formatear_p18` en `_FORMATEADORES_PASO`.
   - `_construir_reglas_consistencia_paso` incorpora reglas estrictas para `P20` (restringido a fuentes verificadas) y `P23` (solo citas `[N, p. X]` + `diagrama_mermaid` válido, reforzado también en la regla #3 del prompt `STANDARD`).
2. **Exportación DOCX profesional ([exportaciones.py](../../backend/thesis/servicios/exportaciones.py)):**
   - `_agregar_runs_markdown` renderiza `**negrita**`, `*cursiva*` y `` `código` `` como *runs* reales de Word en párrafos, citas en bloque y listas.
   - `_resolver_fuentes_catalogo_proyecto` y `_agregar_item_lista_con_citas` formatean citas `[N, p. X]` dentro de `bullet_list` / `ordered_list` según el perfil activo (`APA_7` o `IEEE`), integrando sus fuentes en las referencias globales y preservando `[COMPLETAR CON DATO EMPÍRICO LOCAL]`.
   - `_es_codigo_mermaid` y `_agregar_bloque_mermaid_docx` transforman bloques `code_block` con sintaxis Mermaid en una tabla enmarcada limpia (`Figura · Diagrama conceptual`, subgrafos y relaciones con flechas etiquetadas) sin volcar sintaxis cruda `flowchart`.
   - `exportar_capitulo_documento_docx` utiliza el encabezado oficial `Capítulo {n}. {TITULOS_CAPITULO[n]}`.
3. **Pulido editorial en `/editor` ([fuentesCita.ts](../../TesisMCP/src/aplicacion/editor/fuentesCita.ts), [etiquetas.ts](../../TesisMCP/src/aplicacion/editor/etiquetas.ts), [citas.ts](../../TesisMCP/src/aplicacion/editor/citas.ts), [VisorDiagramaMermaid.tsx](../../TesisMCP/src/aplicacion/editor/VisorDiagramaMermaid.tsx), [LienzoContinuo.tsx](../../TesisMCP/src/aplicacion/editor/LienzoContinuo.tsx), [PanelDocumento.tsx](../../TesisMCP/src/aplicacion/editor/PanelDocumento.tsx), [PanelEstructura.tsx](../../TesisMCP/src/aplicacion/editor/PanelEstructura.tsx), [useEstadoEditor.ts](../../TesisMCP/src/aplicacion/editor/useEstadoEditor.ts), [VistaEditor.tsx](../../TesisMCP/src/aplicacion/VistaEditor.tsx), [Aplicacion.tsx](../../TesisMCP/src/Aplicacion.tsx), [index.css](../../TesisMCP/src/index.css)):**
   - Nuevo helper `fuentesCita.ts` que resuelve metadatos reales desde `confirmed_bibliography` → `authors`/`title` → `reference_snapshot`, formatea citas `[N, p. X]` en listas de forma *lossless* (`data-lista-cita-raw`) y ordena las referencias por `(bloque, position)` en paridad exacta entre chips inline y pie `Referencias`.
   - `VisorDiagramaMermaid` incorpora modal *Ampliar* con zoom `50%`–`250%`, descarga `PNG` (`2×`), descarga `SVG` y toggle *Ver/Editar código*; `LienzoContinuo` lo monta inline mediante `createPortal` en `.hoja-mermaid-ancla` (eliminando `<pre>` crudo y el duplicado al pie de `PanelDocumento`).
   - Clic en chips de cita abre popover interactivo `.cita-popover` (metadatos reales, edición de localizador `locator` y retiro de cita) en reemplazo del `window.confirm` directo.
   - `PanelDocumento` y `VistaEditor` reemplazan cabeceras de demo por el título oficial del capítulo (`TITULOS_CAPITULO`), título del proyecto y usuario real (`usuario.display_name`); `PanelEstructura` muestra autores reales en la pestaña `Fuentes` y convierte «Secciones del borrador» en botones con desplazamiento suave; `reemplazarEnCapitulo` opera también sobre párrafos citados ajustando offsets Unicode (`reemplazarTextoConCitas`).

### Verificación automatizada y ejecución en vivo sobre `ebd965e7`
- **Pruebas unitarias y frontend:**
  - Nuevas pruebas en [test_fuentes.py](../../backend/thesis/tests/test_fuentes.py), [test_flujo_academico.py](../../backend/thesis/tests/test_flujo_academico.py) y [test_generacion_ia.py](../../backend/thesis/tests/test_generacion_ia.py): **`3 passed in 6.35s`** (la suite completa backend se valida íntegramente en la puerta DoD).
  - Frontend tras los últimos cambios: `./node_modules/.bin/tsc --noEmit -p tsconfig.json` (**`0` errores**), `pnpm build` (**`7.95s`**), `node tests/pages-proxy.test.mjs` (**`9/9`**), Playwright E2E (**`11 passed (36.2s)`**).
- **Completado `32/32` y regeneración en vivo (`OPENROUTER` · `nvidia/nemotron-3-ultra-550b-a55b:free`):**
  - `P13` (`job=b1dcf6e0-d052-4266-8373-74a2e8dbedb1`, `20.04s`, `6,126` tokens, `11` citas, tras 1 rechazo `string_too_long` <= 500), `P17` (`31dbac65`, `34.10s`, `8,144` tokens, `11` citas), `P18` (`135f4e0e`, `112.13s`, `7,904` tokens, `23` citas), `P20` (`34ef3641`, `46.07s`, `7,816` tokens, `23` citas).
  - Regeneración de **`P08`** (`d518fcd1`, `118.13s`, `9,731` tokens, `23` citas -> Cap. `2` `rev 5`, **`0` ocurrencias de `"DSpace"`**) y **`P23`** (`925a6305`, `78.10s`, `9,499` tokens, `22` citas -> Cap. `5` `rev 7`, tras 1 rechazo por `diagrama_mermaid` requerido).
- **Ciclo completo de Asesor sobre Capítulo 1 (`ebd965e7`):**
  - `tesista.vivo@utp.edu.pe` envió Cap. `1` (`DRAFT` -> `READY`, Snapshot #1 `06cc89df`), `asesor.vivo@utp.edu.pe` registró observación anclada (`comment_id=2`, texto `"ción sobre sistemas de gestión y seg"`) y decidió `REQUEST_CHANGES` (`CHANGES_REQUESTED`), tesista guardó ajuste (`rev 6`) y reenvió Snapshot #2 (`bd1dd7bc`), asesor resolvió la observación (`RESOLVED`) y aprobó (`APPROVE` -> **`APPROVED`**).
  - Exportación congelada aprobada (`exportar_instantanea_aprobada_docx` Cap. `1`): `APA_7` (`34` párrafos, `2,962` palabras, `1` sección `Referencias`, `0` marcadores crudos) e `IEEE` (`35` párrafos, `2,818` palabras, `1` sección `Referencias`, `0` marcadores crudos).
  - Estado consolidado final en BD viva (`ebd965e7`): **`32/32` pasos completados**, Cap. `1` `APPROVED`, Cap. `2–7` `DRAFT`, **`is_stale == False` en 7 / 7 capítulos**.
  - Exportación DOCX completa (`exportar_borrador_docx`): **`APA_7`** (`276` párrafos, `1` tabla Mermaid, **`15,641` palabras XML**) e **`IEEE`** (`277` párrafos, `1` tabla Mermaid, **`14,966` palabras XML**), ambos con `Capítulo 1.`–`Capítulo 7.`, `1` única sección `Referencias`, **`0` asteriscos `**` crudos**, **`0` citas `[N, p. X]` crudas en `APA_7`** y **`0` bloques `flowchart` crudos**.
- **Verificación visual en Chromium (`127.0.0.1:18444`, sesión `tesista.vivo@utp.edu.pe`):**
  - `0` errores de consola y `0` respuestas HTTP `>= 400` en todo el recorrido; `0 / 7` capítulos con falso aviso `is_stale`.
  - Cabeceras limpias sin literales demo (`"Tesista Demo"`, `"TESISMCP"`, `"Trazabilidad Documental y Redacción Verificable"` = `0`); Cap. `1` en solo lectura (`APPROVED`) con observación `"Resuelta"` en `Observaciones`, `33` citas `.cita-inline-apa` y `4` referencias con autores reales en pie y pestaña `Fuentes`; Cap. `2` con `0` menciones de `"DSpace"`; Cap. `4` con `✓P13`–`✓P20` (`8/8`) y `0` encabezados `snake_case`.
  - Cap. `3` (`8` citas en `25` `<li>`) y Cap. `7` (`8` citas en `24` `<li>`) conmutan entre APA `(Valle, 2017)` / `(Ramirez-Medina et al., 2025)` e IEEE `[1]`/`[2]` sin corchetes crudos.
  - Cap. `5`: diagrama Mermaid inline único (`.hoja-mermaid-ancla`, `260 × 150.81 px`, `0` `<pre>` crudos iniciales, modal `Ampliar` probado de `100%` a `125%`), `.cita-popover` interactivo al clicar chip, scroll desde `Secciones del borrador` y captura final `final_step_18.png`.

### Observaciones imparciales residuales tras Sprint 7
1. En Cap. `4`, la ecuación de búsqueda generada en `P13` (`b1dcf6e0`) incluyó una cláusula de exclusión booleana `NOT (... OR hyperledger OR "ISO 9001" OR "ISO 27001")` — no es narrativa fuera de tema sino exclusión de consulta académica.
2. En Cap. `5`, el bloque de lista ordenada `P24` (del corte previo, no regenerado en Sprint 7) conserva `5` citas parentéticas previas junto a `[N]` (p. ej. `Dávalos Valle (2017, p. 27)` / `(Ramírez‑Medina et al., 2025, p. 4) [4]`), mientras el bloque `P23` recién regenerado presenta `0` duplicación mixta.
3. Cuando un autor en metadatos aparece con dos apellidos sin coma (`"Leticia Isabel Dávalos Valle"`), la heurística APA inline toma el último vocablo (`Valle, 2017`) salvo que se registre como `"Dávalos Valle, Leticia Isabel"`.
4. La curación humana final de los marcadores `[COMPLETAR CON DATO EMPÍRICO LOCAL]` sigue siendo necesaria en los capítulos en borrador (`2–7`) antes de enviarlos a revisión.

---

## 13. Sprint 8 — Blindaje `HTTP 500`, micro-ajustes `/editor` y despliegue integral a Producción Cloud (resuelto)

### Cambios implementados (Commit 8 `14f68e1`, sin migraciones de BD; `68` modelos / `63` migraciones intactos)
1. **Mapeo exhaustivo de `ErrorDominio` ([api.py](../../backend/config/api.py), [test_flujo_academico.py](../../backend/thesis/tests/test_flujo_academico.py)):**
   - Extracción del diccionario de códigos a `ERROR_DOMINIO_HTTP_STATUS` y registro de los **`14` códigos** sin mapeo previo (`AUTHORIZATION_ERROR` `403`, `FORBIDDEN` `403`, `BATCH_SYNTHESIS_NOT_READY` `409`, `INVITATION_UNAVAILABLE` `409`, `INVITATION_EXPIRED` `410`, `INSUFFICIENT_ACCESS` `422`, `NO_EXTRACTED_TEXT` `422`, `RULE_CONSISTENCY_MISMATCH` `422`, `SOURCE_METADATA_MISMATCH` `422`, `UNVERIFIED_SOURCE` `422`, `RATE_LIMITED` `429`, `PROVIDER_ERROR` `502`, `UPLOAD_ACTIVATION_FAILED` `502` y `CONFIG_ERROR` `503`), totalizando **`88` códigos** con `0` mapeados a `500`.
   - Nueva prueba contractual AST (`test_todos_los_codigos_error_dominio_estan_mapeados_en_api`) sobre `backend/` y `mcp_server/` más prueba HTTP `422` (`test_error_dominio_rule_consistency_mismatch_retorna_422`).
2. **Reconciliación no destructiva `B0-03` de `P12` tras `P30` ([consistencia.py](../../backend/thesis/servicios/materializadores_pasos/consistencia.py), [test_capitulo7.py](../../backend/thesis/tests/extended_steps/test_capitulo7.py)):**
   - Reemplazo del borrado masivo `Indicator.objects.filter(...).delete()` por `update_or_create` in-place sobre `VariableDimension` e `Indicator` conservando los `pk` enlazados por `InstrumentItem` e `InstrumentItemIndicator` (`on_delete=PROTECT`).
   - Validación previa antes de purgar dimensiones o indicadores excedentes: si existen referencias en `P30`, responde `ErrorDominio("RULE_CONSISTENCY_MISMATCH")` (`HTTP 422`) en lugar de `ProtectedError` (`HTTP 500`), más guarda equivalente en `procesar_p11_hipotesis_y_variables` y prueba `test_reguardar_p12_despues_de_p30_no_lanza_protected_error`.
3. **Heurística de apellidos compuestos hispanos y falsos positivos de edición ([exportaciones.py](../../backend/thesis/servicios/exportaciones.py), [fuentesCita.ts](../../TesisMCP/src/aplicacion/editor/fuentesCita.ts), [useEstadoEditor.ts](../../TesisMCP/src/aplicacion/editor/useEstadoEditor.ts), [LienzoContinuo.tsx](../../TesisMCP/src/aplicacion/editor/LienzoContinuo.tsx)):**
   - Paridad exacta entre `_apellido_apa` y `apellidoAutor` para nombres de `4` vocablos sin coma ni iniciales ni partículas (`"Leticia Isabel Dávalos Valle"` -> `"Dávalos Valle"`, `"Kenlly Alexis Estrada Mendoza"` -> `"Estrada Mendoza"`, `"Juan Carlos Navarro Vilela"` -> `"Navarro Vilela"`), partículas (`de`, `del`, `de la`, `y`) y preservación de nombres de `2–3` vocablos (`"Joaquin Ramirez-Medina"` -> `"Ramirez-Medina"`), validado con `test_apellido_apa_compuestos_hispanos_y_docx` sobre DOCX `APA_7`.
   - Prevención de falso aviso `"Cambios sin guardar"` al clicar sin escribir ni borrar: `refHuboEdicion` restringe el sincronizado de `onBlur` a ediciones reales (`onInput`, pegado, atajo `@`, botones `B`/`I`), `domABloques` conserva la referencia previa si `bloqueEsIgual` se cumple y `arbolesContenidoIguales` compara estructuralmente sin depender del orden de claves JSONB.

### Verificación local y Puerta DoD `8/8` sobre Commit 8 (`14f68e1`)
- **Backend focalizado + migraciones:** `manage.py makemigrations --check --dry-run` (`No changes detected`), `pytest` (`17 passed in 28.64s` en `test_flujo_academico.py`, `test_capitulo7.py`, `test_capitulo3.py`).
- **Frontend:** `./node_modules/.bin/tsc --noEmit -p tsconfig.json` (`0` errores), `pnpm build` (`3.15s`), `node tests/pages-proxy.test.mjs` (**`9/9`**), Playwright E2E con Google Chrome (**`11 passed (25.4s)`**).
- **Smoke local en Chromium (`127.0.0.1:18444`, proyecto `ebd965e7`, captura `final_step_26.png`):** en Cap. `2` (`DRAFT`), clic + `onBlur` dentro de `.lienzo-gdocs` sin teclear mantuvo `"Sin cambios locales"` (`Guardar versión` deshabilitado); Capítulos `1–3` en estilo `APA 7` mostraron `(Dávalos Valle, 2017, ...)` y `(Estrada Mendoza & Navarro Vilela, 2024, ...)` con `0` ocurrencias de `(Valle,` ni `(Mendoza & Vilela,`, `0` errores de consola y `0` HTTP `>= 400`.
- **Puerta DoD completa (`scripts/verificar_proyecto.py`, base de pruebas `55435/tesismcp_live` con `fsync=off`):** **`8/8` (`[APROBADO_CON_EVIDENCIA / EXIT_CODE_0]`, `401 pruebas en verde` en `411.94s`, total `427.17s`; una corrida previa sobre `5433` con `fsync=on` excedió `900s` por `TRUNCATE` repetido en pruebas `transaction=True`)**.

### Despliegue integral de las 4 piezas a Producción Cloud
| Pieza | Plataforma / Destino | Identificador / Digest / URL verificada | Verificación en vivo |
|---|---|---|---|
| **1. Repositorio** | GitHub (`origin/main`) | Commit `14f68e12ada845c98d7961d491fed663f060e43f` (*fast-forward* desde `76f7bb3`) | `git ls-remote origin refs/heads/main` coincidente |
| **2. Workers Async** | Azure ACR (`acrtesismcppreview01`) + Container Apps Jobs | `tesismcp-worker:latest` y `:14f68e1` · índice OCI `sha256:22a1957a5ec16973cb11d7303576841df2d2ee59ba8c805305782c760005933e` (`linux/amd64` `sha256:5ca4625ace3621b272e038d00a5e881e62c35f2df17f4482846c3a4d4583d96b`, `TESISMCP_INCLUIR_MODELO_EN_IMAGEN=1`, `INSTALL_PDF_LAYOUT_ENGINE=0`) | `job-tesismcp-ai-worker` y `job-tesismcp-doc-worker` apuntan a `:latest` (`replicaTimeout: 1800`s) |
| **3. Backend API** | Vercel Producción (`tesismcp-g1-api-sintetica`) | Inspect `7i1snWTFLH7auktdGhHoKJZjNfh4` · `https://tesismcp-g1-api-sintetica-2jnmx3zsm-janr.vercel.app` · alias `https://tesismcp-g1-api-sintetica.vercel.app` (`Ready in 47s`) | `GET /api/v1/health/` -> `HTTP/2 200` (`status: "ok"`), `/api/v1/auth/session/` -> `200`, `/api/v1/projects` -> `401` |
| **4. Frontend + Proxy** | Cloudflare Pages Producción (`tesismcp-g1-sintetico`, rama `main`) | `https://c891cd75.tesismcp-g1-sintetico.pages.dev` · alias `https://tesismcp-g1-sintetico.pages.dev` | `GET /` -> `HTTP/2 200`, proxy `/api/v1/health/` -> `200`, `/api/v1/auth/session/` -> `200`, `/api/v1/projects` -> `401` |

### Verificación no destructiva en Chromium sobre Producción (`https://tesismcp-g1-sintetico.pages.dev`)
- **Alcance e integridad:** comprobación estrictamente de solo lectura (`BROWSER_HOST_FACTS` verificado para subagente `a17ba245-d64d-480d-b255-9bfdf6e7062b`, captura `final_step_30.png`), `0` escrituras/mutaciones ni disparos de jobs hacia Neon Producción.
- **Resultado sobre proyecto sintético existente (`86bfd112-4623-4238-ad1a-737a6d412d97`, sesión previa `tesista.ia@tesismcp.local`):**
  - Carga limpia de `/proyectos`, `/tesis`, `/fuentes` (`1` fuente `INT1_ARIA_Multi_LLM_Framework_2025.pdf`), `/asesor` (Cap. `1` `APPROVED`, Instantánea #2 v3) y `/editor` (alternancia `APA 7` <-> `IEEE` en solo lectura, manteniendo `"Sin cambios locales"` y `0` peticiones `POST/PUT/PATCH/DELETE`).
  - Descargas DOCX reales vía proxy: `chapters/1/export/approved.docx?style=APA_7` -> **`HTTP 200`** (`38,056` B) y `chapters/1/export/draft.docx?style=APA_7` -> **`HTTP 200`** (`37,782` B).
  - Telemetría de navegador: **`0` errores de consola** y **`0` respuestas HTTP `>= 400`**.

### Matriz comparativa Local vs. Producción e imputación imparcial de costos
| Entorno | Código activo | Alcance verificado | Limitaciones / pendiente explícito |
|---|---|---|---|
| **Local (`http://127.0.0.1:18444`)** | Sprint 8 (`14f68e1`) | `32/32` pasos en `ebd965e7`, ciclo completo Asesor (`APPROVED`), Mermaid + popover + `onBlur` en `DRAFT` sin falso aviso, `401` pytest + `11` Playwright + `9/9` proxy | Cap. `5` `P24` previo conserva formato anterior hasta su regeneración; marcadores `[COMPLETAR CON DATO EMPÍRICO LOCAL]` requieren curación humana |
| **Producción Cloud (`https://tesismcp-g1-sintetico.pages.dev`)** | Sprint 8 (`14f68e1`, 4 piezas) | Salud API/Proxy `200`, autenticación `200`/`401`, navegación `/fuentes`, `/asesor`, `/editor` (`APA_7`/`IEEE`), descarga DOCX `200`, nueva imagen `tesismcp-worker:latest` en ACR | En `86bfd112` los Cap. `2–7` están vacíos (`0` palabras); no se disparó ejecución en vivo de `job-tesismcp-ai-worker` ni `onBlur` sobre texto `DRAFT` en Producción por restricción estricta no destructiva |
| **Costo monetario / facturación cloud** | GitHub / ACR / Vercel / Pages / Neon / LLMs | **No consultado vía APIs de facturación ni ejecutado job IA pago en Producción** | **`NO MEDIDO`** (reportado explícitamente sin estimar importes) |

### 13.1 Fase 1 en Producción — FastEmbed en Azure Jobs e indexación semántica real (`job-tesismcp-doc-worker-lfjpc7n`)
- **Configuración de embeddings en Azure (`rg-tesismcp-preview`):** mediante `az containerapp job update --set-env-vars` se añadió `TESISMCP_FASTEMBED_MODEL_PATH=/opt/tesismcp/models/fastembed/pinned` tanto en `job-tesismcp-ai-worker` como en `job-tesismcp-doc-worker`, preservando `envCount: 17`, `secretCount: 4` e imagen `acrtesismcppreview01.azurecr.io/tesismcp-worker:latest`.
- **Ejecución real en vivo (`86bfd112-4623-4238-ad1a-737a6d412d97`, fuente `252b11d5-ecba-4d04-ac3d-6ef9671e0b0c` `INT1_ARIA_Multi_LLM_Framework_2025.pdf`):**
  - Disparo desde UI `/fuentes`: `POST .../sources/252b11d5-ecba-4d04-ac3d-6ef9671e0b0c/index` -> `HTTP 202` (`DocumentJob 5d636278-2188-4987-8852-1233306a0aac`).
  - Contenedor Azure: **`job-tesismcp-doc-worker-lfjpc7n`** -> **`Succeeded`** (`2026-11-20T18:45:33Z` a `18:46:15Z`, ~`16.5s` de procesamiento efectivo tras arranque en frío).
  - Resultado en Neon: `index_status: "INDEXED"`, **`indexed_passages: 114`**, modelo `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2`, `partial_source: false`, `0` errores de consola y `0` respuestas HTTP `>= 400`.
- **Estado de transición hacia Fase 2 (`job-tesismcp-ai-worker`):** al cerrar la jornada, `GET /api/v1/auth/llm-key/` sigue en `configured: false` y `ai-jobs` en `0`; la pestaña `/ia` quedó abierta en el formulario BYOK (captura `final_step_83.png`) y la guía completa de continuidad y Prompt Maestro viven en [handoff_continuidad_sprints_1_a_8_2026-11-20.md](./handoff_continuidad_sprints_1_a_8_2026-11-20.md).
