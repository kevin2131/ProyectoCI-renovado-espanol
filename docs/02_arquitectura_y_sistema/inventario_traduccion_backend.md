# Inventario específico de traducción pendiente: backend y puente MCP

**Raíz auditada:** `ProyectoCI-renovado-espanol`.
**Auditoría de base:** 2026-11-03; reauditoría parcial: 2026-11-04.
**Plan de trabajo y criterios de cierre:** [plan_traduccion_restante.md](./plan_traduccion_restante.md).

**Estado de la línea base al 2026-11-03:** revisión en curso. Las listas de símbolos y líneas son una línea base previa a la tanda actual y deben verificarse contra el código presente. Ya se tradujeron numerosos identificadores internos, variables locales y comentarios; también se corrigieron referencias de importación y una referencia de prueba desfasadas. Aún no se certifica que el backend arranque, migre o pase pruebas.

## Actualización del checkout — 2026-11-04

Los paquetes actuales son `backend/thesis/servicios/`, `backend/thesis/integraciones/` y `backend/thesis/entornos_agente/`. El subpaquete de materialización es `servicios/materializadores_pasos/`. Se actualizaron referencias de importación y documentación. Se tradujeron variables internas del extractor de PDF y la clase de extracción fundamentada; `manage.py check` pasó. Los candidatos de las tablas son históricos y no representan un conteo actualizado de trabajo restante. Quedan nombres locales y pruebas por decidir con referencias físicas.

## Alcance y fuente de verdad

- Código activo: `backend/thesis/servicios/`, `backend/thesis/integraciones/`, `backend/thesis/api/`, `backend/thesis/entornos_agente/`, `backend/thesis/management/`, `backend/thesis/models/`, `core/` y `mcp_server/`.
- Scripts de soporte del backend: `scripts/verificar_proyecto.py`, `scripts/recuperacion_local.py`, `scripts/evaluar_multiformato.py` y `scripts/verificar_podman.sh`. Los generadores de informes y diagramas son herramientas del repositorio, no runtime del backend; se registran en el inventario general.
- El inventario general `docs/02_arquitectura_y_sistema/inventario_traduccion_pendiente.md` incluye candidatos léxicos del backend, frontend, scripts y pruebas. Este documento especializa la auditoría del backend. El frontend tiene `docs/02_arquitectura_y_sistema/inventario_traduccion_frontend.md`.
- La evidencia es el código físico del checkout actual. Los nombres listados por el detector son **candidatos**: antes de cambiarlos hay que verificar importaciones, llamadas por palabra clave, serialización, introspección y persistencia.

## Fronteras que no deben traducirse sin un cambio de contrato

| Superficie | Ejemplos físicos | Acción |
|---|---|---|
| Modelos y migraciones Django | `backend/thesis/models/`, `backend/thesis/migrations/`, `models/__init__.py` | Conservar nombres de modelos, campos, `db_table` y migraciones. Cambiarlos exige un plan explícito de compatibilidad y migración. |
| Esquemas HTTP/OpenAPI | `backend/thesis/api/esquemas.py`; campos como `project_id`, `chapter_no`, `expected_version`, `source_id` | Mantener nombres de campos y valores serializados que usa el frontend; no confundirlos con variables locales homónimas. |
| Rutas y operaciones HTTP | `backend/thesis/api/rutas_*.py`, `backend/thesis/api/__init__.py` | Mantener URLs, métodos y `operation_id` publicados. Los nombres privados de función se evalúan aparte. |
| Herramientas/prompts MCP publicados | `mcp_server/server.py`, `mcp_server/herramientas_proyecto.py`, `mcp_server/prompts/` | Conservar nombres de herramientas, prompts, parámetros y claves de respuesta visibles al agente, salvo evolución versionada. |
| Adaptadores BYOA/LLM | `backend/thesis/entornos_agente/base.py`, `backend/thesis/integraciones/llm/base.py` | Se tradujeron las interfaces internas junto con sus implementaciones y consumidores. Se conservan protocolos externos, nombres del SDK, valores serializados y rutas. |
| Framework y CLI | `ready`, `authenticate`, métodos ORM (`bulk_create`, `get_or_create`), `manage.py`, comandos de management, variables de entorno | Son interfaces impuestas o publicadas. Conservar sus identificadores. |

## Funciones y clases internas: decisión actual

Los nombres siguientes fueron candidatos en una inspección anterior. En el código actual, los helpers de capítulos, búsqueda, invitaciones, trabajos BYOA y materializadores están traducidos, y sus referencias conocidas se actualizaron. El contexto de materialización usa campos españoles; los nombres de campos ORM que aparecen a la derecha de las consultas se mantienen sin cambios.

- El nombre heartbeat en heartbeat_byoa_trabajo se mantiene como término del protocolo de señal de actividad BYOA.
- DomainError se llama ahora ErrorDominio; StepExecutionContext, StepHandler y STEP_HANDLERS se tradujeron y se sincronizaron con los materializadores.
- PROVIDER_MAP se tradujo a MAPA_PROVEEDORES, conservando valores de origen como SCOPUS y WOS.
- Los nombres internos de las clases de adaptadores y errores LLM/BYOA se tradujeron en declaraciones, importaciones, implementaciones y pruebas.
- StrictOutput, P01Output–P32Output y los esquemas de síntesis se conservan porque sus títulos/clases pueden entrar en esquemas estructurados enviados al agente. AgentConnectionBearer se conserva porque la biblioteca de autenticación puede usar su nombre para OpenAPI.
- Los nombres de modelos persistidos Django, campos ORM, operation_id, parámetros/valores MCP, claves JSON y códigos P01–P32 se conservan por contrato.

## Variables locales candidatas por archivo

Esta sección usa declaraciones de Python detectadas en funciones, con la línea de su primera asignación. La lista es amplia y **no autoriza un reemplazo global**. Nombres como `source` pueden ser variable local traducible en una función y campo ORM protegido en otra. Se excluyen migraciones y pruebas; los scripts de informes/diagramas aparecen solo en el inventario general.

