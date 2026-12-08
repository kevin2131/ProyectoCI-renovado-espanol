export type UsuarioSesion = {
  id: string
  email: string
  display_name: string
}

export type RespuestaSesion = {
  authenticated: boolean
  user: UsuarioSesion | null
  csrf_token: string
}

export type PermisosProyecto = {
  can_read_project: boolean
  can_edit_document: boolean
  can_manage_workflow: boolean
  can_review_chapters: boolean
}

export type ResumenProyecto = {
  project_id: string
  name: string
  title: string
  status: "ACTIVE"
  role: "OWNER" | "ADVISOR"
  permissions: PermisosProyecto
}

export type PaginaProyectos = {
  projects: ResumenProyecto[]
  offset: number
  limit: number
  has_more: boolean
}

export type EstadoProyecto = {
  project_id: string
  name: string
  title: string
  status: "ACTIVE" | "ARCHIVED"
  advisor_email?: string | null
  direct_upload_enabled?: boolean
  idea_provisional: string
  state_version: number
}

export type EstadoCapitulo = {
  chapter_no: number
  status: "DRAFT" | "READY" | "CHANGES_REQUESTED" | "APPROVED"
  latest_revision: { id: string; revision_no: number } | null
  approved_revision_id: string | null
  approved_snapshot_id: string | null
  submitted_snapshot_id: string | null
  steps: Array<{ step_code: string; status: string; output_json: Record<string, unknown> }>
  pending_submission_tasks: Array<{ task_id: string; title: string }> | null
}

export type RangoEstiloTexto = {
  start: number
  end: number
  font_family?: string
  font_size_pt?: number
  item_index?: number
}
export type BloqueTextoCapitulo =
  | { type: "heading"; id: string; level: number; text: string; text_styles?: RangoEstiloTexto[] }
  | { type: "paragraph" | "blockquote" | "code_block"; id: string; text: string; text_styles?: RangoEstiloTexto[] }
  | { type: "bullet_list" | "ordered_list"; id: string; items: string[]; text_styles?: RangoEstiloTexto[] }
export type BloqueArtefactoCapitulo =
  | { type: "data_table"; id: string; table_version_id: string; result_sha256: string; caption: string }
  | { type: "figure"; id: string; figure_version_id: string; output_sha256: string; caption: string }
export type BloqueCapitulo = BloqueTextoCapitulo | BloqueArtefactoCapitulo
export type ArbolContenidoCapitulo = { schema_version: 1 | 2 | 3; blocks: BloqueCapitulo[] }
export type CitaCapitulo = {
  group_id: string
  block_id: string
  position: number
  sources: Array<{
    source_id: string
    locator: string
    source_order?: number
    reference?: Record<string, unknown>
    reference_sha256?: string
  }>
}
export type DocumentoCapitulo = {
  chapter_no: number
  document_version: number
  revision_id: string | null
  revision_no: number | null
  schema_version: 1 | 2 | 3
  content_tree: ArbolContenidoCapitulo
  content_md: string
  content_sha256: string
  citation_manifest_sha256?: string
  citations?: CitaCapitulo[]
  state_version: number | null
  source?: string | null
  is_legacy_projection: boolean
  is_stale: boolean
  has_legacy_punto_cero?: boolean
  removed_blocks?: number
  idempotent?: boolean
  current_document_version?: number
  is_current?: boolean
}

export type PromptTareaRecorrido = {
  prompt_text: string
  prompt_version: number
  provenance: string
  parameters_schema: Record<string, unknown>
}

export type TareaRecorrido = {
  task_id: string
  legacy_step_code: string
  title: string
  description: string
  chapter_no: number | null
  order_index: number
  is_active: boolean
  is_optional: boolean
  is_protected: boolean
  contract_name: string
  branch_condition: string
  prompt: PromptTareaRecorrido | null
}

export type DependenciaRecorrido = {
  source: string
  target: string
  type: string
  field: string
  blocking: boolean
  reason: string
}

export type VersionRecorrido = {
  workflow_id: number
  version_no: number
  status: "DRAFT" | "PUBLISHED" | "RETIRED"
  base_template_version: string
  change_summary: string
  content_sha256: string
  lock_version: number
  created_at: string
  tasks: TareaRecorrido[]
  dependencies: DependenciaRecorrido[]
}

