# Handoff Maestro de Continuidad — Sprints 1–8 y Despliegue Cloud (`2026-11-20`)

> **Propósito de este documento:** entregar a cualquier nuevo agente de IA o integrante técnico el estado empírico exacto de **TesisMCP** en la rama `main` tras los **Sprints 1–8** y la **Fase 1 en Producción Cloud**, junto con los cambios realizados, la hoja de ruta exacta de lo que queda por hacer, los comandos verificados y un **Prompt Maestro** listo para copiar y pegar.

---

## 1. Reglas Operativas Invariables y Aislamiento de Trabajo

1. **Directorio de trabajo limpio (*worktree* integrado):**
   - Trabajar exclusivamente dentro de `.codex-worktrees/antigravity-handoff-20261114` (ramas `main` y `fix/prueba-vivo-local-20261119` sincronizadas con `origin/main`).
   - **No tocar ni hacer `git checkout`/`reset` en la carpeta madre** (`ProyectoCI-renovado-espanol`), que permanece en la rama experimental `codex/bibliography-extractor-ab` con cambios previos ajenos a esta entrega. Reutilizar únicamente en solo lectura su entorno virtual (`.venv/bin/python`) y el modelo embebido (`var/models/fastembed/pinned`).
2. **Protocolo de rigor ([AGENTS.md](../../AGENTS.md), [GEMINI.md](../../GEMINI.md) y [GUIA_AGENTE.md](../../GUIA_AGENTE.md)):**
   - **Cero alucinaciones:** no inventar cifras, porcentajes, resultados ni salidas de comandos; todo dato citado debe verificarse en disco, base de datos o salida real de herramienta. Reportar como `NO MEDIDO` cualquier métrica económica/facturación no consultada.
   - **Cero migraciones nuevas salvo necesidad justificada:** el esquema vigente consta de **`68` modelos y `63` migraciones (`0001`–`0063`)** ya aplicadas en Neon Producción.
   - **Cero exposición de secretos:** nunca imprimir, guardar ni pegar en chat valores de API keys (`BYOK`), contraseñas, `DJANGO_SECRET_KEY`, tokens ni `DATABASE_URL` con credenciales reales.
   - **Barrera determinista obligatoria:** antes de cerrar cualquier cambio en código o Markdown, debe pasar `8/8` con `exit code 0` (`python3 scripts/verificar_proyecto.py`, verdict `[APROBADO_CON_EVIDENCIA / EXIT_CODE_0]`).

---

## 2. Historial Verificado de Cambios Integrados en `main`

### 2.1 Commits consolidados sobre `76f7bb3` -> `origin/main`

