# Inventario específico de traducción pendiente: frontend activo

**Ubicación del frontend:** `ProyectoCI-renovado-espanol/TesisMCP`.
**Auditoría de base:** 2026-11-03; reauditoría parcial: 2026-11-04.
**Plan de trabajo y criterios de cierre:** [plan_traduccion_restante.md](./plan_traduccion_restante.md).

**Estado de la línea base al 2026-11-04:** revisión en curso. Los símbolos y líneas listados corresponden a una auditoría anterior a la tanda actual de renombrados; deben tratarse como línea base hasta reauditarse. Ya se tradujeron numerosas props, estados internos del editor, callbacks, comentarios y clases propias. Aún no se ejecutó la compilación ni se certifica que el frontend arranque o funcione.

## Actualización del checkout — 2026-11-04

Las rutas actuales son `TesisMCP/src/aplicacion/` y `TesisMCP/src/funcionalidades/`; las rutas anteriores en este inventario son históricas. Ambos editores tienen propiedades locales `estado` y `documento` para el capítulo cargado; las claves JSON del backend siguen siendo `state` y `document`. El hook actual es `useEstadoZotero.ts`. Las referencias de importación se actualizaron y TypeScript pasó `tsc --noEmit`. Las tablas de candidatos siguientes deben cotejarse con el código físico antes de programar.

## Qué se auditó y qué no debe confundirse

- El código activo está en `TesisMCP/src`; incluye `Aplicacion.tsx`, `src/api`, `src/aplicacion`, `src/funcionalidades`, `index.css`, `main.tsx` y `vite-env.d.ts`. Se consultaron también `TesisMCP/index.html` y `TesisMCP/AGENTS.md`.
- `TesisMCP_Frontend/` es una referencia histórica de Figma y no determina el estado del frontend activo.
- Se extrajeron declaraciones TypeScript con el parser de TypeScript; miembros de tipos e interfaces por separado; clases y variables CSS directamente de `src/index.css`; y comentarios ingleses visibles.
- El inventario general de backend y frontend se encuentra en `docs/02_arquitectura_y_sistema/inventario_traduccion_pendiente.md`. Este archivo se centra **solo en el frontend** y se debe consultar antes de futuras respuestas sobre su traducción.

## Dos recorridos de editor comprobados en el router

| Entrada en `TesisMCP/src/Aplicacion.tsx` | Vista que monta | Implicación para traducir |
|---|---|---|
| `pantallaApp === "editor"` (línea 334) | `src/aplicacion/VistaEditor.tsx` | Usa la estructura modular `src/aplicacion/editor/`; sus tipos y propiedades internas siguen mezclados. |
| `vistaLocal === "editor"` (línea 432) | `src/funcionalidades/editor/PantallaEditorCapitulos.tsx` | Es otra ruta alcanzable; no se puede tratar como archivo muerto por su parecido con `VistaEditor`. |
| Importación de asesor y biblioteca (líneas 9–10) | `src/funcionalidades/asesoria/PantallaAsesor.tsx` y `src/funcionalidades/biblioteca/PantallaBiblioteca.tsx` | Sus props se conectan desde `Aplicacion.tsx`; todo renombrado debe cubrir ambos extremos. |

Nota: esta tabla constata importaciones y ramas de renderizado. No demuestra con una prueba de usuario cuándo se llega a cada rama.

## Nombres de tipos propios por traducir o decidir

Son nombres de tipos creados en este frontend; sus campos pueden tener reglas distintas. Renombrar por símbolo junto con importaciones y referencias.