export type ElementoHistorialRecorrido = {
  version_no: number
  status: "DRAFT" | "PUBLISHED" | "RETIRED"
  change_summary: string
  content_sha256: string
  created_at: string
}

export type EstadoRecorrido = {
  project_id: string
  published: VersionRecorrido | null
  draft: VersionRecorrido | null
  history: ElementoHistorialRecorrido[]
}

export type EntradaActualizacionTareaRecorrido = {
  task_id: string
  title?: string
  description?: string
  chapter_no?: number | null
  order_index?: number
  is_active?: boolean
  is_optional?: boolean
  prompt_text?: string
  output_schema?: Record<string, unknown> | null
}

export type EntradaBorradorRecorrido = {
  tasks?: EntradaActualizacionTareaRecorrido[]
  dependencies?: DependenciaRecorrido[] | null
  expected_version: number
}

export type ResultadoValidacionRecorrido = {
  valid: boolean
  errors: string[]
  warnings: string[]
}

export type EntradaPublicacionRecorrido = {
  change_summary: string
  expected_version: number
}

export type EntradaRestauracionRecorrido = {
  target_version_no: number
  change_summary: string
}

export type PromptVigente = {
  task_id: string
  title: string
  workflow_version_no: number
  is_protected: boolean
  is_optional: boolean
  is_active: boolean
  prompt_text: string
  prompt_version: number
  provenance: string
  parameters_schema: Record<string, unknown>
}

export type EntradaEjecucionTareaRecorrido = {
  input_data?: Record<string, unknown>
  output_data: Record<string, unknown>
  idempotency_key: string
}

export type EjecucionTareaRecorrido = {
  execution_id: number
  revision_no: number
  input_data: Record<string, unknown>
  output_data: Record<string, unknown>
  prompt_text_used: string
  prompt_version_used: number
  output_sha256: string
  created_at: string
}

export type EjecucionesTareasPersonalizadas = {
  task_id: string
  workflow_version_no: number
  executions: EjecucionTareaRecorrido[]
}

export type CargaGuardarPaso = {
  content_md: string
  output_data: Record<string, unknown>
  expected_version: number
  idempotency_key: string
}

export type FichaBibliograficaConfirmada = {
  confirmed: boolean
  title: string
  authors: string[]
  publication_year: number | null
  doi: string
  publication_venue: string
  landing_page_url: string
  abstract: string
  confirmation_origin: "MANUAL" | "PDF_EXTRACT" | "EXTERNAL_LOOKUP" | string
  lookup_id: number | null
  note: string
  input_sha256: string
  confirmed_by_id: number
  confirmed_at: string
}

export type DocumentoFuente = {
  source_id: string
  project_id: string
  kind: "UPLOAD" | "EXTERNAL"
  record_provider: string
  provider_record_id: string
  imported_file_sha256?: string | null
  title: string | null
  abstract: string | null
  publication_venue: string | null
  display_label: string
  original_filename: string | null
  metadata_origin: string
  title_verified_against_cover: boolean
  authors: string[] | null
  publication_year: number | null
  doi: string | null
  record_url: string
  landing_page_url: string
  pdf_url: string
  openalex_retracted: boolean | null
  verification_status: "PENDING_EXTRACTION" | "TEXT_CHECKED" | "OCR_REQUIRED" | "REJECTED" | "METADATA_CHECKED" | "UNVERIFIED_METADATA"
  physical_page_count: number | null
  ocr_page_limit: number
  pdf_layout_page_limit: number
  pdf_layout_available: boolean
  text_extraction_method: string | null
  extraction_state: string
  extraction_details: Record<string, unknown> & {
    blank_pages?: number[]
    scanned_pages_with_minimal_text?: number[]
    pages_requiring_ocr?: number[]
  }
  ocr_quality?: string
  ocr_low_confidence_pages?: number[]
  cover_metadata_missing?: string[]
  ocr_derived_sha256?: string | null
  full_text_extracted: boolean
  bibliography_confirmed?: boolean
  confirmed_bibliography?: FichaBibliograficaConfirmada | null
  has_original_pdf?: boolean
  verification_level: string
  cover_metadata_verified: boolean
  scientific_claims_verified: boolean
  excerpt_count: number
  segment_count: number
  download_status?: string
}

export type ExtractoFuente = {
  excerpt_id: number
  physical_page: number
  text: string
  text_sha256: string
}