| Commit | Alcance principal | Archivos clave |
|---|---|---|
| `341e42a` | **Sprints 1–3:** prueba en vivo local (`ebd965e7`, `4` PDFs reales), hidratación de `13` prompts base en `wf=3`, eliminación de `<pre class="json-pre">` y auditoría inicial | [plantilla_recorrido.py](../../backend/thesis/servicios/plantilla_recorrido.py), [VisorPropuestaAcademica.tsx](../../TesisMCP/src/funcionalidades/ia/VisorPropuestaAcademica.tsx), [auditoria_prueba_en_vivo_local_2026-11-19.md](./auditoria_prueba_en_vivo_local_2026-11-19.md) |
| `e1a1f31` | **Resolución Fallos 17 y 18:** sincronización `state_version` tras guardar/aceptar, `Citas IEEE` sin `404` en capítulos vacíos, RAG semántico interior (`CosineDistance`, `page_no > 3`) y trazabilidad de fallos LLM | [contexto_trabajo_ia.py](../../backend/thesis/servicios/contexto_trabajo_ia.py), [trabajos_ia.py](../../backend/thesis/servicios/trabajos_ia.py), [PanelIeee.tsx](../../TesisMCP/src/aplicacion/editor/PanelIeee.tsx), [PantallaAsesor.tsx](../../TesisMCP/src/funcionalidades/asesoria/PantallaAsesor.tsx) |
| `92ee056` | **Redacción extensa `EXTENDED` (CogWriter):** pasadas desacopladas de prosa libre sin compresión JSON (`max_tokens=4096/8192`), RAG por subsección, barra de progreso en vivo vía `usage_data["progreso"]` y marcador `[COMPLETAR CON DATO EMPÍRICO LOCAL]` | [redaccion_extensa.py](../../backend/thesis/servicios/redaccion_extensa.py), [http_proveedores.py](../../backend/thesis/integraciones/llm/http_proveedores.py), [PantallaAsistenteIA.tsx](../../TesisMCP/src/funcionalidades/ia/PantallaAsistenteIA.tsx) |
| `495ed4c` | **Fallo 19:** corrección de `TITULOS_CAPITULO` (`1..7`), visibilidad completa de pasos `P01–P32` por capítulo en `/editor` y bloqueo claro de tareas inactivas | [etiquetas.ts](../../TesisMCP/src/aplicacion/editor/etiquetas.ts), [PanelEstructura.tsx](../../TesisMCP/src/aplicacion/editor/PanelEstructura.tsx), [PanelBorradorAsistido.tsx](../../TesisMCP/src/aplicacion/editor/PanelBorradorAsistido.tsx) |
| `647e917` | **Fallos 20 y 21:** generación completa de Capítulos `3, 5, 6 y 7`, cotas `max_length`, invariantes entre pasos, `P29 EXTENDED`, formateadores dedicados y corrección de `4` dependencias rotas en `BASE_DEPENDENCIES` (`P17`, `P23`, `P26`, `P28`) | [contratos_pasos.py](../../backend/thesis/servicios/contratos_pasos.py), [decisiones_propuesta_ia.py](../../backend/thesis/servicios/decisiones_propuesta_ia.py), [pasos.py](../../backend/thesis/servicios/pasos.py) |
| `df36168` | **Sprint 6:** extracción automática de citas estructuradas (`123` filas en BD viva), reemplazo in-place `## PXX.`, DOCX canónico unificado (`APA_7`/`IEEE`), `is_stale` BFS por capítulo (`0/7` falsos avisos), Mermaid `<svg>` lazy y rehidratación `/ia` | [citas_ia.py](../../backend/thesis/servicios/citas_ia.py), [documentos_capitulo.py](../../backend/thesis/servicios/documentos_capitulo.py), [VisorDiagramaMermaid.tsx](../../TesisMCP/src/aplicacion/editor/VisorDiagramaMermaid.tsx) |
| `5cd80f1` | **Sprint 7:** autores reales en PDFs subidos, DOCX profesional (`**negrita**`/`*cursiva*`, citas en listas, tabla Mermaid), citas en listas *lossless*, Mermaid inline con modal/PNG/SVG, popover de citas, `32/32` pasos + ciclo Asesor (`APPROVED`) local | [serializacion_fuentes.py](../../backend/thesis/servicios/serializacion_fuentes.py), [exportaciones.py](../../backend/thesis/servicios/exportaciones.py), [fuentesCita.ts](../../TesisMCP/src/aplicacion/editor/fuentesCita.ts), [LienzoContinuo.tsx](../../TesisMCP/src/aplicacion/editor/LienzoContinuo.tsx) |
| `14f68e1` | **Sprint 8 (código):** mapeo de `14` códigos `ErrorDominio` faltantes (`88` códigos, `0` en `500` + test AST + HTTP `422`), reconciliación no destructiva `B0-03` de `P12` tras `P30`, apellidos compuestos hispanos en APA y eliminación de falso `"Cambios sin guardar"` | [api.py](../../backend/config/api.py), [consistencia.py](../../backend/thesis/servicios/materializadores_pasos/consistencia.py), [useEstadoEditor.ts](../../TesisMCP/src/aplicacion/editor/useEstadoEditor.ts), [test_capitulo7.py](../../backend/thesis/tests/extended_steps/test_capitulo7.py) |
| `a9c97a7` | **Sprint 8 (evidencia y despliegue cloud):** registro del despliegue integral de las `4` piezas (GitHub, Azure ACR, Vercel API, Cloudflare Pages) y verificación no destructiva en Producción | [auditoria_prueba_en_vivo_local_2026-11-19.md](./auditoria_prueba_en_vivo_local_2026-11-19.md), [guia_arquitectura_cloud_y_despliegue_2026-11-16.md](../02_arquitectura_y_sistema/guia_arquitectura_cloud_y_despliegue_2026-11-16.md) |