| Archivo | Nombres locales observados (primera línea) |
|---|---|
| `backend/thesis/entornos_agente/antigravity_cli.py` | `config_path`:47, `event`:54, `tool_name`:59, `result`:64 |
| `backend/thesis/entornos_agente/codex_cli.py` | `item`:18, `result`:22, `key`:23, `value`:23, `name`:27, `path`:49, `values`:72, `tool_name`:86, `event`:106, `event_type`:109, `payload`:118, `structured`:133 |
| `backend/thesis/entornos_agente/opencode_cli.py` | `path`:19, `name`:20, `tool_name`:57, `content`:61, `event`:81, `kind`:84, `part`:87, `text`:88, `message`:99, `structured`:107, `result`:110 |
| `backend/thesis/api/rutas_apoyos.py` | `path`:46, `filename`:46, `content_type`:47 |
| `backend/thesis/api/rutas_capitulos.py` | `item`:52, `stream`:58, `result`:76 |
| `backend/thesis/api/rutas_evidencia.py` | `result`:83 |
| `backend/thesis/api/rutas_fuentes.py` | `result`:16 |
| `backend/thesis/api/rutas_generacion.py` | `job`:14, `status_code`:26, `batch`:37, `item`:40, `result`:65 |
| `backend/thesis/api/rutas_integraciones.py` | `result`:40 |
| `backend/thesis/api/rutas_investigacion.py` | `result`:17, `path`:48 |
| `backend/thesis/api/rutas_recorridos.py` | `payload_data`:16 |
| `backend/thesis/api/rutas_resumen.py` | `project`:24, `stream`:35, `filename`:37, `result`:82 |
| `backend/thesis/integraciones/alicia.py` | `request`:18, `response`:26, `payload`:27, `name`:43, `entry`:49, `handle`:62, `authors`:63, `year`:66, `match`:69, `abstract_list`:80, `query`:105, `results`:117 |
| `backend/thesis/integraciones/articulos_peruanos.py` | `query`:21, `request`:31, `response`:36, `payload`:37, `results`:41, `work`:42, `authors`:46, `author`:50, `landing_page`:58 |
| `backend/thesis/integraciones/crossref.py` | `response`:24, `payload`:29, `message`:34 |
| `backend/thesis/integraciones/disposicion_pdf.py` | `has_column_header`:71, `row`:71, `cell`:71, `detected_headers`:72, `value`:72, `rows`:73, `has_detected_headers`:74, `column_count`:75, `headers`:76, `index`:76, `cell_structure`:78, `columns`:98, `caption`:111, `blocks`:126, `segments`:127, `table_no`:128, `table_captions`:129, `item`:130, `cells`:138, `column_headers_detected`:138, `text`:147, `page`:177, `selected`:192, `page_text`:197, `table_segments`:198, `completed`:200, `start`:221, `end`:221, `kind`:224, `event_phase`:226, `result`:236, `page_no`:246 |
| `backend/thesis/integraciones/docx.py` | `code`:20, `items`:26, `start`:27, `key`:33, `item`:34, `found`:47, `citation`:52, `field_type`:56, `field`:62, `entry`:76, `citations`:82, `part`:83, `root`:86, `index`:87, `paragraph`:87, `document`:99, `blocks`:121, `text`:124, `style_name`:125, `image_nodes`:137, `image`:138, `label`:139, `rows`:142, `row`:143, `cells`:144, `cell`:144, `block`:150 |
| `backend/thesis/integraciones/grobid.py` | `parsed`:18, `response`:32, `size`:34, `chunk`:35, `result`:40, `author`:54, `name`:57, `root`:62, `header`:67, `analytic_header`:68, `title`:69, `authors`:72, `references`:75, `item`:76, `source`:79, `ref_title`:80, `ref_authors`:83 |
| `backend/thesis/integraciones/importacion_bibliografica.py` | `title`:25, `authors`:28, `author`:31, `year_raw`:32, `year_match`:33, `year`:34, `rows`:55, `last_key`:57, `line`:65, `match`:66, `value`:75, `key`:89, `depth`:108, `start`:108, `kind`:145, `body_start`:146, `end`:148, `fields_text`:170, `fields`:171, `cursor`:172, `field`:180, `author_text`:191, `reader`:205, `header`:224, `normalized`:225, `name`:227, `row`:234, `target`:234, `file_format`:245, `text`:251, `raw_rows`:254 |
| `backend/thesis/integraciones/llm/desarrollo.py` | `raw_text`:58 |
| `backend/thesis/integraciones/llm/fabrica.py` | `_TEST_ADAPTER_OVERRIDE`:14, `name`:22, `api_key`:32, `model`:37 |
| `backend/thesis/integraciones/llm/gemini.py` | `effective_model`:51, `system_parts`:53, `config`:80, `response`:93, `code`:103, `raw_text`:141, `parsed_json`:146 |
| `backend/thesis/integraciones/multiformato.py` | `item`:35, `segments`:65, `paragraph_no`:66, `table_no`:67, `value`:72, `image_index`:79, `row_no`:86, `row`:86, `values`:87, `cell`:87, `text`:88, `values_book`:139, `values_sheet`:145, `cells`:148, `formula_or_value`:150, `cached_value`:153, `image_no`:167, `image`:167, `anchor`:169, `details`:190, `segment`:191 |
| `backend/thesis/integraciones/ocr.py` | `available`:26, `line`:38, `requested`:41, `missing`:42, `version_line`:46, `part`:60, `page`:67, `page_args`:69 |
| `backend/thesis/integraciones/openalex.py` | `request`:18, `response`:20, `payload`:21, `match`:30, `work_id`:33, `work`:39, `normalized`:40, `works`:58, `authors`:69, `author`:72 |
| `backend/thesis/integraciones/pdf.py` | `parsed`:25, `item`:32, `digest`:46, `size`:47, `response`:49, `content_type`:50, `output`:53, `chunk`:54, `header`:61, `pages`:74, `page`:79, `match`:96, `count`:99, `raw_pages`:102, `number`:103, `result`:113, `default_pages`:119, `raw_extracted_pages`:121, `page_texts`:122, `index`:123, `text`:123 |
| `backend/thesis/integraciones/semantic_scholar.py` | `headers`:20, `api_key`:21, `request`:24, `response`:26, `payload`:27 |
| `backend/thesis/management/commands/issue_mcp_token.py` | `user`:15 |
| `backend/thesis/management/commands/run_ai_worker.py` | `cursor`:43, `interrupted_count`:52, `stop_event`:61 |
| `backend/thesis/management/commands/run_byoa_connector.py` | `global_config_path`:33, `config`:37, `name`:44, `entry`:44, `command_line`:48, `value`:48, `reader`:62, `writer`:62, `result`:65, `response`:105, `job`:109, `task`:125, `job_id`:126, `repository_root`:146, `temp_dir`:147, `schema_path`:149, `model_schema`:150, `mcp_config_path`:172, `prompt_input`:188, `stderr_lines`:200, `check`:211, `final_result`:227, `output_parts`:228, `line`:232, `event`:233, `payload`:239, `tool_name`:243, `matched_tool`:244, `return_code`:257, `stderr_summary`:266, `error_code`:273, `structured`:280, `detail`:297, `safe_lines`:300 |
| `backend/thesis/management/commands/run_document_worker.py` | `cursor`:24 |
| `backend/thesis/servicios/acceso.py` | `scoped_project_id`:6 |
| `backend/thesis/servicios/apariciones_citas.py` | `payload`:25, `paragraph_order`:43, `index`:43, `block`:43, `normalized`:47, `requested_source_ids`:49, `occurrence_count`:50, `mark_index`:51, `block_id`:55, `sources`:57, `rows`:67, `seen_sources`:68, `item`:69, `source_id`:72, `source`:87, `items`:98, `source_row`:99, `reference_snapshot`:101, `row`:129, `group_key`:130 |
| `backend/thesis/servicios/artefactos_documentales.py` | `block`:25, `root`:45, `path`:46, `payload`:49, `blocks`:67, `expected`:68, `item`:72 |
| `backend/thesis/servicios/autenticacion_mcp.py` | `digest`:29, `connection`:39 |
| `backend/thesis/servicios/bibliografia.py` | `project`:26, `execution`:27, `execution_uuid`:30, `provider_key`:38, `record_provider`:39, `filename`:42, `extension`:43, `content`:46, `rows`:49, `file_sha256`:52, `duplicate_candidates`:55, `linked_sources`:56, `row_no`:58, `row`:58, `duplicate_rows`:60, `source`:65, `created`:65, `link_created`:87 |
| `backend/thesis/servicios/busqueda.py` | `project`:20, `source`:21, `partial_source`:24, `excerpt`:28, `start`:29, `value`:30, `segment`:35, `rows`:47, `query`:63, `project_passages`:66, `item`:87 |
| `backend/thesis/servicios/citas_ieee.py` | `authors`:11, `authors_text`:14, `author`:14, `title`:15, `year`:17, `missing`:21, `parts`:31, `rows`:49, `block_order`:52, `index`:53, `block`:53, `source_numbers`:56, `frozen_references`:57, `row`:58, `group_key`:59, `source_id`:64, `number`:76, `references`:78, `reference_text`:80, `project`:103, `document`:104 |
| `backend/thesis/servicios/conexiones_agente.py` | `project`:39, `clean_name`:40, `value`:43, `_label`:43, `connection`:47 |
| `backend/thesis/servicios/consultas_capitulo.py` | `project`:16, `chapter`:19, `latest`:20, `progress_query`:21, `profile`:22, `snapshot`:56 |
| `backend/thesis/servicios/contexto_trabajo_ia.py` | `snapshot`:13, `target`:23, `execution`:25, `progress`:31, `excerpt`:44, `active_workflow`:61, `tasks_dump`:70, `current_schema`:78, `current_snapshot`:86, `current_hash`:89 |
| `backend/thesis/servicios/contratos_pasos.py` | `item`:58, `title`:86, `value`:89 |
| `backend/thesis/servicios/datos_investigacion.py` | `text`:53, `value`:59, `columns`:72, `index`:73, `header`:73, `headers`:90, `name`:92, `normalized`:96, `stream`:104, `reader`:105, `rows`:109, `row`:110, `kind`:120, `item`:145, `values_book`:164, `selected`:174, `values_sheet`:181, `rows_iter`:186, `formula_header_cells`:190, `value_header_cells`:190, `raw_headers`:191, `cell`:191, `formula_count`:202, `formula_row`:204, `value_row`:204, `formula_cell`:214, `value_cell`:215, `filename`:255, `extension`:256, `digest`:262, `size`:263, `target`:265, `chunk`:266, `latest`:292, `existing`:304, `current`:309, `current_no`:310, `root`:314, `destination`:315, `project`:328, `key`:333, `folder`:334, `temp`:335, `existing_version`:338, `dataset`:342, `created`:349, `result`:404, `path`:408 |
| `backend/thesis/servicios/decisiones_duplicado_fuente.py` | `project`:34, `source_uuid`:35, `key`:37, `decision_value`:42, `existing_key`:56, `latest_no`:62, `sources`:68, `source`:69, `source_a`:75, `source_b`:75, `match`:76, `row`:83, `rows`:93, `current`:96 |
| `backend/thesis/servicios/decisiones_propuesta_ia.py` | `content`:24, `output_data`:35, `project`:53, `job`:54, `profile`:62, `chapter_no`:65, `chapter`:66, `proposed_tree`:72, `normalized_markdown`:72, `current`:75, `block`:78, `diff_payload`:81, `dec_key`:113, `document_diff`:159, `content_md`:174, `save_res`:175, `new_state_version`:185, `document_res`:187 |
| `backend/thesis/servicios/descubrimiento.py` | `query`:10 |
| `backend/thesis/servicios/descubrimiento_peru.py` | `title_clean`:15, `combined_text`:17, `project`:46, `query`:47, `profile`:55, `provider_errors`:62, `provider_successes`:63, `local_query`:68, `classified_results`:97, `item`:98, `year_weight`:120, `final_list`:124 |
| `backend/thesis/servicios/documentos_capitulo.py` | `blocks`:40, `normalized_blocks`:44, `total_text`:46, `markdown_blocks`:47, `block`:48, `kind`:51, `block_id`:56, `normalized`:63, `ref_field`:65, `hash_field`:65, `artifact_id`:68, `digest`:73, `caption`:76, `items`:83, `item`:85, `index`:92, `text`:95, `line`:109, `normalized_tree`:118, `content_md`:119, `result`:146, `paragraph_lines`:147, `list_items`:148, `list_kind`:149, `in_code`:150, `code_lines`:151, `raw_line`:168, `tree`:227, `project`:237, `document`:240, `current_state`:244, `latest_by_step`:248, `step_code`:255, `profile_version`:265, `source`:290, `row`:293, `key`:307, `citation_rows`:313, `citation_manifest_sha256`:313, `tree_bytes`:314, `content_sha256`:315, `profile`:318, `chapter`:319, `existing`:325 |
| `backend/thesis/servicios/duplicados_fuentes.py` | `value`:10, `normalized_doi`:19, `normalized_title`:21, `same_title`:22, `query`:34, `source`:38, `match`:39 |
| `backend/thesis/servicios/ejecucion_recorrido.py` | `project`:18, `workflow`:19, `task`:27, `item`:41, `profile`:51, `canonical_input`:65, `canonical_output`:66, `target`:73, `progress`:82, `target_output`:87, `prior`:89, `value`:94, `part`:95, `locked_profile`:107, `existing`:111, `latest`:120, `digest`:122, `execution`:123 |
| `backend/thesis/servicios/envio_capitulo.py` | `project`:13, `profile`:17, `chapter`:18, `content_parts`:34, `document`:35, `document_revision`:36, `active_wf`:45, `chapter_tasks`:53, `required_task_ids`:54, `legacy_task_ids`:57, `custom_task_ids`:61, `completed_task_ids`:64, `missing`:79, `task`:86, `progress`:94, `evidence`:106, `completed`:193, `code`:203, `section`:245, `document_artifacts_manifest`:255, `last_snapshot`:267, `next_snapshot_no`:268, `consolidated_content_md`:270, `canonical_payload`:272, `payload_bytes`:289, `payload_sha256`:290, `snapshot`:292 |
| `backend/thesis/servicios/esquemas_salida.py` | `encoded`:25, `key`:35, `value`:37, `part`:66, `field`:67 |
| `backend/thesis/servicios/estrategias_busqueda.py` | `key`:22, `provider`:28, `title`:31, `query_text`:33, `normalized_concepts`:43, `value`:47, `search_url`:61, `parsed`:63, `query`:110, `strategy`:113, `project`:120, `digest`:122, `prior`:136, `latest_no`:177, `latest`:193, `rows`:195, `row`:197, `selected`:201, `execution`:232 |
| `backend/thesis/servicios/evidencia.py` | `project`:14, `source`:15, `title`:26, `authors`:27, `part`:27, `item`:28, `title_similarity`:29, `entry`:31, `excerpt`:66, `match`:75, `start`:77, `end`:77, `candidate`:78, `actual_start`:81 |
| `backend/thesis/servicios/evidencia_citas.py` | `source`:21, `normalized_id`:50, `project`:70, `key`:73, `block`:76, `item`:76, `text`:80, `claim_text`:85, `excerpt`:89, `prior`:103, `existing`:105, `matched_text`:112, `review`:115, `latest`:151, `row`:178 |
| `backend/thesis/servicios/exploracion.py` | `state`:13, `works`:23 |
| `backend/thesis/servicios/exportaciones.py` | `section`:28, `style_name`:36, `paragraph_style`:39, `font_name`:49, `font_size`:49, `title_style`:69, `heading_name`:74, `header`:83, `field`:86, `existing`:98, `columns`:99, `authors`:107, `author`:110, `year`:111, `author_text`:114, `title`:132, `missing`:137, `value`:137, `source_text`:139, `result`:148, `item`:149, `raw_line`:164, `line`:165, `caption`:186, `rows`:189, `table`:190, `cell`:192, `label`:192, `row`:194, `cells`:195, `paragraph`:208, `block`:219, `kind`:220, `marks_by_block`:244, `text`:254, `cursor`:255, `references_by_source`:294, `citations`:308, `index`:310, `source_id`:310, `citation`:312, `locator_text`:315, `references`:340, `project`:357, `chapter`:360, `document_row`:363, `document`:367, `citation_view`:373, `figure_width`:375, `stream`:380, `latest`:392, `chapter_no`:405, `code`:406, `snapshot`:427 |
| `backend/thesis/servicios/figuras_investigacion.py` | `result`:37, `candidate`:48, `font_path`:55, `image`:66, `title_font`:68, `label_font`:68, `line_no`:70, `line`:70, `value`:97, `index`:102, `label`:102, `label_text`:115, `output`:121, `encoded`:128, `columns`:132, `rows`:132, `row`:134, `kind`:146, `key`:151, `y_value`:164, `x_value`:167, `x_number`:173, `project`:198, `source`:205, `output_hash`:221, `figure`:229, `previous`:231, `latest`:237, `current_no`:238, `storage_root`:241, `path`:243, `stream`:251, `item`:291, `root`:313 |
| `backend/thesis/servicios/fuentes.py` | `digest`:26, `source_file`:27, `chunk`:28, `pages`:36, `parts`:41, `start`:43, `end`:44, `source`:58, `details`:61, `ocr_progress`:72, `created`:113, `project`:135, `work`:136, `job`:147, `root`:164, `destination`:165, `temp`:166, `count`:170, `duplicate`:173, `page`:187, `label`:211, `filename`:214, `extension`:215, `mime_by_extension`:216, `layout_pages`:226, `job_kind`:235, `folder`:237, `size`:241, `output`:243, `header`:252, `result`:259, `path`:320, `pdf_text_mode`:324, `pages_by_no`:331, `table_segments`:332, `layout_progress`:333, `layout_requested`:334, `layout_skipped`:335, `layout_failed`:336, `layout_processed`:337, `page_no`:345, `digital_pages`:347, `selected_layout_pages`:349, `structured`:351, `text`:359, `segment`:425, `page_count`:447, `native_pages`:448, `prior_text_pages`:449, `missing_pages`:450, `requested_pages`:451, `selected_pages`:452, `input_pdf`:458, `previous_derived`:459, `candidate`:461, `ocr_details`:478, `pages_with_digital_text`:481, `ocr_order_pages`:482, `pages_with_text`:494, `page_texts`:495, `completed_ocr_pages`:529, `remaining_pages`:530, `selected_table_ids`:582, `new_segments`:589, `values`:591, `query`:624, `excerpt`:632, `segments`:652, `method_by_extension`:653, `rows`:659, `item`:695 |
| `backend/thesis/servicios/fuentes_descubrimiento.py` | `value`:24, `parsed`:29, `provider_key`:40, `provider`:41, `match`:48, `title`:62, `authors`:65, `author`:67, `year`:70, `execution_uuid`:100, `execution`:103, `project`:110, `normalized`:111, `query`:114, `source`:118, `created`:119, `link_created`:136, `metadata_conflict`:144, `rows`:182, `link`:196 |
| `backend/thesis/servicios/geografia.py` | `normalized_term`:25, `key`:95 |
| `backend/thesis/servicios/grobid.py` | `project`:16, `source`:17, `references`:24, `root`:41, `storage_key`:42, `expected_sha`:43, `path`:44, `existing`:47, `parsed`:51 |
| `backend/thesis/servicios/invitaciones_apoyo.py` | `project`:38, `profile`:109, `workflow`:110, `task`:115, `sources`:119, `duplicate`:124, `invitation`:131, `source`:143, `item`:152, `result`:185, `query`:226, `remaining_excerpt_slots`:248, `excerpt`:265, `root`:289, `path`:290, `digest`:293, `chunk`:295, `filename`:299, `response_text`:307, `excerpt_ids`:314, `value`:314, `payload_hash`:315, `existing`:328 |
| `backend/thesis/servicios/lotes_ia.py` | `normalized`:38, `item`:40, `task_id`:43, `input_data`:44, `job`:58, `status`:61, `items`:79, `jobs`:82, `project`:119, `normalized_tasks`:120, `key`:122, `request_data`:127, `request_sha256`:132, `profile`:135, `existing`:136, `workflow`:149, `task_ids`:160, `workflow_tasks`:161, `task`:163, `missing`:165, `batch`:180, `item_order`:190, `child_key`:191, `job_data`:192, `result`:252 |
| `backend/thesis/servicios/manuscritos.py` | `result`:17, `citation`:31, `project`:38, `label`:39, `root`:42, `folder`:43, `temp`:45, `digest`:46, `size`:47, `output`:49, `chunk`:50, `header`:57, `duplicate`:60, `destination`:69, `job`:76, `path`:93, `citations`:96, `item`:105, `query`:143 |
| `backend/thesis/servicios/pasos.py` | `project`:40, `chapter_no`:43, `key`:47, `content_md`:50, `profile`:64, `chapter`:65, `existing`:67, `active_wf`:84, `prompt_text_used`:85, `context_snapshot`:87, `wf_task`:99, `target`:107, `target_id`:108, `progress`:111, `target_output`:116, `previous_execution`:118, `reason`:121, `value`:124, `part`:125, `previous`:151, `previous_revision`:159 |
| `backend/thesis/servicios/plantilla_recorrido.py` | `source`:72, `target`:73, `state`:78, `path`:79, `payload`:107, `encoded`:112, `tasks`:118, `task_dump`:119, `latest`:154, `task_records`:166, `tasks_dump`:167, `code`:170, `is_active`:173, `prompt_text`:198, `s_code`:215, `t_code`:216 |
| `backend/thesis/servicios/proyectos.py` | `project`:21, `profile`:60, `consistency_rows`:61, `row`:68 |
| `backend/thesis/servicios/recorridos.py` | `project`:49, `draft`:57, `latest_version`:94, `task_map`:111, `new_t`:113, `existing_tasks`:161, `t_update`:162, `task_id`:163, `title`:167, `prompt_text`:168, `output_schema`:178, `chapter_no`:181, `task_obj`:186, `p_text`:234, `tasks_dump`:309, `profile`:322, `new_wf`:349, `active_wf`:443, `task`:451 |
| `backend/thesis/servicios/reemplazos_citas.py` | `payload`:21, `project`:61, `source_uuid`:64, `key`:64, `document`:72, `prior`:91, `previous_reference`:97, `prior_decision`:131, `target_seen`:156, `citation_input`:157, `source_items`:159, `source_item`:160, `source_id`:161, `item`:166 |
| `backend/thesis/servicios/revisiones.py` | `project`:15, `advisor`:25, `existing`:29, `created`:35, `chapter`:50, `tree`:58, `block`:61, `item`:61, `kind`:65, `text`:67, `items`:69, `snapshot`:91, `anchor_text`:98, `block_anchor`:108, `value`:109, `block_text`:114, `comments`:164, `belongs_to_project`:179, `target`:205, `row`:250 |
| `backend/thesis/servicios/serializacion_capitulo.py` | `link`:65, `field`:66, `value`:66 |
| `backend/thesis/servicios/serializacion_fuentes.py` | `result`:9 |
| `backend/thesis/servicios/serializacion_recorrido.py` | `tasks`:32 |
| `backend/thesis/servicios/sintesis_lotes.py` | `sources`:89, `source`:96, `items`:124, `task_ids`:131, `item`:132, `job`:133, `project`:152, `request_data`:155, `value`:155, `request_hash`:156, `batch`:158, `existing`:161, `source_hash`:169, `request`:170, `reason`:230, `expected`:265, `result`:280, `output`:295, `allowed_task_ids`:296, `entry`:299, `current`:311, `output_hash`:329 |
| `backend/thesis/servicios/materializadores_pasos/consistencia.py` | `text_val`:17, `value`:55, `row`:164, `project_vars`:171, `vars_by_name`:172, `dim_name`:187, `ind_name`:195, `target_dim`:196 |
| `backend/thesis/servicios/materializadores_pasos/instrumentos.py` | `expected_scope`:29, `dims_by_name`:53, `inds_by_key`:57, `item`:63, `inst_item`:94 |
| `backend/thesis/servicios/materializadores_pasos/literatura.py` | `title`:12, `valid_sources`:38, `matched`:52, `field`:65, `evidence`:66, `excerpt`:67, `project_vars`:106, `var_key`:109 |
| `backend/thesis/servicios/materializadores_pasos/registro.py` | `code`:26, `query`:33, `profile`:36, `progress`:44 |
| `backend/thesis/servicios/tablas_investigacion.py` | `headers`:56, `rows`:57, `stream`:60, `reader`:61, `actual_headers`:62, `value`:62, `row`:65, `item`:76, `values_workbook`:79, `sheet_name`:82, `header_row`:87, `value_rows`:93, `formula_rows`:94, `value_row`:95, `formula_row`:95, `values`:96, `cell`:97, `name`:101, `columns`:117, `limit`:122, `kind`:145, `key`:166, `result`:189, `expected`:203, `total_rows`:256, `encoded`:268, `project`:289, `input_version`:296, `existing_identity`:301, `source_path`:308, `source_rows`:309, `result_hash`:313, `recipe`:317, `previous`:322, `latest`:328, `current_no`:329 |
| `backend/thesis/servicios/trabajos_byoa.py` | `job`:39, `message`:127, `safe_payload`:130, `tool_name`:132, `event`:143, `item`:145, `name`:168, `value`:168, `encoded`:170, `validated_output`:178, `output_hash`:185, `profile`:195, `error_code`:227, `safe_message`:228 |
| `backend/thesis/servicios/trabajos_documentales.py` | `ocr_progress`:19, `source_details`:21, `project`:39, `source`:45, `details`:51, `page_count`:52, `native_pages`:53, `completed_pages`:54, `missing_pages`:55, `requested`:56, `selected_pages`:58, `page`:62, `existing`:101, `job`:108, `progress`:127, `result`:184 |
| `backend/thesis/servicios/trabajos_ia.py` | `project`:72, `key`:76, `input_data`:80, `agent_connection`:83, `profile`:97, `active_wf`:104, `task`:120, `target_id`:133, `reason`:144, `existing`:153, `context_snapshot`:172, `prompt_text_used`:179, `output_schema_used`:184, `job`:188, `expected_status`:231, `llm_result`:273, `validated_output`:299, `output_sha256`:313, `current_job`:318, `job_id`:397, `failed_count`:413, `item`:432, `can_cancel_running_by_agent`:449 |
| `backend/thesis/servicios/validacion_recorrido.py` | `project`:13, `draft`:14, `tasks`:25, `task_ids`:26, `active_tasks`:27, `previously_active_protected`:40, `dependency_keys`:54, `source`:59, `target`:59 |
| `backend/thesis/servicios/vinculos_evidencia.py` | `project`:27, `claim_text`:28, `excerpt`:31, `digest`:34, `link`:42 |
| `backend/thesis/servicios/zotero.py` | `values`:28, `parsed_callback`:35, `local_callback`:36, `raw_key`:45, `connection`:65, `client_key`:70, `callback_url`:70, `pending`:98, `request_token_secret`:110, `api_key`:128, `zotero_user_id`:129, `response`:158, `payload`:192, `items`:195, `item`:196, `title`:200, `authors`:228, `name`:232, `part`:234, `match`:244, `project`:249, `provider_record_id`:270, `source`:272, `created`:272, `remote_status`:303, `response_status`:304 |
| `core/grounding/auditoria_cli.py` | `output_path`:97 |
| `core/grounding/extractor_pdf.py` | `line`:29, `text`:36, `first_pages`:55, `lines`:56, `full_text`:73, `name`:75, `match`:78, `start_pos`:80, `content`:81, `page_break`:83, `results`:98, `num_match`:102, `claim_clean`:113, `missing_numbers`:117, `exact_match`:119, `found_words`:123 |
| `core/grounding/verificador.py` | `pdf_path`:20, `full_text`:29, `full_text_lower`:30, `full_text_normalized`:58 |
| `mcp_server/demo/apoyos.py` | `User`:14, `advisor`:22, `advisor_token`:30, `project`:48, `pdf_path`:49, `digest`:54, `count`:55, `pages`:55, `source_id`:57, `media_root`:58, `dest_file`:61, `storage_key`:63, `source`:65, `page_no`:82, `page_text`:82, `offset`:83, `content`:84, `first_chunk`:97, `profile`:134 |
| `mcp_server/demo/datos_caso.py` | `excerpt_id`:6, `source_title`:7, `source_doi`:8, `page_count`:9 |
| `mcp_server/herramientas_proyecto.py` | `project`:51 |
| `mcp_server/prompts/catalogo.py` | `prompt_name`:18, `pid_text`:27, `step_code`:80 |
| `mcp_server/prompts/hidratacion.py` | `state`:33, `completed_steps`:36, `lines`:44, `row`:76, `ord_label`:77 |
| `mcp_server/test_ambito_local.py` | `advisor_email`:56, `advisor_token`:56, `proj_state`:70, `project_id`:71, `expected_version`:72, `source_info`:83, `preview_line`:90, `step_code`:101, `content_md`:102, `output_data`:102, `fake_output`:107, `step_result`:160, `start_cp`:186, `end_cp`:187, `res_final_state`:236, `final_state`:237 |
| `scripts/evaluar_multiformato.py` | `digest`:33, `details`:35, `status`:36, `page_count`:39, `pages`:39, `text`:44, `segments`:51, `metadata`:51, `item`:54, `files`:82, `path`:82 |
| `scripts/recuperacion_local.py` | `stream`:41, `path`:46, `part`:47, `root`:62, `result`:65, `key`:78, `target`:82, `value`:105, `count`:124, `rows`:129, `line`:134, `table`:135, `fields`:141, `query`:142, `label`:157, `digest`:173, `row`:175, `name`:176, `expected`:176, `out`:184, `destination`:210, `files`:217, `references`:218, `image`:219, `created`:259, `ready`:271, `current`:305, `changed`:307, `read_files`:335, `cursor`:337, `source`:345 |
| `scripts/verificar_proyecto.py` | `icon`:84, `code`:112, `out`:112, `passed`:113, `details`:114, `count_str`:152, `gi_text`:166, `large_files`:178, `path`:179, `path_str`:182, `size_bytes`:195, `relative_path`:196, `size_mb`:199, `md_file`:209, `count`:215, `temp_files`:220, `model_count`:244, `mig_files`:251, `steps_count`:258, `tools_count`:267, `prompts_count`:268, `docs_to_check`:278, `text`:280, `link`:282, `path_part`:285, `target`:290, `service_mocks`:355, `content`:357, `passed_tests`:386, `all_passed`:387 |