export type SegmentoFuente = {
  segment_id: number
  sequence_no: number
  kind: string
  locator: Record<string, unknown>
  heading?: string
  text: string
  text_sha256: string
  extraction_method: string
  extraction_version: string
  metadata: Record<string, unknown>
}

export type TrabajoDocumento = {
  job_id: string
  project_id: string
  source_id: string | null
  manuscript_id?: string | null
  kind: string
  status: "QUEUED" | "RUNNING" | "SUCCEEDED" | "FAILED" | "CANCELLED"
  attempts: number
  created_at: string
  started_at: string | null
  finished_at: string | null
  result: Record<string, unknown> | null
  error_code: string | null
  error_message: string | null
  progress?: {
    stage?: string
    requested_pages?: number[]
    requested_count?: number
    completed_count?: number
    total_count?: number
    remaining_count?: number
    table_count?: number
    current_page?: number
    structure_completed_count?: number
    structure_total_count?: number
    page_limit?: number
    engine?: string
    structure_mode?: string
    failed_pages?: number[]
    empty_pages?: number[]
    requires_visual_review?: boolean
    error_code?: string
    error_message?: string
    error_type?: string
  } | null
}

export type DocumentoManuscrito = {
  manuscript_id: string
  project_id: string
  label: string
  sha256: string
  format: "DOCX"
  citation_count: number
  processing_status: "QUEUED" | "READY" | "FAILED"
  citation_verification: "FIELDS_ONLY_UNVERIFIED"
  created_at: string
  markdown?: string
  citations?: Array<{
    kind: string
    part_name: string
    paragraph_index: number
    display_text: string
    field_code: string
    citation_items: unknown[]
    verified_against_source: false
  }>
  job?: TrabajoDocumento
}

export type AnalisisGrobid = {
  source_id: string
  input_sha256: string
  tei_sha256: string
  extracted_title: string
  extracted_authors: string[]
  reference_count: number
  reference_offset: number
  references: Array<Record<string, unknown>>
  verification_level: "MACHINE_EXTRACTED_UNVERIFIED"
  cover_metadata_verified: false
  references_verified: false
  analysis_status?: string
}

export type AnalisisBibliografico = {
  source_id: string
  engine: string
  engine_version: string
  input_sha256: string
  output_sha256: string
  extracted_title: string
  extracted_authors: string[]
  metadata_origin: string
  analysis_details: {
    physical_page_count?: number
    section_found?: boolean
    section_start_page?: number | null
    extracted_text_sha256?: string
    extracted_excerpt_manifest_sha256?: string
    extracted_excerpt_count?: number
    warnings?: string[]
  }
  reference_count: number
  reference_offset: number
  references: Array<{
    reference_id: string
    physical_page: number
    physical_pages: number[]
    raw_text: string
    context_before?: string
    context_after?: string
    boundary_confidence?: "HEURISTIC"
    title: string
    authors: string[]
    year?: string | null
    doi?: string | null
    verified_against_original: false
    registry_match: Record<string, unknown>
  }>
  api_requests: Array<Record<string, unknown>>
  verification_level: "MACHINE_EXTRACTED_UNVERIFIED"
  cover_metadata_verified: false
  references_verified: false
  analysis_status?: string
}

export type RevisionBibliografica = {
  review_id: string
  reference_id: string | null
  excerpt_id: number | null
  excerpt_sha256: string | null
  physical_page: number
  physical_pages: number[]
  start_char: number | null
  end_char: number | null
  input_sha256: string
  output_sha256: string
  original_text: string
  reviewed_text: string
  decision: "SELECTED" | "CORRECTED"
  verification_level: "HUMAN_TEXT_REVIEW_UNVERIFIED"
  created_at: string
  idempotent_replay?: boolean
}

export type CandidatoCotejoBibliografico = {
  candidate_id: string
  doi: string
  title: string
  authors: string[]
  year: number | null
  publication_venue: string
  url: string
  type: string
  differences: Array<{
    field: "title" | "authors" | "year" | "doi"
    status: "MISSING_FROM_EXTRACTED_REFERENCE" | "MISSING_FROM_CROSSREF" | "SAME_LITERAL_VALUE" | "DIFFERENT_LITERAL_VALUE"
    extracted_value: string | string[] | null
    crossref_value: string | string[] | number | null
  }>
  verified: false
  verification_level: "CROSSREF_CANDIDATE_UNVERIFIED" | "DATACITE_CANDIDATE_UNVERIFIED" | string
}