### 2.2 Fase 1 Cloud ejecutada después de `a9c97a7` (`2026-11-20`)
1. **Activación del modelo FastEmbed embebido en Azure (`rg-tesismcp-preview`):**
   - Ambos jobs (`job-tesismcp-ai-worker` y `job-tesismcp-doc-worker`) recibieron `--set-env-vars "TESISMCP_FASTEMBED_MODEL_PATH=/opt/tesismcp/models/fastembed/pinned"` conservando `envCount: 17` y `secretCount: 4` intactos (`DATABASE_URL`, `DJANGO_SECRET_KEY`, `TESISMCP_S3_ACCESS_KEY`, `TESISMCP_S3_SECRET_KEY`).
2. **Prueba en vivo del ciclo completo `Pages -> Vercel -> Azure ARM -> job-tesismcp-doc-worker -> Neon pgvector`:**
   - Disparado desde `/proyectos/86bfd112-4623-4238-ad1a-737a6d412d97/fuentes` sobre la fuente `252b11d5-ecba-4d04-ac3d-6ef9671e0b0c` (`INT1_ARIA_Multi_LLM_Framework_2025.pdf`, `34` págs.).
   - Respuesta de creación: `HTTP 202`, `DocumentJob 5d636278-2188-4987-8852-1233306a0aac`.
   - Ejecución real en Azure: **`job-tesismcp-doc-worker-lfjpc7n`** -> **`Succeeded`** (`2026-11-20T18:45:33Z` a `18:46:15Z`, `16.5s` de trabajo efectivo tras arranque en frío).
   - Resultado persistido en Neon: `index_status: "INDEXED"`, **`indexed_passages: 114`** con `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` (`partial_source: false`), **`0` errores de consola** y **`0` HTTP `>= 400`**.

### 2.3 Auditoría integral E2E y mejoras consolidadas en `main` (`2026-11-21`)
Sobre el corte `f342a21` en `.codex-worktrees/antigravity-handoff-20261114`, se ejecutó una auditoría end-to-end en vivo (proyecto limpio `6340d74c`, cuentas `tesista.audit2026@utp.edu.pe` y `asesor.audit2026@utp.edu.pe`, BYOA/MCP y concordancia BD vs. PDFs físicos) y se integraron estas mejoras:
1. **Desbloqueo P0 de proyectos nuevos y BYOA/MCP:**
   - [Dockerfile](../../Dockerfile), [manage.py](../../backend/manage.py) y [wsgi.py](../../backend/config/wsgi.py) incorporan la raíz del repositorio a `PYTHONPATH`/`sys.path` para evitar `ModuleNotFoundError: mcp_server` al inicializar `/workflow`.
   - [run_byoa_connector.py](../../backend/thesis/management/commands/run_byoa_connector.py) activa `TESISMCP_MCP_HTTP=1` por defecto sin `DATABASE_URL` (también en `http://127.0.0.1`), evita el fallback local `5433` en modo HTTP y propaga el error real; [PantallaAsistenteIA.tsx](../../TesisMCP/src/funcionalidades/ia/PantallaAsistenteIA.tsx) incluye `TESISMCP_MCP_HTTP=1` en el comando generado; [opencode_cli.py](../../backend/thesis/entornos_agente/opencode_cli.py) retira `--pure` (incompatible con `opencode v2.0.32`).