## Parámetros y funciones para revisión de firmas

Aquí figuran candidatos del inventario general que podrían estar expuestos por HTTP, MCP, CLI, `kwargs` o imports. **No renombrar automáticamente** `project_id`, `chapter_no`, `source_id`, `request`, `payload` ni otros nombres contractuales. Revisar cada símbolo en sus llamadas reales.

| Archivo | Funciones candidatas | Parámetros candidatos |
|---|---|---|
| `backend/thesis/entornos_agente/antigravity_cli.py` | `build_command`:23, `build_input`:35, `finalize_result`:41, `parse_event`:52 | `configured_path`:14, `schema_path`:24, `model`:24, `mcp_config_path`:38, `result`:41, `output_text`:41, `raw_line`:52, `stderr_text`:73 |
| `backend/thesis/entornos_agente/base.py` | `build_command`:21, `parse_event`:28, `build_input`:30, `finalize_result`:34 | `configured_path`:19, `schema_path`:22, `model`:22, `raw_line`:28, `mcp_config_path`:32, `result`:34, `output_text`:34, `stderr_text`:36 |
| `backend/thesis/entornos_agente/codex_cli.py` | `prepare_output_schema`:45, `build_command`:55, `build_input`:98, `parse_event`:104, `finalize_result`:130 | `value`:10, `configured_path`:40, `schema_path`:55, `model`:55, `mcp_config_path`:101, `raw_line`:104, `result`:130, `output_text`:130, `stderr_text`:140 |
| `backend/thesis/entornos_agente/opencode_cli.py` | `build_command`:25, `build_input`:32, `parse_event`:79, `finalize_result`:105 | `configured_path`:13, `schema_path`:25, `model`:25, `mcp_config_path`:37, `raw_line`:79, `result`:105, `output_text`:105, `stderr_text`:114 |
| `backend/thesis/entornos_agente/registro.py` | — | `runtime_code`:13 |
| `backend/thesis/api/rutas_apoyos.py` | — | `project_id`:30, `source_id`:45, `request`:52, `payload`:52, `invitation_id`:52 |
| `backend/thesis/api/rutas_capitulos.py` | — | `step_code`:28, `review_id`:91, `snapshot_id`:146, `request`:156, `project_id`:156, `payload`:156, `chapter_no`:156 |
| `backend/thesis/api/rutas_decisiones_generacion.py` | — | `request`:33, `project_id`:33, `job_id`:33, `payload`:33 |
| `backend/thesis/api/rutas_evidencia.py` | — | `link_id`:43, `limit`:61, `offset`:61, `source_id`:66, `job_id`:71, `payload`:76, `label`:82, `file`:82, `request`:93, `project_id`:93 |
| `backend/thesis/api/rutas_fuentes.py` | — | `label`:22, `pdf_text_mode`:23, `pdf_layout_pages`:23, `file`:33, `provider`:33, `execution_id`:34, `query`:39, `start`:39, `payload`:56, `page_no`:75, `request`:80, `project_id`:80, `limit`:80, `source_id`:80, `offset`:80 |
| `backend/thesis/api/rutas_generacion.py` | — | `task_id`:13, `job_id`:31, `request`:88, `project_id`:88, `payload`:88, `batch_id`:88 |
| `backend/thesis/api/rutas_integraciones.py` | — | `project_id`:47, `connection_id`:52, `request`:85, `payload`:85, `job_id`:85 |
| `backend/thesis/api/rutas_investigacion.py` | — | `name`:14, `idempotency_key`:29, `expected_version`:29, `file`:30, `sheet_name`:30, `payload`:82, `recipe_id`:91, `table_version_no`:91, `request`:106, `project_id`:106, `dataset_id`:106, `figure_id`:106 |
| `backend/thesis/api/rutas_recorridos.py` | — | `payload`:41, `request`:49, `project_id`:49, `task_id`:49, `workflow_version_no`:49 |
| `backend/thesis/api/rutas_resumen.py` | — | `offset`:18, `chapter_no`:47, `query`:75, `limit`:76, `payload`:103, `request`:117, `project_id`:117, `strategy_id`:117, `execution_id`:117 |
| `backend/thesis/integraciones/alicia.py` | — | `raw_authors`:35, `query`:100, `limit`:100 |
| `backend/thesis/integraciones/articulos_peruanos.py` | — | `query`:16, `limit`:16 |
| `backend/thesis/integraciones/disposicion_pdf.py` | — | `item`:110, `document`:123, `page_no`:123, `path`:186, `pages`:187, `max_document_pages`:189, `on_progress`:190, `event`:222 |
| `backend/thesis/integraciones/docx.py` | — | `code`:19, `part`:46, `paragraph`:46, `index`:46, `path`:116 |
| `backend/thesis/integraciones/grobid.py` | — | `pdf_path`:24, `content`:60 |
| `backend/thesis/integraciones/importacion_bibliografica.py` | — | `max_length`:18, `text`:203, `value`:219, `content`:243, `file_format`:243 |
| `backend/thesis/integraciones/llm/base.py` | `generate_structured`:53 | `message`:12, `code`:12, `output_schema`:56, `model_config`:57 |
| `backend/thesis/integraciones/llm/desarrollo.py` | `generate_structured`:35 | `default_response`:23, `provider_name`:26, `model_name`:27, `output_schema`:38, `model_config`:39 |
| `backend/thesis/integraciones/llm/fabrica.py` | — | `provider_name`:17 |
| `backend/thesis/integraciones/llm/gemini.py` | `generate_structured`:39 | `api_key`:27, `model`:27, `output_schema`:42, `model_config`:43 |
| `backend/thesis/integraciones/multiformato.py` | — | `package`:22, `expected_main`:29, `kind`:49, `text`:49, `metadata`:50, `path`:185, `extension`:185 |
| `backend/thesis/integraciones/ocr.py` | — | `output`:56, `pages`:56 |
| `backend/thesis/integraciones/openalex.py` | — | `query`:46, `limit`:46, `work`:66 |
| `backend/thesis/integraciones/pdf.py` | `redirect_request`:37 | `request`:37, `code`:37, `headers`:37, `destination`:42, `text`:73, `page_count`:73, `path`:83, `content_stream_order_pages`:85, `layout_preserving`:86, `layout`:106 |
| `backend/thesis/integraciones/semantic_scholar.py` | — | `query`:16, `limit`:16 |
| `backend/thesis/management/commands/issue_mcp_token.py` | `handle`:14 | — |
| `backend/thesis/management/commands/run_ai_worker.py` | `handle`:30 | — |
| `backend/thesis/management/commands/run_byoa_connector.py` | `handle`:82 | `runtime_code`:31, `project_id`:54, `repository_root`:54, `stream`:313, `output_queue`:313, `event_type`:318, `payload`:318, `job_id`:324, `error_code`:324, `message`:324 |
| `backend/thesis/management/commands/run_document_worker.py` | `handle`:21 | — |
| `backend/thesis/servicios/acceso.py` | — | `project_id`:5 |
| `backend/thesis/servicios/apariciones_citas.py` | — | `field`:17, `value`:24, `source`:29, `project`:40, `content_tree`:40 |
| `backend/thesis/servicios/artefactos_documentales.py` | — | `value`:18, `project`:22, `content_tree`:22, `snapshot`:61 |
| `backend/thesis/servicios/autenticacion_mcp.py` | — | `user`:11, `agent_connection`:11 |
| `backend/thesis/servicios/bibliografia.py` | — | `project_id`:24, `uploaded_file`:24, `provider`:24, `execution_id`:24 |
| `backend/thesis/servicios/busqueda.py` | `index_fuente_passages`:19 | `source_id`:19, `project_id`:61, `query`:61, `limit`:61, `source_ids`:61 |
| `backend/thesis/servicios/citas_ieee.py` | — | `number`:10, `project_id`:102, `chapter_no`:102 |
| `backend/thesis/servicios/conexiones_agente.py` | — | `connection`:23, `name`:38, `project_id`:68, `connection_id`:74, `request`:96 |
| `backend/thesis/servicios/consultas_capitulo.py` | — | `project_id`:51, `chapter_no`:51, `snapshot_id`:51 |
| `backend/thesis/servicios/contexto_trabajo_ia.py` | — | `project`:11, `workflow`:11, `task`:11, `profile`:57, `job`:57 |
| `backend/thesis/servicios/datos_investigacion.py` | `_validar_xlsx_package`:139 | `headers`:71, `raw_headers`:85, `path`:244, `folder`:254, `value`:284, `extension`:301, `dataset`:301, `temp`:301, `digest`:301, `size`:301, `filename`:301, `key`:301, `name`:327, `uploaded_file`:359, `expected_version`:359, `idempotency_key`:359, `sheet_name`:360, `include_path`:397 … (20 nombres distintos en el archivo) |
| `backend/thesis/servicios/decisiones_duplicado_fuente.py` | — | `value`:14, `field`:14, `row`:21, `is_current`:21, `source_id`:32, `other_source_id`:32, `idempotency_key`:33, `primary_source_id`:33, `project_id`:91 |
| `backend/thesis/servicios/decisiones_propuesta_ia.py` | `_accepted_propuesta_contenido_md`:21 | `task_id`:21, `output_data`:21, `job`:33, `expected_state_version`:105, `expected_document_version`:107, `project_id`:241, `job_id`:242, `decision_key`:243, `reason`:244 |
| `backend/thesis/servicios/descubrimiento.py` | — | `project_id`:8, `query`:8, `limit`:8 |
| `backend/thesis/servicios/descubrimiento_peru.py` | — | `item`:13, `project_id`:39, `query`:40, `limit`:43 |
| `backend/thesis/servicios/documentos_capitulo.py` | `block_id`:153, `flush_parrafo`:156 | `value`:33, `document`:125, `index`:153, `stable_key`:223, `content`:231, `rows`:281, `project_id`:297, `chapter_no`:297, `content_tree`:297, `expected_version`:298, `idempotency_key`:298, `citations`:299, `source`:300 |
| `backend/thesis/servicios/duplicados_fuentes.py` | — | `value`:9, `project`:32, `title`:32, `record_provider`:32, `provider_record_id`:33 |
| `backend/thesis/servicios/ejecucion_recorrido.py` | — | `workflow_version_no`:16, `project_id`:46, `task_id`:46, `input_data`:46, `output_data`:47, `idempotency_key`:47 |
| `backend/thesis/servicios/envio_capitulo.py` | — | `project_id`:12, `chapter_no`:12 |
| `backend/thesis/servicios/errores.py` | — | `code`:2, `message`:2 |
| `backend/thesis/servicios/esquemas_salida.py` | — | `depth`:31 |
| `backend/thesis/servicios/estrategias_busqueda.py` | — | `strategy`:88, `payload`:151, `expected_version`:151, `execution_date`:206, `reported_result_count`:207, `idempotency_key`:207, `execution`:241, `project_id`:255, `strategy_id`:255 |
| `backend/thesis/servicios/evidencia.py` | — | `entry`:41, `project_id`:58, `source_id`:58, `limit`:58 |
| `backend/thesis/servicios/evidencia_citas.py` | — | `value`:16, `review`:20, `project`:48, `excerpt_id`:66, `claim_start`:67, `claim_end`:67, `excerpt_start`:67, `excerpt_end`:67, `review_id`:125, `status`:125, `idempotency_key`:126, `expected_version`:126, `chapter_no`:175, `project_id`:175 |
| `backend/thesis/servicios/exploracion.py` | — | `project_id`:12, `search_provider`:12 |
| `backend/thesis/servicios/exportaciones.py` | — | `author`:124, `project`:144, `content`:162, `block`:178, `document`:292, `content_tree`:292, `citation_view`:292, `figure_width`:293, `project_id`:419, `chapter_no`:419 |
| `backend/thesis/servicios/figuras_investigacion.py` | — | `value`:33, `size`:46, `values`:61, `columns`:61, `name`:196, `accept_truncated_input`:197, `idempotency_key`:197, `expected_version`:197, `figure`:266, `recipe_id`:284, `table_version_no`:284, `project_id`:310, `dataset_id`:310, `figure_id`:310 |
| `backend/thesis/servicios/fuentes.py` | — | `path`:25, `value`:33, `key`:57, `progress`:67, `project`:112, `work`:112, `pdf_text_mode`:207, `pdf_layout_pages`:207, `label`:307, `uploaded_file`:307, `page_no`:615, `limit`:678, `source_id`:678, `project_id`:678, `offset`:678 |
| `backend/thesis/servicios/fuentes_descubrimiento.py` | — | `value`:23, `field`:23, `project`:96, `payload`:109, `execution_id`:175, `project_id`:175, `strategy_id`:175 |
| `backend/thesis/servicios/geografia.py` | — | `text`:23 |
| `backend/thesis/servicios/grobid.py` | — | `project_id`:66, `source_id`:66, `offset`:66, `limit`:66 |
| `backend/thesis/servicios/invitaciones_apoyo.py` | `_activo_accepted_invitacion`:223 | `text`:33, `invitation`:57, `task_id`:85, `task_instructions`:86, `source_ids`:87, `invite_token`:156, `source_id`:281, `response_text`:304, `source_excerpt_ids`:305, `idempotency_key`:305, `item`:343, `project_id`:355, `invitation_id`:355 |
| `backend/thesis/servicios/lotes_ia.py` | — | `value`:29, `jobs`:57, `batch`:78, `tasks`:116, `expected_state_version`:117, `workflow_version_no`:117, `idempotency_key`:117, `project_id`:228, `batch_id`:228 |
| `backend/thesis/servicios/manuscritos.py` | — | `include_text`:16, `label`:36, `uploaded_file`:36, `project_id`:136, `offset`:136, `limit`:136 |
| `backend/thesis/servicios/pasos.py` | — | `project_id`:38, `step_code`:38, `content_md`:38, `output_data`:38, `expected_version`:39, `idempotency_key`:39 |
| `backend/thesis/servicios/plantilla_recorrido.py` | — | `task_ids`:62, `tasks_data`:105, `workflow`:116, `project`:144, `user`:145, `status`:147 |
| `backend/thesis/servicios/proyectos.py` | — | `value`:10, `max_length`:10, `name`:18, `title`:18, `offset`:30, `limit`:30, `project_id`:126, `expected_version`:126 |
| `backend/thesis/servicios/recorridos.py` | — | `project`:36, `draft_payload`:79, `expected_version`:284, `change_summary`:331, `target_version_no`:331, `project_id`:437, `task_id`:437 |
| `backend/thesis/servicios/reemplazos_citas.py` | — | `value`:20, `project`:49, `replacement_source_id`:58, `idempotency_key`:112, `expected_document_version`:112, `reason`:112, `project_id`:190, `chapter_no`:190 |
| `backend/thesis/servicios/revisiones.py` | `_instantanea_anchor_texto`:56, `asesor_dashboard`:244 | `project`:47, `snapshot`:56, `block_id`:56, `segment_index`:56, `start_cp`:80, `end_cp`:80, `selected_text`:81, `anchor_block_id`:81, `anchor_segment_index`:82, `anchor_start_cp`:82, `anchor_end_cp`:82, `item`:135, `snapshot_id`:159, `project_id`:196, `chapter_no`:196, `reason`:196 |
| `backend/thesis/servicios/serializacion_capitulo.py` | `_instantanea_summary`:16, `_instantanea_detail`:28 | `snapshot`:28 |
| `backend/thesis/servicios/serializacion_fuentes.py` | — | `source`:8, `download_status`:8 |
| `backend/thesis/servicios/serializacion_recorrido.py` | — | `task`:7 |
| `backend/thesis/servicios/serializacion_trabajo_ia.py` | — | `job`:7 |
| `backend/thesis/servicios/sintesis_lotes.py` | — | `value`:78, `batch`:123, `requested_ids`:123, `job_ids`:150, `idempotency_key`:150, `project_id`:224, `batch_id`:224, `decision_key`:225, `reason`:225, `item`:254, `error_code`:254, `error_message`:254 |
| `backend/thesis/servicios/materializadores_pasos/consistencia.py` | — | `project`:9, `field_name`:9, `general_value`:9, `specific_values`:9 |
| `backend/thesis/servicios/materializadores_pasos/instrumentos.py` | — | `project`:39, `kind`:39, `name`:39 |
| `backend/thesis/servicios/materializadores_pasos/literatura.py` | `procesar_p20_references`:93 | `valid_sources`:9 |
| `backend/thesis/servicios/materializadores_pasos/registro.py` | — | `project`:48, `step_code`:48, `profile`:48 |
| `backend/thesis/servicios/tablas_investigacion.py` | — | `path`:55, `value`:185, `row`:195, `rows`:228, `headers`:252, `source_rows`:252, `name`:287, `idempotency_key`:288, `expected_version`:288, `recipe`:345, `dataset_version_no`:352, `project_id`:374, `dataset_id`:374, `recipe_id`:374 |
| `backend/thesis/servicios/trabajos_byoa.py` | `claim_siguiente_byoa_trabajo`:45, `agregar_byoa_event`:123 | `event_type`:123, `payload`:123, `output_data`:160, `connection`:225, `job_id`:225, `error_code`:225, `message`:225 |
| `backend/thesis/servicios/trabajos_documentales.py` | — | `source_id`:38, `kind`:38, `job_id`:112, `job`:120, `error_code`:120, `project_id`:136 |
| `backend/thesis/servicios/trabajos_ia.py` | — | `task_id`:62, `input_data`:63, `idempotency_key`:65, `expected_state_version`:66, `workflow_version_no`:67, `execution_mode`:68, `agent_connection_id`:69, `job`:219, `error_code`:219, `error_message`:219, `project_id`:442, `job_id`:442 |
| `backend/thesis/servicios/validacion_recorrido.py` | — | `project_id`:11 |
| `backend/thesis/servicios/vinculos_evidencia.py` | — | `link`:13, `excerpt_id`:24, `claim_text`:24, `start_char`:25, `end_char`:25, `matched_text`:25, `limit`:48, `project_id`:56, `link_id`:56 |
| `backend/thesis/servicios/zotero.py` | — | `request`:97, `path`:157, `connection`:174, `query`:178, `start`:178, `limit`:178, `headers`:218, `name`:218, `project_id`:248, `item_key`:248 |
| `core/grounding/extractor_pdf.py` | — | `pdf_path`:17, `start_page`:40, `end_page`:40, `section_names`:71, `claim`:110 |
| `core/grounding/verificador.py` | — | `filename`:19 |
| `mcp_server/demo/apoyos.py` | — | `pdf_filename`:36, `project_id`:111 |
| `mcp_server/demo/datos_caso.py` | — | `source_info`:4 |
| `mcp_server/herramientas_proyecto.py` | — | `name`:48, `title`:48, `page_no`:105, `offset`:135, `job_id`:145, `query`:150, `step_code`:155, `content_md`:155, `output_data`:155, `expected_version`:156, `idempotency_key`:156, `start_cp`:182, `end_cp`:182, `selected_text`:183, `chapter_no`:189, `reason`:189, `source_id`:204, `excerpt_id`:209 … (25 nombres distintos en el archivo) |
| `mcp_server/prompts/catalogo.py` | — | `step_code`:17, `project_id`:144 |
| `mcp_server/prompts/hidratacion.py` | — | `project_id`:8 |
| `mcp_server/server.py` | — | `step_code`:80 |
| `scripts/evaluar_multiformato.py` | — | `path`:32 |
| `scripts/recuperacion_local.py` | — | `root`:61, `source`:76, `destination`:76, `value`:91, `database`:110, `user`:110, `query`:117, `columns`:139, `files`:167, `path`:183, `content`:183 |
| `scripts/verificar_proyecto.py` | — | `test_name`:76, `passed`:76, `details`:76 |