| Archivo | Línea y nombres actuales | Propuesta de nombre interno |
|---|---|---|
| `TesisMCP/src/Aplicacion.tsx` | 28: `AppView` | `VistaAplicacion` |
| `TesisMCP/src/Aplicacion.tsx` | 29: `SessionAvailability` | `DisponibilidadSesion` |
| `TesisMCP/src/AplicacionDemo.tsx` | 3: `Screen` | `Pantalla` |
| `TesisMCP/src/AplicacionDemo.tsx` | 4: `IconName` | `NombreIcono` |
| `TesisMCP/src/aplicacion/base.tsx` | 4: `IconNameTesis` | `NombreIconoTesis` |
| `TesisMCP/src/aplicacion/asesor/acciones.ts` | 18: `RevisionCtx` | `ContextoRevision` |
| `TesisMCP/src/aplicacion/editor/tipos.ts` | 13: `Loaded` | `CapituloCargado` |
| `TesisMCP/src/aplicacion/editor/tipos.ts` | 15: `SaveCitation` | `CitaParaGuardar` |
| `TesisMCP/src/aplicacion/editor/tipos.ts` | 16: `PendingSave` | `GuardadoPendiente` |
| `TesisMCP/src/aplicacion/editor/tipos.ts` | 26: `EditorCtx` | `ContextoEditor` |
| `TesisMCP/src/aplicacion/fuentes/useEstadoZotero.ts` | 13: `ZoteroItem` | `ElementoZotero` |
| `TesisMCP/src/funcionalidades/asesoria/PantallaAsesor.tsx` | 37: `Props` | `PropiedadesPantallaAsesor` (nombre contextual; evitar uno global) |
| `TesisMCP/src/funcionalidades/asesoria/PantallaAsesor.tsx` | 48: `Tab` | `Pestana` |
| `TesisMCP/src/funcionalidades/asesoria/PantallaAsesor.tsx` | 49: `CommentAnchor` | `AnclajeComentario` |
| `TesisMCP/src/funcionalidades/asesoria/anclajeBloque.ts` | 3: `StableBlockAnchor` | `AnclajeBloqueEstable` |
| `TesisMCP/src/funcionalidades/asesoria/anclajeBloque.ts` | 10: `Position` | `Posicion` |
| `TesisMCP/src/funcionalidades/asesoria/anclajeBloque.ts` | 11: `Projection` | `Proyeccion` |
| `TesisMCP/src/funcionalidades/asesoria/anclajeBloque.ts` | 12: `Block` | `BloqueLocal` |
| `TesisMCP/src/funcionalidades/ia/PantallaAsistenteIA.tsx` | 51: `TabKey` | `ClavePestana` |
| `TesisMCP/src/funcionalidades/artefactos/PanelRevisionCitas.tsx` | 12: `Range` | `Rango` |
| `TesisMCP/src/funcionalidades/artefactos/PanelRevisionCitas.tsx` | 13: `EvidenceDecision` | `DecisionEvidencia` |
| `TesisMCP/src/funcionalidades/artefactos/PanelRevisionCitas.tsx` | 15: `Props` | `PropiedadesPanelRevisionCitas` (nombre contextual; evitar uno global) |
| `TesisMCP/src/funcionalidades/artefactos/PantallaArtefactosInvestigacion.tsx` | 72: `TabKey` | `ClavePestana` |
| `TesisMCP/src/funcionalidades/editor/PantallaEditorCapitulos.tsx` | 10: `Props` | `PropiedadesPantallaEditorCapitulos` (nombre contextual; evitar uno global) |
| `TesisMCP/src/funcionalidades/editor/PantallaEditorCapitulos.tsx` | 15: `Loaded` | `CapituloCargado` |
| `TesisMCP/src/funcionalidades/editor/PantallaEditorCapitulos.tsx` | 16: `SaveCitation` | `CitaParaGuardar` |
| `TesisMCP/src/funcionalidades/editor/PantallaEditorCapitulos.tsx` | 17: `PendingSave` | `GuardadoPendiente` |
| `TesisMCP/src/funcionalidades/editor/SelectorArtefactos.tsx` | 11: `ArtifactChoice` | `EleccionArtefacto` |
| `TesisMCP/src/funcionalidades/editor/SelectorArtefactos.tsx` | 15: `Props` | `PropiedadesSelectorArtefactos` (nombre contextual; evitar uno global) |
| `TesisMCP/src/funcionalidades/biblioteca/PantallaBiblioteca.tsx` | 49: `Props` | `PropiedadesPantallaBiblioteca` (nombre contextual; evitar uno global) |
| `TesisMCP/src/funcionalidades/biblioteca/PantallaBiblioteca.tsx` | 60: `Tab` | `Pestana` |
| `TesisMCP/src/funcionalidades/biblioteca/PantallaBiblioteca.tsx` | 61: `DuplicateCandidate` | `CandidatoDuplicado` |
| `TesisMCP/src/funcionalidades/biblioteca/PantallaBiblioteca.tsx` | 62: `DuplicateReview` | `RevisionDuplicado` |
| `TesisMCP/src/funcionalidades/proyectos/PantallaSeleccionProyecto.tsx` | 6: `ProjectSelectionScreenProps` | `PropiedadesSeleccionProyecto` |
| `TesisMCP/src/funcionalidades/apoyos/PantallaEspacioApoyos.tsx` | 7: `Props` | `PropiedadesPantallaEspacioApoyos` (nombre contextual; evitar uno global) |
| `TesisMCP/src/funcionalidades/recorrido/PantallaRecorrido.tsx` | 26: `Props` | `PropiedadesPantallaRecorrido` (nombre contextual; evitar uno global) |
| `TesisMCP/src/funcionalidades/recorrido/PantallaRecorrido.tsx` | 38: `Tab` | `Pestana` |

## Propiedades de interfaces internas que la búsqueda de variables omitía

Los campos siguientes pertenecen a tipos locales de componentes y contextos. No son automáticamente JSON del backend. Cambiarlos exige actualizar constructores, destructuraciones, JSX y consumidores del tipo. `current` de una referencia React se conserva.

