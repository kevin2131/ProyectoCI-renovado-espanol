# Inventario verificable de traducción pendiente

**Copia auditada:** `ProyectoCI-renovado-espanol` (ruta hermana de `ProyectoCI`).
**Inventario de base:** 2026-11-03; reauditoría estática parcial: 2026-11-04.
**Plan de trabajo y criterios de cierre:** [plan_traduccion_restante.md](./plan_traduccion_restante.md).

**Estado al 2026-11-03:** traducción **en curso**. Este inventario se levantó antes de la tanda actual; sus listas de candidatos son una línea base, no una descripción exacta del estado presente. Se tradujeron identificadores internos de frontend y backend, comentarios y documentación; falta reauditar los candidatos contra el checkout actual. No certifica funcionamiento ni cierre.

**Auditoría separada del frontend:** [inventario_traduccion_frontend.md](./inventario_traduccion_frontend.md). Incluye tipos, propiedades internas, dos rutas de editor, CSS y comentarios que la revisión general no cubría.

**Auditoría separada del backend:** [inventario_traduccion_backend.md](./inventario_traduccion_backend.md). Separa variables y funciones propias de modelos, esquemas, MCP y adaptadores protegidos.

**Resultado de esta auditoría léxica:** 103 archivos Python con declaraciones locales candidatas y 28 archivos del frontend activo con declaraciones candidatas. Son archivos detectados, no porcentajes de traducción ni un conteo de cambios seguros.

## Alcance y regla de decisión

- Frontend activo: `TesisMCP/src`. `TesisMCP_Frontend/` es referencia histórica y se audita aparte solo si se decide recuperarla.
- Backend activo: `backend/thesis/servicios`, `integrations`, `api`, `agent_runtimes`, `management`; también `core`, `mcp_server` y `scripts`.
- Se inspeccionaron declaraciones de TypeScript y el árbol sintáctico de Python. Se registran **candidatos**; antes de renombrar cada uno se comprueba su alcance y sus usos. Una coincidencia inglesa no basta para declararla traducible.
- Los nombres de campos JSON, modelos y columnas Django, migraciones, rutas HTTP, parámetros MCP publicados y contratos de bibliotecas o CLI se conservan hasta diseñar explícitamente una capa de compatibilidad. No traducirlos con reemplazos globales.
- Nombres técnicos y siglas como `PDF`, `DOI`, `OCR`, `MCP`, `IEEE`, `Zotero`, `hash`, `token` y `runtime` pueden permanecer.

## Ejemplos de nombres que deben conservarse o revisarse antes de tocar

- Conservar las claves de carga/descarga y persistencia, por ejemplo `project_id`, `source_id`, `group_id`, `content_tree`, `expected_version`, `chapter_no`, `page_no`, `state_version` y `idempotency_key`, cuando actúan como campos de API, ORM o esquema.
- Conservar métodos de librería como `bulk_create`, `save`, `get_or_create`, métodos de React, hooks y firmas impuestas por Django. Un nombre igual usado como **variable local** se evalúa por separado.
- `request`, `payload`, `project_id` y parámetros similares de rutas, MCP o comandos requieren revisión de firma y llamadas por nombre; no se consideran automáticamente traducibles.
- Las carpetas internas `servicios`, `integraciones`, `entornos_agente`, `materializadores_pasos`, `src/funcionalidades` y `src/aplicacion` ya se renombraron con sus importaciones. Los nombres de paquetes publicados o exigidos por Django/MCP permanecen estables.

## Pendientes confirmados a mano

| Área | Archivo | Símbolos observados | Líneas | Por qué son candidatos |
|---|---|---|---|---|
| Backend | `backend/thesis/servicios/fuentes.py` | `_sha256_archivo: source_file, chunk, digest` | 25–30 | Locales del cálculo del hash. |
| Backend | `backend/thesis/servicios/fuentes.py` | `source, created, project, work, root, destination, temp, pages` | 112–205 | Variables de registro e importación; separar claves ORM de variables. |
| Backend | `backend/thesis/servicios/documentos_capitulo.py` | `flush_parrafo, paragraph_lines, result, list_items` | 150–168 | Ayudantes y acumuladores internos del documento. |
| Backend | `backend/thesis/servicios/figuras_investigacion.py` | `project, key, source` | 198–210 | Variables locales; no modificar los nombres de campos del ORM. |
| Frontend | `TesisMCP/src/funcionalidades/editor/PantallaEditorCapitulos.tsx` | `Loaded, SaveCitation, PendingSave, AVAILABLE_CHAPTERS, sorted` | 15–29 | Tipos, constante y auxiliar propios; conservar claves de payload. |