## Modelos persistidos: nombres que no se cambian en esta pasada

El registro público está en `backend/thesis/models/__init__.py`. Las clases siguientes existen físicamente en los módulos de modelos; su traducción requeriría plan para migraciones, content types, relaciones y código dependiente. Se documentan para evitar confundir “queda inglés” con “pendiente seguro”.

| Archivo | Clases Django actuales (primera línea) |
|---|---|
| `backend/thesis/models/apoyos.py` | `ProjectSupportInvitation`:10, `SupportInvitationSource`:48, `SupportContribution`:60 |
| `backend/thesis/models/busquedas.py` | `SearchStrategy`:13, `SearchExecution`:55, `SearchExecutionSource`:78 |
| `backend/thesis/models/capitulos.py` | `StepProgress`:13, `Chapter`:44, `ChapterRevision`:103, `ChapterDocument`:151, `ChapterDocumentRevision`:170, `ReviewComment`:202, `ReviewEvent`:263, `ChapterSnapshot`:283 |
| `backend/thesis/models/citas.py` | `ChapterCitationOccurrence`:14, `CitationEvidenceReview`:52, `CitationReplacementProposal`:99, `CitationReplacementDecision`:133 |
| `backend/thesis/models/conexiones_agente.py` | `AgentConnection`:8 |
| `backend/thesis/models/cuentas.py` | `UserManager`:10 y `User`:35 (clases de autenticación heredadas de Django); `McpAccessToken`:53 |
| `backend/thesis/models/datos_investigacion.py` | `ResearchDataset`:12, `ResearchDatasetVersion`:32, `ResearchTableRecipe`:71, `ResearchTableRecipeVersion`:95, `ResearchFigure`:134, `ResearchFigureVersion`:156 |
| `backend/thesis/models/documentos.py` | `DocumentJob`:13, `ManuscriptDocument`:64, `ManuscriptCitation`:86 |
| `backend/thesis/models/duplicados_fuentes.py` | `SourceDuplicateDecision`:13 |
| `backend/thesis/models/fuentes.py` | `SourceDocument`:14, `SourceExcerpt`:109, `SourceSegment`:127, `SourcePassage`:158, `SourceGrobidAnalysis`:182, `SourceMetadataCheck`:198, `EvidenceLink`:214 |
| `backend/thesis/models/instrumentos.py` | `Instrument`:13, `InstrumentItem`:64, `InstrumentItemIndicator`:91 |
| `backend/thesis/models/integraciones.py` | `ZoteroConnection`:7 |
| `backend/thesis/models/investigacion.py` | `ResearchProfile`:9, `ConsistencyRow`:56, `ResearchVariable`:73, `ConsistencyRowVariable`:102, `VariableDimension`:117, `Indicator`:132 |
| `backend/thesis/models/lotes_ia.py` | `AIGenerationBatch`:8, `AIGenerationBatchItem`:39, `AIGenerationBatchSynthesis`:66 |
| `backend/thesis/models/proyectos.py` | `Project`:10, `ProjectParticipant`:30 |
| `backend/thesis/models/recorridos.py` | `ProjectWorkflow`:5, `WorkflowTask`:86, `WorkflowDependency`:166, `WorkflowPrompt`:227, `WorkflowTaskExecution`:276 |
| `backend/thesis/models/trabajos_ia.py` | `AIGenerationJob`:6 |