| Archivo y tipo | Miembros actuales (línea) | Decisión |
|---|---|---|
| `TesisMCP/src/aplicacion/asesor/acciones.ts` · `RevisionCtx` | `idProyecto`:19, `capituloNo`:20, `tokenCsrf`:21, `procesando`:22, `motivo`:23, `anclaje`:24, `setEstado`:25, `setDetalle`:26, `setComentarios`:27, `setAnclaje`:28, `setProcesando`:29, `setError`:30, `setNotice`:31, `setMotivo`:32, `onUnauthorized`:33, `onAccessLost`:34, `onRefreshCsrf`:35, `alRefrescar`:36 | Miembros propios; revisar llamadas y JSX. |
| `TesisMCP/src/aplicacion/editor/tipos.ts` · `EditorCtx` | `proyecto`:27, `tokenCsrf`:28, `numeroCapitulo`:29, `loaded`:30, `draft`:31, `pending`:32, `citasLocales`:34, `busy`:35, `writable`:36, `needsSave`:37, `hasLocalWork`:38, `modoDocumento`:39, `resolviendoId`:40, `loadSequence`:41, `current`:41, `cargarCapitulo`:42, `onUnauthorized`:43, `onAccessLost`:44, `onRefreshCsrf`:45, `setLoaded`:46, `setDraft`:47, `setPending`:48, `setWriteBlocked`:49, `setServerDocument`:50, `setLoading`:51, `setSaving`:52, `setError`:53, `setNotice`:54, `setSnapshots`:55, `setSnapshotDetalle`:56, `setCargandoVersion`:57, `setComentarios`:58, `setResolviendoId`:59, `setModoDocumento`:60, `setNumeroCapitulo`:61, `setCitasLocales`:62 | Prioridad alta: contexto interno compartido entre archivos de `src/aplicacion/editor/`. |
| `TesisMCP/src/aplicacion/editor/tipos.ts` · `Loaded` | `state`:13, `document`:13 | Nombre del tipo y campos `state`/`document` internos; no alterar propiedades homónimas de la respuesta API. |
| `TesisMCP/src/funcionalidades/asesoria/PantallaAsesor.tsx` · `Props` | `project`:38, `details`:39, `user`:40, `tokenCsrf`:41, `onBack`:42, `onUnauthorized`:43, `onAccessLost`:44, `onLogout`:45 | Miembros propios; revisar llamadas y JSX. |
| `TesisMCP/src/funcionalidades/ia/PantallaAsistenteIA.tsx` · `PropiedadesPantallaAsistenteIA` | `idProyecto`:42, `projectName`:43, `canWrite`:44, `tokenCsrf`:45, `stateVersion`:46, `onBack`:47, `onStateVersionChanged`:48 | Miembros propios; revisar llamadas y JSX. |
| `TesisMCP/src/funcionalidades/artefactos/PanelRevisionCitas.tsx` · `Props` | `idProyecto`:16, `numeroCapitulo`:17, `occurrenceId`:18, `ieeeView`:19, `reviews`:20, `canWrite`:21, `canReview`:22, `tokenCsrf`:23, `onEvidenceChanged`:24, `onCitationChanged`:25 | Miembros propios; revisar llamadas y JSX. |
| `TesisMCP/src/funcionalidades/artefactos/PantallaArtefactosInvestigacion.tsx` · `PropiedadesPantallaArtefactosInvestigacion` | `idProyecto`:64, `projectName`:65, `canWrite`:66, `tokenCsrf`:67, `stateVersion`:68, `onBack`:69 | Miembros propios; revisar llamadas y JSX. |
| `TesisMCP/src/funcionalidades/acceso/PantallaAcceso.tsx` · `PropiedadesPantallaAcceso` | `tokenCsrf`:6, `connectionError`:7, `onRetryConnection`:8, `onRefreshCsrf`:9, `onLogin`:10, `onAuthenticated`:11, `onDemo`:12, `supportInvitationNotice`:13 | Miembros propios; revisar llamadas y JSX. |
| `TesisMCP/src/funcionalidades/editor/PantallaEditorCapitulos.tsx` · `Loaded` | `state`:15, `document`:15 | Nombre del tipo y campos `state`/`document` internos; no alterar propiedades homónimas de la respuesta API. |
| `TesisMCP/src/funcionalidades/editor/PantallaEditorCapitulos.tsx` · `Props` | `project`:11, `user`:11, `tokenCsrf`:11, `onBack`:12, `onUnauthorized`:12, `onAccessLost`:12, `onRefreshCsrf`:13, `onLogout`:13 | Miembros propios; revisar llamadas y JSX. |
| `TesisMCP/src/funcionalidades/editor/SelectorArtefactos.tsx` · `Props` | `idProyecto`:16, `type`:17, `onSelect`:18, `onCancel`:19 | Miembros propios; revisar llamadas y JSX. |
| `TesisMCP/src/funcionalidades/biblioteca/PantallaBiblioteca.tsx` · `DuplicateReview` | `idFuente`:62, `sourceTitle`:62, `candidates`:62 | Estructura local; verificar si `candidates`/`sourceTitle` se serializan antes de cambiar. |
| `TesisMCP/src/funcionalidades/biblioteca/PantallaBiblioteca.tsx` · `Props` | `project`:50, `details`:51, `user`:52, `tokenCsrf`:53, `onBack`:54, `onUnauthorized`:55, `onAccessLost`:56, `onLogout`:57 | Miembros propios; revisar llamadas y JSX. |
| `TesisMCP/src/funcionalidades/proyectos/PantallaSeleccionProyecto.tsx` · `ProjectSelectionScreenProps` | `user`:7, `tokenCsrf`:8, `notice`:9, `reloadKey`:10, `openingProjectId`:11, `onOpenProject`:12, `onUnauthorized`:13, `onRefreshCsrf`:14, `onLogout`:15 | Miembros propios; revisar llamadas y JSX. |
| `TesisMCP/src/funcionalidades/apoyos/PantallaEspacioApoyos.tsx` · `Props` | `invitationId`:8, `inviteToken`:9, `tokenCsrf`:10, `user`:11, `onTokenConsumed`:12, `onUnauthorized`:13, `onLogout`:14 | Miembros propios; revisar llamadas y JSX. |
| `TesisMCP/src/funcionalidades/recorrido/PantallaRecorrido.tsx` · `Props` | `project`:27, `details`:28, `user`:29, `tokenCsrf`:30, `onBack`:31, `onUnauthorized`:32, `onAccessLost`:33, `onRefreshCsrf`:34, `onLogout`:35 | Miembros propios; revisar llamadas y JSX. |