export type DecisionCotejoBibliografico = {
  decision_id: string
  lookup_id: string
  decision: "ACCEPT_CANDIDATE" | "REJECT_CANDIDATES" | "CORRECT_METADATA"
  candidate_id: string | null
  corrected_metadata: Record<string, unknown>
  note: string
  actor_id: number
  request_sha256: string
  verification_level: "HUMAN_DECISION_UNVERIFIED"
  created_at: string
  idempotent_replay?: boolean
}

export type CotejoBibliografico = {
  lookup_id: string
  review_id: string
  analysis_input_sha256: string
  analysis_output_sha256: string
  provider: "CROSSREF" | "DATACITE" | string
  query_kind: "exact_doi" | "bibliographic_reference_text"
  query_sha256: string
  query_characters: number
  sent_pdf: false
  status: "PENDING" | "COMPLETED" | "NO_MATCH" | "NOT_FOUND" | "UNAVAILABLE" | "FAILED" | "SUPERSEDED"
  error_code: string | null
  candidates: CandidatoCotejoBibliografico[]
  decisions: DecisionCotejoBibliografico[]
  verification_level: "EXTERNAL_METADATA_CANDIDATES_UNVERIFIED"
  verified: false
  idempotent_replay: boolean
  coalesced?: boolean
  requested_at: string
  completed_at: string | null
}

export type ItemReferenciaBibliograficaIA = {
  raw_text: string
  title: string
  authors: string[]
  year: string | null
  doi: string | null
  publication_venue: string
  physical_page: number
  verified: false
  verification_level: "AI_ASSISTED_CANDIDATE_UNVERIFIED" | string
}

export type RespuestaAsistenciaBibliografiaIA = {
  source_id: string
  input_sha256: string
  output_sha256: string
  reference_id: string | null
  mode: "SINGLE_REFERENCE" | "PAGE_BATCH"
  pages_analyzed: number[]
  provider: string
  model: string
  usage: Record<string, unknown>
  verification_level: "AI_ASSISTED_CANDIDATE_UNVERIFIED" | string
  verified: false
  items: ItemReferenciaBibliograficaIA[]
}

export type ElementoPasaje = {
  source_id: string
  source_title: string
  passage_id: number
  excerpt_id?: number | null
  segment_id?: number | null
  physical_page?: number | null
  locator: Record<string, unknown>
  locator_kind: string
  start_char: number
  text: string
  text_sha256: string
  cosine_distance: number
  embedding_model: string
  supports_claim_verified: boolean
}

export type VinculoEvidencia = {
  evidence_link_id: number
  project_id: string
  revision_id: number | null
  source_id: string
  source_title: string
  physical_page: number
  excerpt_id: number
  passage_id: number | null
  claim_text: string
  matched_text: string
  start_char: number
  end_char: number
  excerpt_sha256: string
  source_sha256: string | null
  extraction_sha256: string | null
  passage_sha256: string | null
  creation_channel: "WEB" | "MCP"
  agent_connection_id: string | null
  status: "CANDIDATE" | "CONFIRMED" | "REJECTED"
  created_by_id?: number | null
  reviewed_by_id: number | null
  review_note: string
  created_at?: string
  reviewed_at?: string | null
  automatically_verified: false
  idempotent_replay: boolean
}

export type ResultadoBusquedaPasajes = {
  query: string
  search_status: string
  results: ElementoPasaje[]
}

export type CandidatoDescubrimiento = {
  provider: string
  provider_record_id: string
  title: string
  authors: string[]
  publication_year: number | null
  doi: string | null
  abstract: string
  publication_venue: string
  record_url: string
  pdf_url: string
  search_execution_id?: string | null
}

export type EstrategiaBusqueda = {
  strategy_id: string
  series_id: string
  version_no: number
  supersedes_strategy_id: string | null
  provider: string
  title: string
  topic: string
  query_text: string
  search_equation: string
  concepts: string[]
  filters: Record<string, unknown>
  search_url: string
  content_sha256: string
  created_by_id: number
  created_at: string
}