## Comentarios en inglés visibles en código de backend

| Archivo | Línea | Contenido a traducir sin cambiar lógica |
|---|---:|---|
| `backend/thesis/entornos_agente/codex_cli.py` | 84 | Comentario sobre herramientas de solo lectura. |
| `backend/thesis/servicios/recorridos.py` | 153, 160, 250 | Comentarios de concurrencia optimista y actualización de tareas/dependencias. |

## Pruebas y material histórico

- `backend/thesis/tests/` y `mcp_server/test_ambito_local.py` contienen funciones de prueba. El inventario general enumera las del directorio principal por archivo y línea. Conservar el prefijo `test_` de pytest; traducir solo el resto si no hay referencias por nombre.
- `backend/thesis/migrations/` conserva nombres históricos. No reescribir migraciones para cambiar idioma.
- `mcp_server/demo/` y los archivos de demostración se inspeccionan como apoyo; no se confunden con el servicio real.
- `backend/thesis/entornos_agente/` y `backend/thesis/integraciones/llm/` tienen nombres de carpetas ingleses usados en importaciones. Tratarlos como cambio de paquete, no como renombrado local.

## Orden para continuar y registrar decisiones

1. Empezar por los nombres locales de `services/` y `integrations/`. En cada archivo revisar alcance de la variable y conservar claves ORM/JSON. Marcar lo corregido o protegido en la tabla de resolución.
2. Revisar los materializadores y su registro como conjunto; el código P01–P32 se conserva. Después revisar clases propias de dominio y esquemas Pydantic, decidiendo si sus nombres son visibles para otros módulos o en JSON schema.
3. Revisar API, MCP, adaptadores y CLI por último. Si un nombre está publicado, documentar `CONSERVADO_POR_CONTRATO`; si se decide cambiarlo, planificar compatibilidad, imports y clientes.
4. Volver a inspeccionar declaraciones locales, clases, funciones y parámetros. No afirmar “traducción completa” si quedan candidatos sin clasificación. La ausencia de coincidencias léxicas tampoco demuestra exhaustividad.
5. **Por indicación del usuario, las pruebas y el arranque se hacen después de terminar la traducción.** Este documento se creó por inspección estática. Al entrar en esa fase posterior, ejecutar las puertas de verificación exigidas por `AGENTS.md` y revisar las migraciones sobre el entorno correcto.