## Variables, estados, parámetros y funciones con inglés detectado

Esta tabla separa **candidatos léxicos**. Es más amplia que la lista de pendientes confirmados; algunos identificadores son técnicos o forman parte de una firma. La ubicación es la declaración, no todas las referencias.

| Archivo | Identificadores actuales (línea y clase) |
|---|---|
| `TesisMCP/src/Aplicacion.tsx` | `setCsrfToken` (estado:35) |
| `TesisMCP/src/AplicacionDemo.tsx` | `Screen` (tipo:3), `IconName` (tipo:4) |
| `TesisMCP/src/api/apoyos.ts` | `inviteToken` (parametro:6) |
| `TesisMCP/src/api/capitulos.ts` | `reviewId` (parametro:86) |
| `TesisMCP/src/api/cliente.ts` | `match` (variable:111) |
| `TesisMCP/src/api/fuentes.ts` | `provider` (parametro:50), `sourceIds` (parametro:100) |
| `TesisMCP/src/api/investigacion.ts` | `tableVersionNo` (parametro:132) |
| `TesisMCP/src/api/recorridos.ts` | `stepCode` (parametro:112) |
| `TesisMCP/src/aplicacion/VistaRevision.tsx` | `comentariosPorSnapshot` (variable:73) |
| `TesisMCP/src/aplicacion/base.tsx` | `IconNameTesis` (tipo:4) |
| `TesisMCP/src/aplicacion/editor/BloqueArticulo.tsx` | `indexUtf16` (parametro:34), `cursorTexto` (variable:37), `registrarCursorTexto` (funcion:42) |
| `TesisMCP/src/aplicacion/editor/PanelDocumento.tsx` | `indexUtf16` (parametro:55) |
| `TesisMCP/src/aplicacion/editor/carga.ts` | `porSnapshot` (variable:70) |
| `TesisMCP/src/aplicacion/editor/citas.ts` | `indexUtf16` (parametro:32) |
| `TesisMCP/src/aplicacion/editor/tipos.ts` | `Loaded` (tipo:13), `SaveCitation` (tipo:15), `PendingSave` (tipo:16) |
| `TesisMCP/src/aplicacion/editor/useEstadoEditor.ts` | `editable` (variable:73), `indexUtf16` (parametro:222) |
| `TesisMCP/src/aplicacion/fuentes/useEstadoZotero.ts` | `ZoteroItem` (tipo:13), `cargandoItems` (estado:55), `establecerCargandoItems` (estado:55) |
| `TesisMCP/src/funcionalidades/asesoria/PantallaAsesor.tsx` | `Props` (interfaz:37), `CommentAnchor` (tipo:49) |
| `TesisMCP/src/funcionalidades/asesoria/anclajeBloque.ts` | `StableBlockAnchor` (tipo:3), `Block` (tipo:12), `segmentIndex` (parametro:19) |
| `TesisMCP/src/funcionalidades/ia/PantallaAsistenteIA.tsx` | `newVersion` (parametro:48), `TabKey` (tipo:51), `preferredBatchId` (parametro:171), `task_id` (parametro:224) |
| `TesisMCP/src/funcionalidades/artefactos/PanelRevisionCitas.tsx` | `EvidenceDecision` (tipo:13), `Props` (tipo:15), `utf16Offset` (parametro:29) |
| `TesisMCP/src/funcionalidades/artefactos/PantallaArtefactosInvestigacion.tsx` | `TabKey` (tipo:72), `tableVersionNo` (parametro:189), `keys` (variable:371) |
| `TesisMCP/src/funcionalidades/editor/PantallaEditorCapitulos.tsx` | `Props` (interfaz:10), `Loaded` (tipo:15), `SaveCitation` (tipo:16), `PendingSave` (tipo:17), `AVAILABLE_CHAPTERS` (variable:18), `sorted` (variable:29), `editable` (variable:55) |
| `TesisMCP/src/funcionalidades/editor/SelectorArtefactos.tsx` | `ArtifactChoice` (tipo:11), `Props` (tipo:15) |
| `TesisMCP/src/funcionalidades/biblioteca/PantallaBiblioteca.tsx` | `Props` (interfaz:49), `DuplicateCandidate` (tipo:61), `DuplicateReview` (tipo:62), `match` (variable:69), `primarySourceId` (parametro:634) |
| `TesisMCP/src/funcionalidades/proyectos/PantallaSeleccionProyecto.tsx` | `ProjectSelectionScreenProps` (interfaz:6) |
| `TesisMCP/src/funcionalidades/apoyos/PantallaEspacioApoyos.tsx` | `Props` (tipo:7) |
| `TesisMCP/src/funcionalidades/recorrido/PantallaRecorrido.tsx` | `Props` (interfaz:26) |