2. **Unificación de `/editor`, `/asesor`, `/tesis` y `/fuentes`:**
   - [VisorBloquesInstantanea.tsx](../../TesisMCP/src/funcionalidades/asesoria/VisorBloquesInstantanea.tsx), [anclajeBloque.ts](../../TesisMCP/src/funcionalidades/asesoria/anclajeBloque.ts) y [PantallaAsesor.tsx](../../TesisMCP/src/funcionalidades/asesoria/PantallaAsesor.tsx) renderizan las instantáneas por bloques (`content_tree`) de forma uniforme en `READY`/`CHANGES_REQUESTED`/`APPROVED`, con negritas/cursivas inline sin romper offsets 1:1, chips de citas y pie `Referencias` congelado ([fuentesCita.ts](../../TesisMCP/src/aplicacion/editor/fuentesCita.ts), [PanelDocumento.tsx](../../TesisMCP/src/aplicacion/editor/PanelDocumento.tsx)).
   - [proyectos.py](../../backend/thesis/servicios/proyectos.py), [consultas_capitulo.py](../../backend/thesis/servicios/consultas_capitulo.py), [serializacion_capitulo.py](../../backend/thesis/servicios/serializacion_capitulo.py), [EspacioTrabajo.tsx](../../TesisMCP/src/aplicacion/EspacioTrabajo.tsx), [PantallaBiblioteca.tsx](../../TesisMCP/src/funcionalidades/biblioteca/PantallaBiblioteca.tsx) y [cargas.ts](../../TesisMCP/src/api/cargas.ts): exponen `advisor_email`, `direct_upload_enabled` (evita `503` previo en `/uploads`), `document_revision_no`, `canonical_document`, `TÍTULO OFICIAL` tras `P04`, ocultamiento de Zotero/Descubrimiento para `ADVISOR` y guard de `404` en [PanelBorradorAsistido.tsx](../../TesisMCP/src/aplicacion/editor/PanelBorradorAsistido.tsx).
   - [bibliografia_local.py](../../backend/thesis/integraciones/bibliografia_local.py): filtra autores basura/numéricos en `PDF_INFO` (`_es_autor_pdfinfo_plausible`).
   - [FormulariosPasosP01P05.tsx](../../TesisMCP/src/funcionalidades/recorrido/FormulariosPasosP01P05.tsx) e [index.css](../../TesisMCP/src/index.css): corrigen plantillas guiadas `P04`/`P05`, botón `.boton-principal` y `break-after: avoid` en IEEE 2 columnas.
3. **Estudio configurable de Diagramas Mermaid y Figuras Científicas (`/artefactos`):**
   - [figuras_investigacion.py](../../backend/thesis/servicios/figuras_investigacion.py) y [PantallaArtefactosInvestigacion.tsx](../../TesisMCP/src/funcionalidades/artefactos/PantallaArtefactosInvestigacion.tsx): amplían el renderizador PNG determinista a `7` tipos (`BAR`, `HORIZONTAL_BAR`, `LINE`, `SCATTER`, `HISTOGRAM`, `BOXPLOT`, `PIE`) con formulario visual.
   - [EstudioDiagramasMermaid.tsx](../../TesisMCP/src/funcionalidades/artefactos/EstudioDiagramasMermaid.tsx) y [VisorDiagramaMermaid.tsx](../../TesisMCP/src/aplicacion/editor/VisorDiagramaMermaid.tsx): nueva pestaña `4. Diagramas (Mermaid)` con `12` tipos configurables (`VARIABLES`, `CONSISTENCIA`, `METODOLOGIA`, `ARQUITECTURA`, `ER`, `CLASES`, `ESTADOS`, `MINDMAP`, `SEM`, `SECUENCIA`, `PRISMA`, `GANTT`), temas visuales e inserción directa en capítulos.
4. **Verificación posterior:** `scripts/verificar_proyecto.py` pasó **`8/8`** (**`418 pruebas en verde`**, `EXIT_CODE_0`) y `npx tsc --noEmit && pnpm run build` pasó con `0` errores; prueba en vivo en navegador (`http://127.0.0.1:18444`) pasó con `0` errores de consola y `0` HTTP `>= 400`.