export type EjecucionBusqueda = {
  execution_id: string
  strategy_id: string
  strategy_version_no: number
  execution_mode: "MANUAL_USER_DECLARED"
  execution_date: string
  recorded_at: string
  executed_by_id: number
  reported_result_count: number | null
  notes: string
}

export type EstadoConexionZotero = {
  provider: "ZOTERO"
  connected: boolean
  oauth_configured?: boolean
  zotero_user_id: string | null
  granted_scopes: string[]
  connected_at: string | null
}

export type ProyectoPanelAsesor = {
  project_id: string
  project_name: string
  chapters: Array<{ chapter_no: number; status: string }>
}

export type ResumenInstantaneaCapitulo = {
  snapshot_id: string
  snapshot_no: number
  chapter_no: number
  status: string
  content_sha256: string
  manifest_sha256: string
  created_at: string
}

export type DetalleInstantaneaCapitulo = {
  snapshot_id: string
  snapshot_no: number
  chapter_no: number
  status: string
  content_md: string
  content_sha256: string
  manifest_sha256: string
  created_at: string
  sections_manifest?: Record<string, unknown>[]
  evidence_links?: Record<string, unknown>[]
}

/**
 * Contrato real del backend para instantáneas (backend/thesis/servicios/serializacion_capitulo.py,
 * _instantanea_summary y _instantanea_detail). Los tipos sin sufijo «Api» conservan el contrato del
 * módulo de demostración (src/funcionalidades/) y no se tocan en R6.
 */
export type ResumenInstantaneaCapituloAPI = {
  id: string
  snapshot_no: number
  format_version: number
  document_revision_no?: number | null
  payload_sha256: string
  state_version: number
  workflow_version_no: number | null
  document_revision_id: string | null
  created_at: string
}

export type DetalleInstantaneaCapituloAPI = {
  id: string
  chapter_no: number
  snapshot_no: number
  format_version: number
  project_title: string
  state_version: number
  workflow_version_no: number | null
  document_revision_id: string | null
  content_tree: ArbolContenidoCapitulo | null
  citations: Record<string, unknown>[]
  content_md: string
  sections_manifest: Record<string, unknown>[] | null
  document_artifacts_manifest: Record<string, unknown>[] | null
  quality_report?: InformeCalidadCapitulo
  payload_sha256: string
  created_by_id: number | null
  created_at: string
}

export type HallazgoCalidadCapitulo = {
  code: string
  severity: "BLOCK" | "WARNING"
  message: string
  occurrence_id: string | null
  source_id: string | null
  physical_page: number | null
  passage: string | null
}

export type InformeCalidadCapitulo = {
  document_revision_id: string | null
  input_sha256: string
  ai_status: string
  ai_provider: string | null
  ai_model: string | null
  ai_assessment_id: string | null
  findings: HallazgoCalidadCapitulo[]
  blocking: boolean
}

export type ComentarioRevision = {
  comment_id: number
  snapshot_id: string | null
  snapshot_no?: number | null
  start_cp: number
  end_cp: number
  anchor_block_id?: string | null
  anchor_segment_index?: number | null
  anchor_start_cp?: number | null
  anchor_end_cp?: number | null
  selected_text: string
  body: string
  status: "OPEN" | "RESOLVED"
  author: string
  created_at: string
  resolved_at?: string | null
}

export type InvitacionApoyo = {
  invitation_id: string
  project_id: string
  workflow_version_no: number
  invited_email: string
  task_id: string
  task_title: string
  task_instructions: string
  invited_by_id: number | string
  accepted_by_id: number | string | null
  resource_count: number
  status: "PENDING" | "ACCEPTED" | "REVOKED" | "EXPIRED"
  expires_at: string
  created_at: string
  accepted_at?: string | null
  revoked_at?: string | null
  invite_token_once?: string
}

export type EspacioApoyo = {
  invitation_id: string
  project_id: string
  task_id: string
  task_title: string
  task_description: string
  task_instructions: string
  workflow_version_no: number
  expires_at: string
  resources: Array<{
    source_id: string
    title: string
    record_provider: string
    publication_year: number | null
    doi: string | null
    verification_status: string
    sha256: string
    page_count: number | null
    download_available: boolean
    excerpts: Array<{
      excerpt_id: string
      physical_page: number | null
      text: string
      text_sha256: string
    }>
    excerpts_truncated: boolean
  }>
}