## CSS: clases y variables propias que siguen en inglés

Los nombres de clases escritos en `src/index.css` se relacionan con `className` en TSX. Son identificadores propios en gran parte traducibles, pero **cada** cambio debe actualizar tanto selectores como usos JSX; también hay clases dinámicas y estados (`active`, `disabled`) que exigen revisión. Las clases de terceros y utilidades Tailwind se conservan.

### Variables CSS propias

`--navy`:5, `--navy-2`:6, `--blue`:7, `--blue-hover`:8, `--blue-soft`:9, `--ink`:10, `--muted`:11, `--line`:12, `--line-soft`:13, `--surface`:14, `--white`:15, `--green`:16, `--green-soft`:17, `--amber`:18, `--amber-soft`:19, `--red`:20, `--red-soft`:21, `--violet`:22, `--violet-soft`:23, `--shadow-sm`:24, `--shadow-md`:25

### Selectores CSS registrados (primera línea de definición)

Se listan todos los nombres detectados mediante selectores de clase en el CSS propio. La detección textual puede incluir una coincidencia incidental: comprobarla antes de editar. Las clases que no tengan definición en este archivo pueden venir de Tailwind u otra hoja.

| Tramo de líneas de `src/index.css` | Clases detectadas (primera línea) |
|---|---|
| 1–100 | `icon`:39, `app-shell`:40, `app-main`:41, `sidebar`:43, `brand`:44, `brand-mark`:45, `main-nav`:48, `nav-item`:49, `nav-count`:52, `sidebar-project`:53, `eyebrow`:54, `sidebar-bottom`:59, `download-project`:60, `profile`:62, `avatar`:66, `topbar`:69, `breadcrumbs`:70, `top-actions`:70, `save-indicator`:74, `save-dot`:75, `icon-button`:76, `button`:79, `button-primary`:80, `button-secondary`:82, `button-danger`:84, `button-ghost`:85, `page`:88, `page-heading`:89, `section-card`:93, `next-step`:93, `quick-access`:93, `results-panel`:93, `preview-panel`:93, `advisor-main`:93, `review-inbox`:93, `section-title`:94, `text-link`:97, `project-summary`:99 |
| 101–200 | `meta-row`:102, `progress-block`:103, `progress-number`:104, `progress-track`:106, `dashboard-grid`:109, `chapter-list`:110, `chapter-row`:111, `chapter-number`:114, `dashboard-aside`:118, `step-icon`:120, `step-meta`:123, `count-badge`:133, `status`:135, `status-dot`:136, `status-neutral`:137, `status-blue`:138, `status-violet`:139, `status-danger`:140, `status-success`:141, `status-warning`:142, `editor-page`:144, `editor-titlebar`:145, `document-status`:149, `editor-toolbar`:150, `review-toolbar`:150, `toolbar-divider`:154, `toolbar-label`:155, `editor-workspace`:156, `editor-left`:157, `editor-right`:157, `panel-tabs`:160, `outline-tree`:164, `sources-panel`:164, `outline-progress`:165, `outline-chapter`:168, `outline-steps`:174, `source-row`:182, `pdf-icon`:184, `source-copy`:185, `row-more`:190, `document-area`:192, `review-document-area`:192, `page-ruler`:193, `paper`:195, `page-number`:196, `paper-kicker`:197 |
| 201–300 | `selected-text`:201, `review-selection`:201, `inline-citation`:202, `selection-menu`:204, `track-change`:208, `change-label`:209, `deleted`:211, `inserted`:212, `change-actions`:213, `right-tabs`:216, `context-strip`:217, `chat-body`:223, `user-message`:224, `assistant-message`:225, `message-author`:226, `assistant-avatar`:227, `citation-chip`:230, `ai-note`:231, `message-actions`:232, `chat-input`:234, `comments-summary`:238, `comments-list`:242, `advisor-comment`:243, `comment-head`:245, `advisor-avatar`:246, `anchored-quote`:252, `comment-actions`:254, `search-box`:257, `filter-bar`:260, `library-layout`:264, `results-head`:265, `table-head`:269, `table-row`:269, `preview-head`:279, `pdf-preview`:285, `fake-pdf`:286, `fragment`:292, `date-chip`:297, `advisor-summary`:298 |
| 301–400 | `advisor-content`:305, `simple-filters`:306, `student-table-head`:309, `student-row`:309, `inbox-note`:323, `review-page`:325, `review-header`:326, `back-button`:328, `approval-wrap`:332, `approval-tip`:333, `open-comments`:339, `review-workspace`:341, `version-panel`:342, `panel-heading`:343, `review-paper`:351, `margin-comments`:354, `margin-spacer`:357, `modal-backdrop`:359, `modal`:360, `modal-head`:361, `modal-icon`:363, `modal-search`:367, `citation-source`:369, `export-options`:378, `option`:379, `check-option`:381, `file-format`:382, `modal-actions`:388, `demo-pill`:398, `profile-trigger`:399 |
| 401–500 | `demo-notice`:402, `heading-actions`:404, `methodology-card`:405, `methodology-config`:408, `methodology-warning`:409, `methodology-steps`:410, `step-handle`:414, `permission-note`:415, `document-modes`:424, `panel-toggle-right`:430, `read-only`:455, `read-only-banner`:456, `demo-response-label`:465, `source-consultation`:466, `consultation-empty`:467, `evidence-stages`:471, `review-demo-strip`:473, `login-screen`:475, `login-brand-panel`:476, `login-brand`:478, `login-promise`:482, `login-feature-list`:486, `login-form-panel`:488, `login-demo`:489, `login-card`:490, `role-picker`:493, `login-field`:499 |
| 501–600 | `auth-scope`:502, `support-invite-login-note`:504, `support-workspace-notice`:504, `support-invite-link`:505, `support-source-picker`:509, `support-source-options`:512, `advisor-assignment-card`:519, `advisor-assignment-success`:524, `search-execution-linker`:525, `search-strategy-form`:528, `search-strategy-list`:528, `manual-execution-form`:528, `search-strategies-layout`:531, `search-strategy-actions`:535, `search-strategy-card`:537, `manual-execution-row`:539, `source-processing-actions`:546, `ocr-page-selection`:548, `pdf-text-mode`:551, `pdf-layout-selection`:556, `source-page-nav`:559, `source-review-note`:562, `source-segment-card`:563, `source-segment-meta`:564, `source-segment-heading`:565, `source-segment-caption`:565, `source-segment-text`:566, `source-table-scroll`:567, `source-data-table`:568, `source-raw-details`:571, `source-segment-provenance`:574, `source-analysis-result`:575, `duplicate-review-panel`:579, `duplicate-review-heading`:580, `duplicate-candidate-row`:580, `duplicate-decision-actions`:587, `document-jobs-panel`:592, `document-job-row`:594, `job-error`:598, `manuscripts-layout`:599, `manuscripts-list`:600, `manuscript-reader`:600 |
| 601–700 | `manuscript-upload-form`:603, `manuscript-row`:606, `manuscript-warning`:611, `manuscript-markdown`:612, `support-workspace-page`:617, `support-workspace-header`:618, `support-workspace-account`:622, `support-workspace-content`:623, `support-workspace-kicker`:624, `support-workspace-intro`:627, `support-workspace-task`:628, `support-contribution-form`:629, `support-workspace-section-title`:629, `support-resource-card`:635, `support-resource-heading`:636, `support-resource-note`:639, `support-excerpts`:640, `support-excerpt`:641, `support-form-footer`:648, `access-submit`:687, `access-demo`:687, `auth-alert`:689 |
| 701–800 | `access-loading`:706, `project-selection-page`:708, `project-selection-header`:709, `project-brand`:719, `project-user-menu`:721, `project-user-copy`:722, `project-selection-content`:725, `project-card-list`:727, `project-card`:728, `project-card-mark`:746, `project-card-copy`:757, `project-card-action`:762, `project-empty-state`:763, `project-state-card`:763, `create-project-card`:763, `empty-mark`:772, `field-optional`:778, `creation-uncertain`:780, `load-more-projects`:785, `connected-app-shell`:787, `connected-sidebar`:788, `connected-project-sidebar`:789, `connected-change-project`:794, `chapter-editor-page`:795, `chapter-editor-heading`:796, `chapter-picker`:799, `chapter-heading-fields`:800 |
| 801–900 | `chapter-status-row`:801, `chapter-dirty`:803, `chapter-saved`:804, `chapter-alert`:805, `chapter-info`:805, `chapter-notice`:805, `chapter-empty`:809, `chapter-block-list`:810, `chapter-block-card`:811, `chapter-block-toolbar`:812, `citation-lock`:816, `chapter-citations`:821, `chapter-artifact`:825, `chapter-editor-actions`:827, `chapter-add-actions`:828, `chapter-reload`:829, `chapter-recovery-actions`:830, `chapter-unsupported-text`:831, `chapter-compare`:832, `connected-project-page`:848, `connected-welcome`:849, `real-connection-pill`:853, `connected-status-card`:855, `connected-permissions-card`:855, `connected-idea`:864, `connected-next-step`:871, `demo-exit-button`:876 |
| 901–1000 | `workflow-page`:912, `workflow-header`:913, `workflow-nav-tabs`:916, `workflow-nav-tab`:917, `workflow-progress-card`:919, `workflow-progress-info`:920, `workflow-progress-bar-wrap`:922, `workflow-progress-bar`:923, `workflow-progress-fill`:924, `workflow-filters`:925, `workflow-task-grid`:928, `workflow-task-card`:929, `workflow-task-top`:931, `workflow-task-title-group`:932, `workflow-task-id-badge`:933, `workflow-task-title`:934, `workflow-task-badges`:935, `workflow-badge-protected`:936, `workflow-badge-optional`:937, `workflow-badge-chapter`:938, `workflow-task-desc`:939, `workflow-task-deps`:940, `workflow-p26-banner`:942, `workflow-task-actions`:943, `workflow-modal-backdrop`:944, `workflow-modal-card`:945, `artifact-picker`:949, `workflow-history-item`:953, `workflow-history-info`:954, `library-page`:958, `library-upload-box`:959, `library-source-grid`:961, `library-source-card`:962, `library-source-info`:964, `library-source-meta`:966, `passage-result-card`:967, `passage-quote`:968, `discovery-card`:969, `advisor-page`:972, `advisor-review-grid`:973, `advisor-doc-panel`:974, `advisor-comments-panel`:975, `review-comment-card`:976, `review-comment-anchor`:978, `review-anchor-location`:979, `decision-action-box`:980, `support-invitation-card`:981, `connected-screen`:987, `screen-header`:988, `screen-subtitle`:990, `screen-tabs`:991, `tab-btn`:992, `tab-content`:994, `ai-proposals-grid`:998, `ai-controls-card`:999, `ai-results-card`:999 |
| 1001–1100 | `task-preview-info`:1001, `badge`:1002, `task-desc`:1003, `job-details`:1004, `job-header`:1005, `job-badges`:1006, `badge-status-queued`:1007, `badge-status-running`:1008, `badge-status-succeeded`:1009, `badge-status-failed`:1010, `badge-status-cancelled`:1011, `badge-acceptance-pending`:1012, `badge-acceptance-accepted`:1013, `badge-acceptance-rejected`:1014, `job-progress-box`:1015, `diff-viewer`:1016, `diff-columns`:1017, `diff-col`:1018, `diff-content`:1020, `diff-meta`:1021, `json-pre`:1022, `decision-actions`:1023, `decision-notice`:1024, `actions-buttons`:1025, `decision-resolved-box`:1026, `ai-batches-view`:1029, `batches-sidebar`:1030, `batch-detail-panel`:1030, `sidebar-header`:1031, `batch-header-row`:1031, `syntheses-section`:1031, `section-header-row`:1031, `batch-task-choice`:1032, `batch-item`:1034, `batch-title`:1036, `synthesis-header`:1036, `data-table`:1037, `synthesis-card`:1038, `decision-row`:1039, `byoa-card`:1043, `byoa-flowchart`:1044, `byoa-box`:1045, `byoa-arrow`:1049, `byoa-rules`:1050, `byoa-setup`:1050, `code-block`:1052, `citation-review-panel`:1055, `citation-review-form`:1055, `citation-proposal-preview`:1055, `citation-proposal-columns`:1062, `citation-proposal-actions`:1064, `dataset-upload-card`:1066, `recipe-creation-card`:1066, `figure-creation-card`:1066, `citations-header-card`:1066, `datasets-browser-grid`:1067, `tables-browser-grid`:1067, `figures-browser-grid`:1067, `datasets-sidebar`:1068, `tables-sidebar`:1068, `figures-sidebar`:1068, `dataset-detail-panel`:1069, `table-detail-panel`:1069, `figure-detail-panel`:1069, `dataset-item`:1070, `recipe-item`:1070, `figure-item`:1070, `table-preview-box`:1075, `artifact-embed-card`:1076, `figure-preview-box`:1077, `figure-img-preview`:1078, `figure-meta`:1079, `citations-body-grid`:1082, `references-panel`:1083, `occurrences-panel`:1083, `reference-item`:1084, `ref-header`:1085, `ref-number`:1086, `ref-text`:1087, `missing-fields-note`:1088, `institutional-notice`:1089, `mark-item`:1090, `evidence-audit-panel`:1091, `evidence-card`:1092, `export-cards-grid`:1095, `export-card`:1096, `card-badge`:1097 |
| 1101–1200 | `spec-list`:1101, `card-notice`:1102, `btn-large`:1103, `chapter-save-and-export`:1104, `library-summary`:1111, `upload-box`:1112, `source-detail`:1115, `passages-panel`:1119, `passages-form`:1120, `aviso`:1124, `aviso-error`:1127, `version-sha`:1128, `editor-recovery`:1129, `paper-block`:1130, `paper-block-textarea`:1131, `paper-heading-block`:1137, `paper-artifact`:1141, `paper-citations`:1144, `paper-block-actions`:1145, `paper-snapshot`:1149 |
| 1201–1300 | `btn-primary`:1223, `btn-secondary`:1223, `btn-danger`:1223, `btn-success`:1223, `btn-sm`:1250, `form-group`:1253, `field-hint`:1267, `empty-hint`:1267, `alert`:1269, `alert-error`:1271, `alert-success`:1272, `alert-warning`:1273, `actions-row`:1274, `byoa-secret-panel`:1277, `byoa-connection`:1278, `byoa-secret-value`:1279, `byoa-connection-list`:1280, `byoa-connection-head`:1283, `byoa-setup-grid`:1286, `byoa-connection-toolbar`:1291 |
| 1301–1400 | `chapter-editor-preferences`:1332, `chapter-format-help`:1336, `editor-format-choice`:1342 |