## Inventario por archivo: backend y utilidades

Cada fila lista declaraciones locales detectadas dentro de funciones. La ubicación es la primera asignación observada. **Pendiente de revisión individual:** algunas variables pueden participar en introspección, cierres o firmas de llamadas. No cambiar argumentos publicados ni claves serializadas por este listado.

| Archivo | Variables internas candidatas (primera línea) |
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
| `scripts/construir_informe_ieee.py` | `value`:70, `source`:78, `parts`:80, `part`:81, `code`:86, `state_p`:110, `path`:215, `current`:231, `line`:236, `match`:250, `name`:257, `fields`:257, `lines`:264, `rows`:273, `field`:277, `keys`:277, `label`:283, `target`:288, `caption`:320, `selected_a`:339, `selected_b`:340, `cells`:363, `row`:363, `count`:365, `table`:366, `size`:371, `values`:395, `cell`:405, `active`:417, `style_name`:457, `title_ppr`:464, `title_border`:465, `in_index`:479, `section`:513, `title`:531, `entries`:536, `entry`:541, `depth`:552, `item`:596 |
| `scripts/construir_informe_reducido_docx.py` | `source`:93, `parts`:97, `part`:98, `code`:103, `out_png`:133, `dot_content`:134, `dot_file`:149, `state_png`:156, `opt_path`:187, `target_h`:193, `rows`:230, `cols_count`:233, `table`:234, `row`:239, `cell`:246, `text`:260, `s_name`:293, `size`:293, `lines`:306, `in_two_columns`:308, `in_code_block`:311, `code_lines`:312, `line`:316, `mermaid_text`:341, `c_line`:359, `img_match`:387, `rel_path`:389, `img_file`:390, `caption`:392, `tbl_rows`:408, `title`:482, `formatted_title`:500, `item_text`:539 |
| `scripts/evaluar_multiformato.py` | `digest`:33, `details`:35, `status`:36, `page_count`:39, `pages`:39, `text`:44, `segments`:51, `metadata`:51, `item`:54, `files`:82, `path`:82 |
| `scripts/generar_xml_drawio.py` | `model`:10, `root`:11, `cell_elem`:16, `tree`:34, `out_path`:36 |
| `scripts/generar_xml_drawio_puro.py` | `model`:10, `root`:11, `cell_elem`:16, `tree`:34, `out_path`:36 |
| `scripts/recuperacion_local.py` | `stream`:41, `path`:46, `part`:47, `root`:62, `result`:65, `key`:78, `target`:82, `value`:105, `count`:124, `rows`:129, `line`:134, `table`:135, `fields`:141, `query`:142, `label`:157, `digest`:173, `row`:175, `name`:176, `expected`:176, `out`:184, `destination`:210, `files`:217, `references`:218, `image`:219, `created`:259, `ready`:271, `current`:305, `changed`:307, `read_files`:335, `cursor`:337, `source`:345 |
| `scripts/reorganizar_diagramas_01_a_07.py` | `model`:18, `root`:21, `title`:135, `content`:135, `tree`:141 |
| `scripts/verificar_proyecto.py` | `icon`:84, `code`:112, `out`:112, `passed`:113, `details`:114, `count_str`:152, `gi_text`:166, `large_files`:178, `path`:179, `path_str`:182, `size_bytes`:195, `relative_path`:196, `size_mb`:199, `md_file`:209, `count`:215, `temp_files`:220, `model_count`:244, `mig_files`:251, `steps_count`:258, `tools_count`:267, `prompts_count`:268, `docs_to_check`:278, `text`:280, `link`:282, `path_part`:285, `target`:290, `service_mocks`:355, `content`:357, `passed_tests`:386, `all_passed`:387 |

## Nombres de funciones y parámetros para revisión de contrato

Estos candidatos requieren revisar **todos** los importadores, llamadas por nombre, decoradores y superficies públicas antes de modificarse. `project_id`, `chapter_no` y similares suelen ser parámetros del contrato HTTP/MCP o claves de serialización; conservarlos si son públicos.