export type ExtractoContribucionApoyo = {
  excerpt_id: number
  source_id: string
  source_title: string
  page_no: number
  text: string
}

export type ContribucionApoyoProyecto = {
  contribution_id: string
  invitation_id: string
  author_id: number
  author_name: string
  invited_email: string
  task_id: string
  task_title: string
  response_text: string
  source_excerpt_ids: number[]
  source_excerpts: ExtractoContribucionApoyo[]
  response_sha256: string
  created_at: string
}

export type ContribucionApoyo = {
  contribution_id: number | string
  response_text: string
  source_excerpt_ids: string[]
  created_at: string
}

// --- Bloque 6: Generación con IA, Propuestas, Diffs y Batches ---

export type ProfundidadGeneracion = "STANDARD" | "EXTENDED"

export type ProgresoGeneracionIA = {
  etapa?: string
  paso_actual?: number
  total_pasos?: number
  palabras_acumuladas?: number
}

export type VerificacionCumplimientoPrompt = {
  code: string
  severity: "PASS" | "WARN" | "BLOCK"
  message: string
}

export type DiagnosticoConcordanciaEvidencia = {
  verified_sources_total: number
  cited_source_indices: number[]
  invalid_citation_indices: number[]
  variables_total: number
  variables_covered: string[]
  variables_missing: string[]
  evidence_gaps: string[]
  needs_more_sources: boolean
}

export type InformeCumplimientoPrompt = {
  status: "PASS" | "WARN" | "BLOCK"
  word_count: number
  placeholder_hits: string[]
  invalid_citation_indices: number[]
  has_citations: boolean
  prompt_keyword_coverage: number
  checks: VerificacionCumplimientoPrompt[]
  evidence_concordance?: DiagnosticoConcordanciaEvidencia | null
}

export type TrabajoGeneracionIA = {
  job_id: string
  project_id: string
  task_id: string
  execution_mode?: "SERVER" | "BYOA"
  agent_connection_id?: string | null
  agent_events?: Array<Record<string, unknown>>
  agent_provenance?: Record<string, unknown>
  workflow_version_no: number
  prompt_version_used: number
  prompt_text_used?: string
  prompt_compliance_report?: InformeCumplimientoPrompt | null
  status: "QUEUED" | "RUNNING" | "SUCCEEDED" | "FAILED" | "CANCELLED"
  acceptance_status: "PENDING_ACCEPTANCE" | "ACCEPTED" | "REJECTED"
  idempotency_key: string
  input_data: Record<string, unknown>
  output_data: Record<string, unknown> | null
  output_sha256: string
  provider: string
  model: string
  usage: Record<string, unknown>
  error_code: string | null
  error_message: string | null
  decision_reason: string | null
  result_revision_id: number | null
  result_execution_id: number | null
  result_document_revision_id: string | null
  created_at: string
  started_at: string | null
  finished_at: string | null
}

export type OperacionDiferenciaDocumento = {
  op: string
  before_block_ids: string[]
  after_blocks: BloqueCapitulo[]
}

export type DiferenciasDocumento = {
  job_id: string
  task_id: string
  chapter_no: number
  operation: "REPLACE_DOCUMENT" | "APPEND_SECTION"
  expected_state_version: number
  expected_document_version: number
  before_content_sha256: string
  before_tree: ArbolContenidoCapitulo
  before_content_md: string
  after_tree: ArbolContenidoCapitulo
  after_content_md: string
  operations: OperacionDiferenciaDocumento[]
  source_output_sha256: string
  proposal_sha256: string
}

export type CargaAceptarPropuesta = {
  expected_state_version: number
  decision_key: string
  expected_document_version?: number
  proposal_sha256?: string
}

export type CargaRechazarPropuesta = {
  decision_key: string
  reason?: string
}

export type ElementoLoteIA = TrabajoGeneracionIA & {
  item_order: number
  input_sha256: string
}

export type LoteIA = {
  batch_id: string
  project_id: string
  status: "QUEUED" | "RUNNING" | "SUCCEEDED" | "PARTIAL" | "FAILED" | "CANCELLED"
  workflow_version_no: number
  item_count: number
  completed_count: number
  items: ElementoLoteIA[]
  created_at: string
}