## Comentarios y textos de plantilla en inglés

| Archivo | Línea | Texto o situación |
|---|---:|---|
| `TesisMCP/src/api/cliente.ts` | 50, 59 | Comentarios ingleses sobre JSON malformado y página HTML de CSRF. |
| `TesisMCP/src/funcionalidades/asesoria/PantallaAsesor.tsx` | 173 | Comentario sobre snapshot enviado por defecto. |
| `TesisMCP/src/funcionalidades/recorrido/PantallaRecorrido.tsx` | 141 | Comentario sobre cambios sin guardar. |
| `TesisMCP/src/funcionalidades/biblioteca/PantallaBiblioteca.tsx` | 354, 440, 498, 522, 607, 648 | Comentarios de manejadores de carga, pasajes, descubrimiento e importación. |
| `TesisMCP/src/funcionalidades/artefactos/PantallaArtefactosInvestigacion.tsx` | 866 | Comentario de fallback de vista previa. |
| `TesisMCP/src/funcionalidades/proyectos/PantallaSeleccionProyecto.tsx` | 171 | Comentario sobre resultado incierto del POST. |
| `TesisMCP/src/index.css` | 1042 | Encabezado `BYOA Architecture`. |
| `TesisMCP/index.html` | 2, 7 | Marcadores `<!-- figma:lang -->` y `<!-- figma:title -->`: son plantilla de Figma; verificar generación antes de sustituirlos. |