| Archivo | Funciones candidatas | Parámetros candidatos (muestra por archivo) |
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
| `scripts/construir_informe_ieee.py` | — | `cell`:56, `value`:69, `source`:77, `size`:97, `selected`:224, `path`:306, `caption_text`:306, `height_limit_cm`:307, `number`:327, `mermaid_lines`:327, `rows`:362, `section`:433, `columns`:433, `output_path`:450 |
| `scripts/construir_informe_reducido_docx.py` | — | `cell`:61, `section`:74, `columns`:74, `source`:92, `size`:121, `img_path`:180, `caption_text`:180, `rows_raw`:226, `input_path`:283, `output_path`:283 |
| `scripts/evaluar_multiformato.py` | — | `path`:32 |
| `scripts/generar_xml_drawio.py` | — | `diagram_name`:7, `cells`:7 |
| `scripts/generar_xml_drawio_puro.py` | — | `diagram_name`:7, `cells`:7 |
| `scripts/recuperacion_local.py` | — | `root`:61, `source`:76, `destination`:76, `value`:91, `database`:110, `user`:110, `query`:117, `columns`:139, `files`:167, `path`:183, `content`:183 |
| `scripts/reorganizar_diagramas_01_a_07.py` | — | `out_path`:15 |
| `scripts/verificar_proyecto.py` | — | `test_name`:76, `passed`:76, `details`:76 |

## Inventario por archivo: frontend activo

Incluye variables, estados, funciones, tipos y parámetros con componentes léxicos ingleses. Las propiedades JSX, claves JSON y tipos de bibliotecas no se cambian sin verificar su contrato. Los nombres de componentes de la aplicación ya renombrados no aparecen aquí.

| Archivo | Candidatos detectados (tipo, primera línea) |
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

## Material histórico y pruebas

- Las migraciones existentes son registro histórico de la base de datos; no se renombran por estética.
- Los archivos `backend/thesis/tests/` incluyen funciones `test_...` y fixtures en inglés. Inventariarlos y renombrarlos solo después del código activo, actualizando imports/referencias si procede. No forman parte del contrato HTTP, pero sí de la trazabilidad de pruebas.
- `TesisMCP_Frontend/` es el prototipo histórico: no confundirlo con el frontend activo ni usar sus nombres para declarar cerrada la traducción.

## Nombres de pruebas con inglés pendientes de evaluar

`test_` debe mantenerse para pytest. El resto del nombre puede traducirse cuando no haya referencias por cadena; esta tabla recoge coincidencias inglesas visibles en funciones de prueba. No se modificaron las pruebas en esta auditoría.