## Registro de resolución

| Archivo y símbolo | Estado | Motivo o contrato | Cambio asociado |
|---|---|---|---|
| `services/materializadores_pasos/registro.py` · `ContextoEjecucionPaso` | TRADUCIDO | Campos internos renombrados a proyecto, perfil, codigo_paso y salida_validada; ORM conserva project y step_code | Referencias de materializadores actualizadas |
| `services/documentos_capitulo.py` · `volcar_parrafo`, `id_bloque` | TRADUCIDO | Helpers internos del materializador Markdown | Referencias internas actualizadas |
| `services/busqueda.py` · `indexar_pasajes_fuente`, `buscar_pasajes_fuente` | TRADUCIDO | Servicios internos; referencias backend, MCP y pruebas sincronizadas | Claves de respuesta preservadas |
| `models/` · nombres de modelos/campos | CONSERVADO_POR_CONTRATO | Persistencia y migraciones | — |
| `api/esquemas.py` · campos HTTP/OpenAPI | CONSERVADO_POR_CONTRATO | Clientes y serialización | — |

## Resolución de identificadores internos — 2026-11-04

En esta pasada se coordinaron los siguientes cambios entre declaraciones, implementaciones, llamadas y pruebas:

- Métodos internos BYOA: construir_comando, construir_entrada, analizar_evento, finalizar_resultado y preparar_esquema_salida.
- Interfaz y adaptadores internos de LLM y runtimes: nombres de clases y excepciones propios traducidos; acrónimos de proveedor y códigos de runtime conservados.
- Contexto de materialización: proyecto, perfil, codigo_paso y salida_validada.
- Variables de helpers de consistencia e instrumentos, más algunos mensajes de error visibles.
- Contratos ORM, esquemas HTTP/OpenAPI, claves JSON, códigos P01–P32, nombres impuestos por Django y nombres de herramientas MCP se conservaron.