## Contratos que se mantienen tal como están

- **Backend/API:** claves de `TesisMCP/src/api/tipos.ts` (`project_id`, `chapter_no`, `content_tree`, `source_id`, `group_id`, `expected_version`, etc.), rutas `/api/v1`, valores de estado, cabeceras HTTP y estructura real de solicitudes/respuestas.
- **React/DOM/TypeScript:** `useState`, `useEffect`, `useRef`, `current`, `className`, `onClick`, `FormData`, `RequestInit`, `Blob`, `Headers`, `fetch`, `Promise`, `Error`, `Event`, atributos HTML y tipos de librerías.
- **Otros protocolos:** nombres exigidos por Zotero, DOI, OAuth, CSS estándar y comandos de Vite/pnpm. `use` debe mantenerse como prefijo de hooks personalizados.
- **Nombres internos similares a contratos:** `EditorCtx.loaded` sí puede traducirse con sus usos; `DocumentoCapitulo.content_tree` no. Diferenciar siempre el tipo que declara el miembro.

## Orden de cierre

1. Las familias de tipos internos listadas arriba ya se comprobaron en el código actual; muchas filas son históricas y no se deben tratar como pendientes sin localizar la declaración.
2. Revisar identificadores locales y comentarios restantes con contexto semántico. No traducir nombres de campos de API, tipos de respuesta, claves JSON, valores de estado ni propiedades del DOM/framework.
3. Revisar la nomenclatura de archivos/directorios por separado: mantener los prefijos de descubrimiento de Vite/React y las convenciones de herramientas, y traducir solo módulos internos con todos sus importadores coordinados.
4. Ejecutar la puerta de verificación una vez cerrada la traducción, no antes. El resultado funcional se documenta por separado de la cobertura lingüística.