---

## 3. Estado Actual de Infraestructura (Producción Cloud vs. Local)

### Producción Cloud (desplegada sobre `14f68e1`)
- **Frontend + Proxy Functions:** Cloudflare Pages `tesismcp-g1-sintetico` (`https://tesismcp-g1-sintetico.pages.dev`, despliegue `https://c891cd75.tesismcp-g1-sintetico.pages.dev`). `/` -> `HTTP/2 200`, proxy `/api/v1/health/` -> `200`, `/api/v1/auth/session/` -> `200`, `/api/v1/projects` sin sesión -> `401`.
- **Backend API:** Vercel `tesismcp-g1-api-sintetica` (`https://tesismcp-g1-api-sintetica.vercel.app`, despliegue `https://tesismcp-g1-api-sintetica-2jnmx3zsm-janr.vercel.app`, inspect `7i1snWTFLH7auktdGhHoKJZjNfh4`).
- **Workers Async (`rg-tesismcp-preview`):** imagen `acrtesismcppreview01.azurecr.io/tesismcp-worker:latest` y `:14f68e1` (índice OCI `sha256:22a1957a5ec16973cb11d7303576841df2d2ee59ba8c805305782c760005933e`, modelo FastEmbed embebido + `TESISMCP_FASTEMBED_MODEL_PATH=/opt/tesismcp/models/fastembed/pinned`, `replicaTimeout: 1800`s).
  - `job-tesismcp-doc-worker`: probado y `Succeeded` (`job-tesismcp-doc-worker-lfjpc7n`).
  - `job-tesismcp-ai-worker`: configurado, **`0` ejecuciones históricas** al cierre de este documento.
- **Proyecto sintético en Neon Producción (`86bfd112-4623-4238-ad1a-737a6d412d97`, cuenta `tesista.ia@tesismcp.local`):**
  - Título: `"Sistemas Multi-Agente con LLMs en la Educación Superior de Lima, 2026"` (`state_version: 8`, recorrido publicado `wf=1` con `32` tareas y `35` dependencias).
  - Cap. `1` (`P01–P05`) `APPROVED` (`94` palabras, descarga `approved.docx` `HTTP 200`); Cap. `2–7` en `DRAFT` con `steps: []` (`0` palabras).
  - Fuente `INT1` (`252b11d5-ecba-4d04-ac3d-6ef9671e0b0c`) en `TEXT_CHECKED`, `34` extractos, **`114` pasajes vectoriales indexados**.
  - `GET /api/v1/auth/llm-key/`: `configured: false` (el usuario quedó listo para pegar su clave personal BYOK directamente en `/ia`, captura `final_step_83.png`); `ai-jobs`: `0`.
- **Costos monetarios / facturación cloud:** **`NO MEDIDO`**.

### Entorno Local de Referencia
- Proyecto completo `ebd965e7-0e35-49d3-80f0-087e49691e1d`: **`32/32` pasos completados**, Cap. `1` `APPROVED`, Cap. `2–7` `DRAFT`, `is_stale == False` en `7/7` capítulos.
- Contenedor de pruebas/vivo rápido: `tesismcp-live-pg` en `127.0.0.1:55435/tesismcp_live` (`fsync=off`, base de pruebas `test_tesismcp_live`). Nota: el contenedor `tesismcp-local-pg-espanol` (`5433`) quedó detenido porque tenía `fsync=on` y hacía superar `900s` al teardown de pytest.

---

## 4. Hoja de Ruta Recomendada (Cómo Seguir)