| Archivo | Funciones detectadas (línea) |
|---|---|
| `backend/thesis/tests/test_acceso_web.py` | `test_project_list_requires_a_session`:29, `test_project_list_filters_membership_and_returns_role_per_project`:33, `test_project_list_is_empty_without_memberships`:73, `test_project_list_pagination_is_stable`:83, `test_project_list_rejects_invalid_pagination`:102, `test_real_web_session_login_create_and_logout_with_csrf`:121 |
| `backend/thesis/tests/test_adaptador_gemini.py` | `test_gemini_adapter_init_requires_api_key`:39, `test_gemini_adapter_init_requires_model`:47, `test_gemini_adapter_generate_structured_success_with_usage`:53, `test_gemini_adapter_generate_structured_without_usage_metadata`:85, `test_unknown_message_role_is_rejected_before_provider_call`:113, `test_factory_gemini_requires_api_key`:218, `test_gemini_job_flow_creates_pending_proposal_without_modifying_canonical_content`:242 |
| `backend/thesis/tests/test_apariciones_citas.py` | `test_citations_are_saved_with_revision_frozen_metadata_and_idempotency`:47, `test_citation_document_and_ieee_http_contract`:91, `test_citation_validation_rejects_nonparagraph_bad_offset_and_foreign_source`:120, `test_citation_occurrence_is_append_only_in_postgres`:148, `test_postgres_guard_rejects_cross_project_source_and_invalid_anchor`:165, `test_ieee_numbers_follow_first_occurrence_and_frozen_metadata`:192, `test_claim_evidence_is_separate_from_identity_and_advisor_review`:241, `test_citation_replacement_requires_acceptance_and_creates_new_revision`:286 |
| `backend/thesis/tests/test_busqueda_grobid.py` | `test_grobid_keeps_machine_metadata_separate`:49, `test_pgvector_search_keeps_physical_page_and_project_scope`:68, `test_tei_parser_rejects_non_tei`:87 |
| `backend/thesis/tests/test_conjuntos_datos_investigacion.py` | `test_csv_upload_versions_original_hash_schema_and_download`:54, `test_same_idempotency_key_and_content_returns_existing_version`:75, `test_csv_invalid_headers_or_shape_are_rejected_without_persisting`:88, `test_xlsx_requires_sheet_for_multi_sheet_and_reports_formula_caveat`:99, `test_dataset_write_permission_scope_and_stale_version`:142, `test_dataset_api_upload_list_versions_and_download`:154, `test_version_list_is_scoped_to_project`:189, `test_table_recipe_filters_sorts_projects_and_hashes_reproducible_output`:198, `test_table_recipe_versions_are_immutable_and_idempotent`:218, `test_table_recipe_rejects_free_code_unknown_fields_and_stale_expected_version`:240, `test_figure_rendering_versions_hashes_idempotency_and_truncation_confirmation`:267, `test_figure_rejects_non_numeric_y_and_unknown_fields`:305, `test_research_figure_api_create_list_metadata_and_preview`:320, `test_table_recipe_api_and_integrity_check_on_read`:374 |
| `backend/thesis/tests/test_decisiones_duplicados_fuentes.py` | `test_duplicate_decisions_append_history_without_merging_sources`:34, `test_duplicate_decision_requires_owner_and_matching_pair`:53, `test_duplicate_decision_http_contract_and_history`:75, `test_duplicate_decision_history_is_append_only_in_postgres`:101, `test_database_rejects_cross_project_duplicate_decision`:114 |
| `backend/thesis/tests/test_descubrimiento.py` | `test_semantic_scholar_search_requires_project_access`:31 |
| `backend/thesis/tests/test_descubrimiento_peru.py` | `test_locality_requires_complete_geographic_terms`:40, `test_alicia_normalization_is_metadata_only`:48, `test_alicia_does_not_invent_institution_or_merge_advisors_with_authors`:78, `test_search_peru_antecedents_classification_and_filters`:93, `test_search_reports_provider_outages`:176 |
| `backend/thesis/tests/test_ejecucion_flexible.py` | `test_progress_from_legacy_mode_is_not_reused_after_workflow_publication`:73, `test_configurable_mode_allows_independent_advancement_and_blocks_unmet_dependencies`:97, `test_submit_chapter_with_deactivated_optional_task`:162 |
| `backend/thesis/tests/test_entornos_agente.py` | `test_registry_exposes_antigravity_codex_and_opencode`:7, `test_codex_builds_scoped_headless_command_and_reads_structured_result`:13, `test_codex_parses_thread_and_tool_events`:37, `test_opencode_config_allows_only_tesismcp_mcp_tools_and_parses_json_events`:47 |
| `backend/thesis/tests/test_estrategias_busqueda.py` | `test_strategy_create_revise_history_and_stale_version_conflict`:49, `test_manual_execution_is_user_declared_idempotent_and_bound_to_exact_version`:76, `test_strategy_access_url_validation_and_immutable_history`:94, `test_search_strategy_http_contract_and_permissions`:116 |
| `backend/thesis/tests/test_flujo_academico.py` | `test_draft_export_contains_saved_revision_and_enforces_membership`:57, `test_approved_snapshot_export_is_frozen_and_requires_approved_snapshot`:79, `test_canonical_chapter_document_versioning_snapshot_and_export`:122, `test_p20_accepts_ieee_and_preserves_legacy_apa`:204, `test_full_chapter_review_with_immutable_revisions`:214, `test_legacy_ready_chapter_without_snapshot_keeps_revision_review_path`:290, `test_contract_and_idempotency`:316, `test_registry_and_quote_report_only_candidates`:334, `test_api_and_mcp_expose_new_workflow`:372 |
| `backend/thesis/tests/test_fuentes.py` | `test_extract_pages_uses_content_stream_order_only_for_selected_pages`:33, `test_extract_pages_uses_one_poppler_pass_for_a_digital_pdf`:52, `test_extract_pages_accepts_a_500_page_book_with_bounded_poppler_calls`:69, `test_openalex_retracted_work_is_kept_but_not_downloaded`:101, `test_import_preserves_physical_page_and_hash`:113, `test_pdf_extractor_uses_physical_page_count_from_audited_document`:159, `test_source_api_routes_use_session_and_project_access`:166, `test_upload_audited_pdf_and_reject_cross_project_access`:188, `test_upload_rejects_non_pdf`:279, `test_ocr_keeps_original_and_records_derived_evidence`:289, `test_ocr_rejects_missing_engine_without_changing_source`:323, `test_ocrmy_pdf_is_configured_to_skip_pages_that_already_have_text`:341, `test_ocr_fails_closed_when_requested_tesseract_language_is_missing`:366, `test_ocr_http_route_requires_owner_and_enqueues`:379 |
| `backend/thesis/tests/test_fuentes_descubrimiento.py` | `test_select_candidate_is_idempotent_unverified_and_reports_possible_duplicates`:43, `test_candidate_link_to_execution_is_project_scoped_and_append_only`:64, `test_database_rejects_cross_project_execution_source_link`:89, `test_candidate_rejects_invalid_provider_ids_and_non_https_urls`:114, `test_select_discovery_candidate_http_requires_owner`:125 |
| `backend/thesis/tests/test_fuentes_multiformato.py` | `test_office_upload_extracts_native_locators_and_indexes`:86, `test_xlsx_records_formula_and_cached_value_without_recalculation`:126, `test_multiformat_upload_rejects_unsupported_and_malformed_package`:140, `test_multiformat_source_and_segments_remain_project_scoped`:155, `test_passage_database_constraint_requires_exactly_one_source_locator`:171 |
| `backend/thesis/tests/test_generacion_ia.py` | `test_interrupted_ai_jobs_fail_without_automatic_retry`:133, `test_ai_worker_once_rejects_more_than_one_consumer`:155, `test_ai_worker_rejects_concurrency_outside_configured_range`:162, `test_p05_proposal_preview_and_acceptance_replace_canonical_document`:168, `test_ai_generation_p01_success_and_acceptance`:264, `test_ai_generation_usr_custom_task_success_and_reject`:340, `test_ai_generation_strict_validation_and_extra_fields`:421, `test_custom_json_schema_validates_nested_items_and_constraints`:444, `test_generation_is_queued_by_default_and_processed_by_worker`:462, `test_generation_fails_closed_without_configured_provider`:476, `test_ai_generation_blocks_unmet_dependencies_and_stale_context`:516, `test_ai_generation_permissions_and_cross_project_isolation`:542 |
| `backend/thesis/tests/test_importacion_bibliografica.py` | `test_parser_rejects_invalid_encoding_format_and_oversized_file`:53, `test_import_persists_provenance_and_reports_possible_duplicates`:61, `test_import_is_project_scoped_and_returns_cross_provider_duplicate_candidate`:83, `test_bibliography_and_peru_discovery_http_contracts`:102, `test_import_can_link_each_record_to_exact_manual_search_execution_idempotently`:127, `test_import_rejects_execution_from_another_project`:156, `test_bibliography_http_form_can_link_import_to_execution`:175 |
| `backend/thesis/tests/test_instantaneas_capitulo.py` | `test_legacy_sequential_chapter_snapshot_creation_and_integrity`:122, `test_configurable_graph_chapter_snapshot_with_custom_and_optional_tasks`:251, `test_idempotent_submit_in_ready_and_new_snapshot_after_changes`:364, `test_concurrent_submit_creates_one_snapshot_and_returns_same_identity`:438, `test_snapshot_api_listing_and_detail_with_permissions`:467, `test_snapshot_and_approved_export_freeze_table_and_figure_versions`:698 |
| `backend/thesis/tests/test_integracion_zotero.py` | `test_zotero_status_is_private_and_unconfigured_oauth_fails_closed`:19, `test_zotero_callback_url_requires_https_or_exact_localhost`:42, `test_zotero_api_key_is_encrypted_at_rest_and_metadata_helpers_are_conservative`:58, `test_zotero_library_and_import_require_project_member_and_connected_account`:78 |
| `backend/thesis/tests/test_invitaciones_apoyo.py` | `test_support_invitation_requires_acceptance_and_never_grants_project_membership`:64, `test_support_contribution_is_idempotent_scoped_and_survives_revocation`:101, `test_support_invitation_expiration_and_unshared_file_are_enforced`:152, `test_support_invitation_http_acceptance_workspace_and_contribution`:193 |
| `backend/thesis/tests/test_lotes_ia.py` | `test_batch_creation_http_and_same_key_idempotency`:81, `test_batch_rejects_duplicates_limit_internal_dependencies_and_non_owner`:127, `test_batch_cancel_and_aggregate_mixed_statuses`:160, `test_batch_and_item_rows_are_append_only_in_postgresql`:201, `test_batch_rejects_synchronous_provider_mode_without_persisting`:237, `test_batch_synthesis_snapshots_sources_generates_report_and_never_writes_manuscript`:272, `test_batch_synthesis_rejects_unselected_task_references_and_preserves_snapshot`:359 |
| `backend/thesis/tests/test_manuscritos.py` | `test_docx_fields_and_conversion_are_kept_separate`:53, `test_docx_api_and_invalid_archive`:84 |
| `backend/thesis/tests/test_modelos_recorridos.py` | `test_create_workflow_models_and_profile_integration`:18 |
| `backend/thesis/tests/test_primer_tramo.py` | `test_project_isolation_and_version_conflict`:25, `test_exploration_marks_metadata_and_handles_missing_idea`:39, `test_mcp_token_is_bound_to_user_and_revocable`:56, `test_api_requires_session_and_csrf`:95, `test_mcp_uses_token_identity_and_shared_services`:117 |
| `backend/thesis/tests/test_prompts_mcp.py` | `test_list_prompts_contains_all_32_steps_and_roles`:13, `test_project_prompt_requires_authenticated_actor`:44, `test_get_prompt_without_project_id`:55, `test_get_prompt_with_hydrated_project`:75 |
| `backend/thesis/tests/test_recuperacion_local.py` | `test_copy_rejects_traversal`:64, `test_valid_bundle_and_private_copy`:70, `test_postgres_array_cast_roundtrip_without_weakening_constraints`:77 |
| `backend/thesis/tests/test_servicio_recorridos.py` | `test_get_workflow_state_initializes_and_enforces_permissions`:32, `test_draft_workflow_concurrency_and_diff`:54, `test_validate_and_publish_workflow_and_reject_cycles`:118, `test_restore_workflow_version_creates_new_version`:163, `test_custom_tasks_are_versioned_executable_and_check_required_fields`:183 |
| `backend/thesis/tests/test_trabajos_documentales.py` | `test_enqueue_is_idempotent_and_project_scoped`:31, `test_http_enqueues_without_running_heavy_work`:43, `test_worker_saves_result_and_failure`:57 |