## Registro de resolución para futuras pasadas

Cada símbolo corregido o conservado debe anotarse aquí para que otra revisión no lo vuelva a declarar pendiente sin motivo. Estados admitidos: `PENDIENTE`, `TRADUCIDO` y `CONSERVADO_POR_CONTRATO`. No marcar `TRADUCIDO` solo por buscar una cadena; comprobar declaración y referencias.

| Archivo y símbolo | Estado | Motivo o contrato | Cambio asociado |
|---|---|---|---|
| `src/aplicacion/editor/tipos.ts` · contexto y miembros | TRADUCIDO | ContextoEditor, CapituloCargado, CitaParaGuardar, GuardadoPendiente; claves de respuestas API intactas | Usos/importaciones actualizados |
| `src/funcionalidades/editor/PantallaEditorCapitulos.tsx` · tipos locales | TRADUCIDO | Tipos renombrados a español; campos de payload conservados | Usos del componente actualizados |
| `src/index.css` · clases dinámicas de estado | TRADUCIDO | Clases visuales españolas mediante mapa explícito; valores API ingleses preservados | JSX y CSS coordinados |

## Limitaciones del inventario

La extracción de declaraciones TypeScript y CSS es estática. La lista de candidatos usa vocabulario inglés; puede omitir abreviaturas, cadenas visibles, clases generadas o nombres de objeto computados. Por eso no es un certificado automático de exhaustividad. Las filas históricas deben cotejarse con el código actual y el registro de resolución; una búsqueda por palabra no basta para declarar un pendiente.


## Resolución adicional — 2026-11-04

Se tradujeron identificadores internos preferredBatchId, reviewId, stepCode, segmentIndex, utf16Offset y el componente ZoteroPanel. Los estados de trabajos y aceptación de la pantalla de IA ahora se presentan con etiquetas en español y se conectan con clases CSS españolas mediante mapas explícitos. Los estados serializados por la API no se cambiaron.

El inventario léxico previo conserva listas de auditoría que pueden contener nombres ya resueltos. Antes de usar una fila como pendiente, comprobar el código actual y este registro; no volver a cambiar campos de src/api/tipos.ts ni claves de JSON por una coincidencia de nombre.