### Prioridad 1 — Completar Fase 2 en Producción (`job-tesismcp-ai-worker` sobre `86bfd112`)
1. **Confirmar clave BYOK del usuario (sin pedirla en chat):** verificar vía `GET /api/v1/auth/llm-key/` en el navegador que `configured: true`.
2. **Disparar `P06` (`EXTENDED`) en `/ia` (`86bfd112`):**
   - Seleccionar tarea `P06 - Árbol del problema y formulación`, modo `EXTENDED`, fuente `INT1` marcada, y pulsar generación (`POST /api/v1/projects/86bfd112-4623-4238-ad1a-737a6d412d97/workflow/tasks/P06/generate` -> `HTTP 202`).
   - Verificar en paralelo con `az containerapp job execution list -g rg-tesismcp-preview -n job-tesismcp-ai-worker -o table` que Vercel dispara el job en Azure, que el worker descifra `CredencialLLMUsuario` (confirmando paridad de `DJANGO_SECRET_KEY`), recupera pasajes desde Neon `pgvector` usando FastEmbed y completa `SUCCEEDED`.
3. **Aceptación y verificación end-to-end en Producción:**
   - Revisar la propuesta `P06` en `/ia` (renderizado limpio sin JSON crudo), aceptarla para materializar **Capítulo `2`**.
   - Abrir `/editor` Cap. `2`: validar prosa, citas, ausencia de falso `"Cambios sin guardar"` al hacer clic + `onBlur` sin teclear, alternancia `APA 7`/`IEEE`, descarga `draft.docx` (`HTTP 200`), `0` errores consola/HTTP.
4. **Cierre documental de Fase 2:** registrar ID de ejecución Azure, `job_id`, tiempos/tokens reales en [auditoria_prueba_en_vivo_local_2026-11-19.md](./auditoria_prueba_en_vivo_local_2026-11-19.md), pasar `scripts/verificar_proyecto.py` (`8/8`, `EXIT_CODE_0`), hacer commit y `git push origin main`.

### Prioridad 2 — Consolidación Académica y Limpieza Opcional Post-Fase 2
1. **Prompts de `wf=1` en proyectos antiguos de Producción:** en `86bfd112` los pasos de `wf=1` tienen el prompt legado corto (`66` caracteres en `P06`); para `EXTENDED` (`P05–P08, P19, P29`) se usan prompts de subsección de [redaccion_extensa.py](../../backend/thesis/servicios/redaccion_extensa.py), pero si se ejecuta `STANDARD` en `P09–P12` o `P21–P32` convendrá sincronizar/publicar una versión nueva del workflow desde la plantilla actualizada si faltaran instrucciones extendidas.
2. **Entregables finales del curso:** actualizar [informe_academico_curso_integrador.md](../06_informe_final_curso/informe_academico_curso_integrador.md) y su compilado Word `.docx` (usando la skill `docx-report-builder`) con la evidencia real verificada en Sprints 1–8 y Producción Cloud.
3. **Carpeta madre (`codex/bibliography-extractor-ab`):** solo cuando el usuario lo autorice explícitamente, revisar sus cambios locales y decidir si se descartan o integran aparte sin afectar `main`.

---

## 5. Comandos Verificados y Precauciones Técnicas

- **Puerta DoD completa (`~445s`):**
  ```bash
  ROOT="/home/janr/Documentos/Universidad/Apuntes_Obsidian/Estudiando/Ciclo7/Curso Integrador 1/ProyectoCI-renovado-espanol"
  WT="$ROOT/.codex-worktrees/antigravity-handoff-20261114"
  cd "$WT"
  find backend core scripts -type d -name "__pycache__" -prune -exec rm -rf {} +
  rm -rf .pytest_cache backend/.pytest_cache
  env PATH="$ROOT/.venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1 DJANGO_DEBUG=1 \
    DATABASE_URL="postgresql://tesismcp:tesismcp_local@127.0.0.1:55435/tesismcp_live" \
    TESISMCP_FASTEMBED_MODEL_PATH="$ROOT/var/models/fastembed/pinned" \
    PYTHONPATH="$WT/backend:$WT" "$ROOT/.venv/bin/python" -B scripts/verificar_proyecto.py
  ```