Las clases de salida Pydantic y los esquemas de síntesis se mantienen porque sus nombres pueden aparecer en los esquemas enviados al agente. La clase de autenticación HTTP también se mantiene porque puede alimentar la documentación OpenAPI. heartbeat se conserva como término de protocolo del flujo BYOA.

La lista léxica anterior de 977 asignaciones es un inventario histórico de candidatos, no un estado actual ni una lista literal de 977 cambios pendientes. Sigue haciendo falta una auditoría final de símbolos y nombres de archivos; no se declara una traducción exhaustiva por un conteo de vocabulario.

## Límite de esta auditoría

El detector de variables usa un vocabulario de términos ingleses y posiciones del árbol sintáctico. Puede incluir falsos positivos y omitir abreviaturas, nombres dinámicos, cadenas, docstrings o comentarios. Por eso el inventario es una guía de seguimiento comprobable, **no una certificación automática de que todos los casos estén capturados**. No se cambió el código backend en esta pasada.

## Continuación prioritaria del backend — 2026-11-04

Se tradujeron nombres locales internos en 63 archivos de `backend/thesis/servicios/`, `backend/thesis/integraciones/` y `backend/thesis/entornos_agente/`. Se mantuvieron los campos ORM, claves JSON, parámetros HTTP, contratos MCP y firmas de bibliotecas externas. La comparación sintáctica entre la revisión anterior y la actual encontró únicamente renombres de identificadores.