export type SintesisLote = {
  synthesis_id: string
  batch_id: string
  status: "QUEUED" | "RUNNING" | "SUCCEEDED" | "FAILED" | "CANCELLED"
  decision_status: "PENDING_REVIEW" | "ACCEPTED" | "REJECTED"
  output_data: Record<string, unknown> | null
  output_sha256: string
  error_code: string | null
  error_message: string | null
  created_at: string
  finished_at: string | null
}

// --- Bloque 7: conjuntos de datos, Tablas, Figuras, Citas IEEE y Exportación ---

export type ConjuntoDatosInvestigacion = {
  dataset_id: string
  name: string
  description: string
  current_version_no: number
  created_at: string
}

export type VersionConjuntoDatosInvestigacion = {
  version_id: string
  dataset_id: string
  version_no: number
  original_filename: string
  sheet_name: string | null
  file_sha256: string
  row_count: number
  column_names: string[]
  created_at: string
}

export type RecetaTabla = {
  recipe_id: string
  dataset_id: string
  name: string
  current_version_no: number
  created_at: string
}

export type VersionRecetaTabla = {
  version_id: string
  recipe_id: string
  dataset_id: string
  dataset_version_no: number
  version_no: number
  name: string
  spec: Record<string, unknown>
  spec_sha256: string
  result_sha256: string
  result_columns: string[]
  row_count: number
  matched_row_count: number
  truncated: boolean
  rows: Record<string, unknown>[]
  created_at: string
}

export type FiguraInvestigacion = {
  figure_id: string
  dataset_id: string
  recipe_id: string
  name: string
  current_version_no: number
  created_at: string
}

export type VersionFiguraInvestigacion = {
  version_id: string
  figure_id: string
  dataset_id: string
  recipe_id: string
  table_recipe_version_no: number
  version_no: number
  name: string
  spec: Record<string, unknown>
  output_sha256: string
  image_mime_type: string
  image_width_px: number
  image_height_px: number
  created_at: string
}

export type ReferenciaCitaIEEE = {
  number: number
  source_id: string
  reference: Record<string, unknown>
  reference_sha256: string
  ieee_text: string
  status: "METADATA_COMPLETE" | "INCOMPLETE_METADATA"
  missing_fields: string[]
}

export type MarcaCitaIEEE = {
  group_id: string
  block_id: string
  position: number
  source_ids: string[]
  occurrence_ids: string[]
  numbers: number[]
  locators?: string[]
  citation_text: string
}

export type VistaCitasIEEE = {
  style: "IEEE"
  rendering_status: string
  document_revision_id: string
  document_revision_sha256: string
  citation_manifest_sha256: string
  marks: MarcaCitaIEEE[]
  references: ReferenciaCitaIEEE[]
  notice: string
}

export type RevisionEvidenciaCita = {
  review_id: string
  occurrence_id: string
  source_id: string
  source_identity: string
  source_text_status: string
  automated_semantic_assessment: string
  chapter_document_revision_id: string
  claim_text: string
  claim_sha256: string
  claim_range: { start: number; end: number }
  excerpt_id: number
  physical_page: number
  matched_text: string
  excerpt_range: { start: number; end: number }
  excerpt_sha256: string
  status: "CANDIDATE" | "SUPPORTS" | "CONTRADICTS" | "UNRELATED" | "INSUFFICIENT"
  review_version: number
  previous_review_id: string | null
  review_note: string
  created_by_id: number | string
  created_at: string
}

export type PropuestaReemplazoCita = {
  proposal_id: string
  occurrence_id: string
  document_revision_id: string
  expected_document_version: number
  replacement_source_id: string
  previous_reference: Record<string, unknown>
  replacement_reference: Record<string, unknown>
  previous_reference_sha256: string
  replacement_reference_sha256: string
  rationale: string
  decision: {
    status: "ACCEPTED" | "REJECTED"
    resulting_document_revision_id: string | null
    decided_by_id: number | string
    decided_at: string
    reason: string
  } | null
  preview?: {
    from: Record<string, unknown>
    to: Record<string, unknown>
    current_ieee_view: VistaCitasIEEE
    requires_explicit_acceptance: boolean
  }
}





export interface RubricaAsesor {
  rigor: boolean
  citas: boolean
  redaccion: boolean
  sin_placeholders: boolean
}

export interface NotaPrivadaAsesorCapitulo {
  chapter_no: number
  rubric: RubricaAsesor
  private_note: string
  updated_at: string | null
}