- **Frontend:** `./node_modules/.bin/tsc --noEmit -p tsconfig.json`, `pnpm build`, `node tests/pages-proxy.test.mjs` (`9/9`), `TESISMCP_CHROMIUM_EXECUTABLE=/usr/bin/google-chrome pnpm exec playwright test` (`11 passed`).
- **Azure Container Apps:** usar siempre `--set-env-vars` (nunca `--replace-env-vars`) y construir `Dockerfile` con `--platform linux/amd64 --build-arg TESISMCP_INCLUIR_MODELO_EN_IMAGEN=1 --build-arg INSTALL_PDF_LAYOUT_ENGINE=0`.

---

## 6. Prompt Maestro para Copiar y Pegar al Nuevo Agente

```text
Lee primero estos archivos en el worktree `.codex-worktrees/antigravity-handoff-20261114` (NUNCA modifiques la carpeta madre porque está en la rama experimental `codex/bibliography-extractor-ab`):
1. `AGENTS.md` y `GEMINI.md`
2. `GUIA_AGENTE.md`
3. `docs/07_desarrollo_prototipo/handoff_continuidad_sprints_1_a_8_2026-11-20.md`
4. `docs/07_desarrollo_prototipo/auditoria_prueba_en_vivo_local_2026-11-19.md` (Sección 13 y 13.1)

Contexto real verificado hasta hoy:
- Todo Sprints 1–8 ya está integrado en `main` y `origin/main`, y desplegado en las 4 piezas Cloud (GitHub `main`, Azure ACR `tesismcp-worker:latest`, Vercel `https://tesismcp-g1-api-sintetica.vercel.app` y Cloudflare Pages `https://tesismcp-g1-sintetico.pages.dev`).
- En Azure (`rg-tesismcp-preview`), `TESISMCP_FASTEMBED_MODEL_PATH=/opt/tesismcp/models/fastembed/pinned` ya está configurado en `job-tesismcp-ai-worker` y `job-tesismcp-doc-worker`.
- En el proyecto sintético de Producción `86bfd112-4623-4238-ad1a-737a6d412d97` (cuenta `tesista.ia@tesismcp.local`), `job-tesismcp-doc-worker` ya se probó en vivo (`job-tesismcp-doc-worker-lfjpc7n` Succeeded -> 114 pasajes indexados en `INT1`), mientras `job-tesismcp-ai-worker` sigue con 0 ejecuciones porque aún faltaba guardar la API key BYOK desde la UI.

Tu misión ahora:
1. Comprueba en solo lectura (con `GET /api/v1/auth/llm-key/` en el navegador sobre `https://tesismcp-g1-sintetico.pages.dev` o preguntándome si ya guardé mi clave en `/proyectos/86bfd112-4623-4238-ad1a-737a6d412d97/ia`) si la API key BYOK ya está configurada (`configured: true`; NUNCA me pidas pegar claves en el chat).
2. Una vez confirmada (`configured: true`), ejecuta la **Fase 2 en vivo**: dispara `P06` (`EXTENDED`) en `86bfd112` desde `/ia`, verifica en Azure CLI (`az containerapp job execution list -g rg-tesismcp-preview -n job-tesismcp-ai-worker -o table`) que el job arranca y llega a `Succeeded`, acepta la propuesta en Capítulo 2, verifica en `/editor` (render limpio, click+`onBlur` sin falso "Cambios sin guardar", selector APA/IEEE, descarga `draft.docx` HTTP 200, 0 errores consola/HTTP), actualiza `auditoria_prueba_en_vivo_local_2026-11-19.md`, pasa `scripts/verificar_proyecto.py` (`8/8`, `EXIT_CODE_0`) usando la DB rápida `55435` y sincroniza `main` + `origin/main`.
3. Si aparece cualquier error en Vercel, Azure Worker o `/editor`, diagnostícalo con evidencia real y preséntame un plan corto antes de tocar modelos o migraciones (el esquema actual es 68 modelos / 63 migraciones).
```