## Reglas para continuar sin repetir la auditoría

1. Partir de este archivo y del checkout real; registrar cada símbolo corregido o descartado con motivo. No usar porcentajes de traducción calculados por simple conteo de palabras.
2. Prioridad: a) símbolos propios evidentes del frontend; b) variables locales de servicios e integraciones; c) funciones propias entre módulos; d) scripts, pruebas y documentación. Hacer renombrados por símbolo o por árbol sintáctico; no reemplazar texto global.
3. Para cada cambio comprobar importadores, cierres, nombres usados como `kwargs`, `getattr`, cadenas de configuración, serializadores y campos ORM. Conservar literalmente el contrato externo o introducir un adaptador explícito.
4. **El usuario pidió posponer pruebas y arranque hasta terminar la traducción.** Este inventario se hizo con inspección estática; no se ejecutó la puerta integral. Cuando el usuario autorice esa fase, ejecutar la verificación del proyecto y revisar los fallos reales.
5. Solo declarar “traducción completa” tras una auditoría final de símbolos propios, resolver todos los candidatos de este inventario y documentar cada excepción contractual. Si la auditoría vuelve a encontrar candidatos, mantener el estado “incompleto”.

## Límite de este inventario

El detector usa un vocabulario explícito de términos ingleses y ubicaciones sintácticas. Puede omitir abreviaturas, nombres mixtos nuevos, comentarios y cadenas visibles; también puede incluir falsos positivos. Es un mapa reproducible del estado actual, **no una garantía de exhaustividad automática**. La revisión manual y la verificación funcional posteriores son necesarias.


## Estado de los candidatos revisado — 2026-11-04

La lista de este archivo fue levantada antes de varias traducciones coordinadas. Ya se resolvieron en el código actual, entre otros, los métodos y clases internos de los adaptadores LLM/BYOA, los campos del contexto de materialización, el componente de Zotero, varios nombres locales del frontend y las clases dinámicas de estados. El registro actualizado está en los inventarios separados de frontend y backend.

No se debe interpretar una fila antigua como pendiente sin confirmar primero si la declaración aún existe. Se mantienen protegidos los nombres que forman contratos HTTP/MCP/ORM, los formatos serializados, las interfaces de frameworks y los esquemas enviados al agente. Los nombres de módulos/paquetes y las funciones de pruebas requieren una pasada específica antes de decidir cambios, porque afectan importaciones, descubrimiento de Django/pytest y herramientas.