La revisión de los fallos de la puerta integral encontró tres `lambda` cuyos parámetros seguían en inglés mientras sus cuerpos ya usaban el nombre traducido. Se alinearon en `apariciones_citas.py`, `citas_ieee.py` y `exportaciones.py`. Los siete casos registrados como fallidos —seis de apariciones/reemplazos de citas y uno de instantánea— pasaron después de la corrección: `7 passed` en 7.29 s. La prueba emitió una advertencia de obsolescencia en una dependencia de Google GenAI.

La ejecución integral anterior terminó con código 1 por siete fallos. Se alinearon los parámetros de tres `lambda` en `apariciones_citas.py`, `citas_ieee.py` y `exportaciones.py`; luego la puerta completa se repitió el 04/11/2026 en esta copia y terminó con 8/8 controles, 234 pruebas aprobadas y exit code 0 en 428.32 s. `migrate --check` se ejecutó contra `tesismcp_espanol` y no aplicó cambios. El frontend activo también pasó `pnpm run build` y `pnpm exec tsc --noEmit`. El registro de esta ejecución está en la conversación de trabajo; no se incluyó un log privado bajo `var/`.

Este avance cubre servicios, integraciones, runtimes, API, comandos seleccionados y MCP. La traducción interna del backend sigue incompleta y no se certifica como exhaustiva; quedan identificadores candidatos en distintos módulos. Por indicación del usuario, completar esa traducción queda aplazado y no bloquea usar esta copia como base del equipo. Para cambios futuros, conservar contratos externos y ejecutar la puerta integral después de cada bloque funcional.
