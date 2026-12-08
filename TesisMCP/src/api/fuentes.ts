import { solicitudAPI } from "./cliente"
import { cargarArchivoDirecto } from "./cargas"
import type {
  CandidatoDescubrimiento,
  TrabajoDocumento,
  ResultadoBusquedaPasajes,
  EstrategiaBusqueda,
  EjecucionBusqueda,
  AnalisisGrobid,
  AnalisisBibliografico,
  RevisionBibliografica,
  CotejoBibliografico,
  DecisionCotejoBibliografico,
  DocumentoManuscrito,
  DocumentoFuente,
  ExtractoFuente,
  RespuestaAsistenciaBibliografiaIA,
  SegmentoFuente,
  VinculoEvidencia,
  EstadoConexionZotero,
} from "./tipos"

export function listarFuentes(idProyecto: string): Promise<DocumentoFuente[]> {
  return solicitudAPI<DocumentoFuente[]>(`/projects/${encodeURIComponent(idProyecto)}/sources`)
}

export function cargarFuente(
  idProyecto: string,
  etiqueta: string,
  archivo: File,
  tokenCsrf: string,
  modoTextoPdf: "READING_ORDER" | "LAYOUT" = "READING_ORDER",
  paginasDisenoPdf?: number[],
): Promise<DocumentoFuente & { job?: TrabajoDocumento }> {
  return cargarArchivoDirecto<DocumentoFuente & { job?: TrabajoDocumento }>(
    idProyecto,
    "SOURCE",
    archivo,
    {
      label: etiqueta,
      ...(archivo.name.toLowerCase().endsWith(".pdf") ? { pdf_text_mode: modoTextoPdf } : {}),
      ...(archivo.name.toLowerCase().endsWith(".pdf") && modoTextoPdf === "LAYOUT" && paginasDisenoPdf?.length
        ? { pdf_layout_pages: paginasDisenoPdf.join(",") }
        : {}),
    },
    tokenCsrf,
  )
}

export function importarArchivoBibliografico(
  idProyecto: string,
  provider: string,
  archivo: File,
  tokenCsrf: string,
  idEjecucion = "",
): Promise<Record<string, unknown>> {
  const datosFormulario = new FormData()
  datosFormulario.append("provider", provider)
  datosFormulario.append("file", archivo)
  if (idEjecucion) datosFormulario.append("execution_id", idEjecucion)

  return solicitudAPI<Record<string, unknown>>(
    `/projects/${encodeURIComponent(idProyecto)}/sources/import-bibliography`,
    {
      method: "POST",
      tokenCsrf: tokenCsrf,
      body: datosFormulario,
    },
  )
}

export function listarExtractosFuente(
  idProyecto: string,
  idFuente: string,
  numeroPagina?: number,
  limiteLocal = 20,
): Promise<{ source: DocumentoFuente; excerpts: ExtractoFuente[] }> {
  const parametros = new URLSearchParams()
  if (numeroPagina !== undefined) parametros.set("page_no", String(numeroPagina))
  parametros.set("limit", String(limiteLocal))
  return solicitudAPI<{ source: DocumentoFuente; excerpts: ExtractoFuente[] }>(
    `/projects/${encodeURIComponent(idProyecto)}/sources/${encodeURIComponent(idFuente)}/excerpts?${parametros.toString()}`,
  )
}

export function listarSegmentosFuente(
  idProyecto: string,
  idFuente: string,
  desplazamiento = 0,
  limiteLocal = 50,
): Promise<{ source: DocumentoFuente; offset: number; limit: number; total: number; segments: SegmentoFuente[] }> {
  const parametros = new URLSearchParams({ offset: String(desplazamiento), limit: String(limiteLocal) })
  return solicitudAPI<{ source: DocumentoFuente; offset: number; limit: number; total: number; segments: SegmentoFuente[] }>(
    `/projects/${encodeURIComponent(idProyecto)}/sources/${encodeURIComponent(idFuente)}/segments?${parametros.toString()}`,
  )
}

export function buscarPasajesSemanticos(
  idProyecto: string,
  consulta: string,
  limiteLocal = 5,
  sourceIds?: string[],
  tokenCsrf?: string,
): Promise<ResultadoBusquedaPasajes> {
  return solicitudAPI<ResultadoBusquedaPasajes>(
    `/projects/${encodeURIComponent(idProyecto)}/passages/search`,
    {
      method: "POST",
      tokenCsrf: tokenCsrf,
      body: JSON.stringify({ query: consulta, limit: limiteLocal, ...(sourceIds?.length ? { source_ids: sourceIds } : {}) }),
    },
  )
}

export function obtenerTrabajoDocumento(idProyecto: string, idTrabajo: string): Promise<TrabajoDocumento> {
  return solicitudAPI<TrabajoDocumento>(
    `/projects/${encodeURIComponent(idProyecto)}/jobs/${encodeURIComponent(idTrabajo)}`,
  )
}

export function ejecutarTrabajoPdfBajoDemanda(
  idProyecto: string,
  idTrabajo: string,
  tokenCsrf: string,
): Promise<TrabajoDocumento> {
  return solicitudAPI<TrabajoDocumento>(
    `/projects/${encodeURIComponent(idProyecto)}/jobs/${encodeURIComponent(idTrabajo)}/run-pdf-extraction`,
    { method: "POST", tokenCsrf },
  )
}

export function reintentarExtraccionFuente(
  idProyecto: string,
  idFuente: string,
  tokenCsrf: string,
  entrada?: { pdf_text_mode?: "READING_ORDER" | "LAYOUT"; pdf_layout_pages?: number[] | string },
): Promise<DocumentoFuente & { job?: TrabajoDocumento }> {
  return solicitudAPI<DocumentoFuente & { job?: TrabajoDocumento }>(
    `/projects/${encodeURIComponent(idProyecto)}/sources/${encodeURIComponent(idFuente)}/extract`,
    {
      method: "POST",
      tokenCsrf,
      body: JSON.stringify(entrada || {}),
    },
  )
}

export function ejecutarTrabajoBibliografiaBajoDemanda(
  idProyecto: string,
  idTrabajo: string,
  tokenCsrf: string,
): Promise<TrabajoDocumento> {
  return solicitudAPI<TrabajoDocumento>(
    `/projects/${encodeURIComponent(idProyecto)}/jobs/${encodeURIComponent(idTrabajo)}/run-bibliography`,
    { method: "POST", tokenCsrf },
  )
}

export function urlPdfOriginal(idProyecto: string, idFuente: string): string {
  return `/api/v1/projects/${encodeURIComponent(idProyecto)}/sources/${encodeURIComponent(idFuente)}/file`
}

export function crearVinculoEvidenciaDesdePasaje(
  idProyecto: string,
  passageId: number,
  claimText: string,
  idempotencyKey: string,
  tokenCsrf: string,
): Promise<VinculoEvidencia> {
  return solicitudAPI<VinculoEvidencia>(
    `/projects/${encodeURIComponent(idProyecto)}/evidence-links/from-passage`,
    {
      method: "POST",
      tokenCsrf,
      body: JSON.stringify({ passage_id: passageId, claim_text: claimText, idempotency_key: idempotencyKey }),
    },
  )
}

export function listarVinculosEvidencia(idProyecto: string, limite = 50): Promise<VinculoEvidencia[]> {
  const parametros = new URLSearchParams({ limit: String(limite) })
  return solicitudAPI<VinculoEvidencia[]>(
    `/projects/${encodeURIComponent(idProyecto)}/evidence-links?${parametros.toString()}`,
  )
}

export function revisarVinculoEvidencia(
  idProyecto: string,
  evidenceLinkId: number,
  decision: "CONFIRMED" | "REJECTED",
  note: string,
  tokenCsrf: string,
): Promise<VinculoEvidencia> {
  return solicitudAPI<VinculoEvidencia>(
    `/projects/${encodeURIComponent(idProyecto)}/evidence-links/${evidenceLinkId}/review`,
    { method: "POST", tokenCsrf, body: JSON.stringify({ decision, note }) },
  )
}

export function encolarTrabajoFuente(idProyecto: string, idFuente: string, clase: "OCR" | "GROBID" | "BIBLIOGRAPHY" | "DOI_CHECK", tokenCsrf: string, paginasLocales?: number[]): Promise<TrabajoDocumento> {
  const cuerpo = clase === "OCR" ? JSON.stringify({ ...(paginasLocales ? { pages: paginasLocales } : {}) }) : undefined
  return solicitudAPI<TrabajoDocumento>(`/projects/${encodeURIComponent(idProyecto)}/sources/${encodeURIComponent(idFuente)}/${clase === "DOI_CHECK" ? "doi-check" : clase.toLowerCase()}`, { method: "POST", tokenCsrf: tokenCsrf, body: cuerpo })
}

export function obtenerVerificacionDOIFuente(idProyecto: string, idFuente: string): Promise<Record<string, unknown>> {
  return solicitudAPI<Record<string, unknown>>(`/projects/${encodeURIComponent(idProyecto)}/sources/${encodeURIComponent(idFuente)}/doi-check`)
}

export function obtenerAnalisisGrobidFuente(idProyecto: string, idFuente: string, desplazamiento = 0, limiteLocal = 20): Promise<AnalisisGrobid> {
  const parametros = new URLSearchParams({ offset: String(desplazamiento), limit: String(limiteLocal) })
  return solicitudAPI<AnalisisGrobid>(`/projects/${encodeURIComponent(idProyecto)}/sources/${encodeURIComponent(idFuente)}/grobid?${parametros.toString()}`)
}

export function obtenerAnalisisBibliograficoFuente(idProyecto: string, idFuente: string, desplazamiento = 0, limiteLocal = 20): Promise<AnalisisBibliografico> {
  const parametros = new URLSearchParams({ offset: String(desplazamiento), limit: String(limiteLocal) })
  return solicitudAPI<AnalisisBibliografico>(`/projects/${encodeURIComponent(idProyecto)}/sources/${encodeURIComponent(idFuente)}/bibliography?${parametros.toString()}`)
}

export function listarRevisionesBibliograficasFuente(
  idProyecto: string, idFuente: string, analisis: Pick<AnalisisBibliografico, "input_sha256" | "output_sha256">,
): Promise<{ source_id: string; input_sha256: string; output_sha256: string; offset: number; limit: number; total: number; reviews: RevisionBibliografica[] }> {
  const parametros = new URLSearchParams({ input_sha256: analisis.input_sha256, output_sha256: analisis.output_sha256 })
  return solicitudAPI<{ source_id: string; input_sha256: string; output_sha256: string; offset: number; limit: number; total: number; reviews: RevisionBibliografica[] }>(
    `/projects/${encodeURIComponent(idProyecto)}/sources/${encodeURIComponent(idFuente)}/bibliography/reviews?${parametros.toString()}`,
  )
}

export type EntradaRevisionBibliografica = {
  input_sha256: string
  output_sha256: string
  reference_id?: string | null
  excerpt_id?: number | null
  excerpt_sha256?: string | null
  start_char?: number | null
  end_char?: number | null
  reviewed_text: string
  idempotency_key: string
}

export function crearRevisionBibliograficaFuente(
  idProyecto: string, idFuente: string, entrada: EntradaRevisionBibliografica, tokenCsrf: string,
): Promise<RevisionBibliografica> {
  return solicitudAPI<RevisionBibliografica>(
    `/projects/${encodeURIComponent(idProyecto)}/sources/${encodeURIComponent(idFuente)}/bibliography/reviews`,
    { method: "POST", tokenCsrf, body: JSON.stringify(entrada) },
  )
}

export function listarCotejosBibliograficosFuente(
  idProyecto: string, idFuente: string, analisis: Pick<AnalisisBibliografico, "input_sha256" | "output_sha256">,
): Promise<{ source_id: string; input_sha256: string; output_sha256: string; lookups: CotejoBibliografico[]; warning: string }> {
  const parametros = new URLSearchParams({ input_sha256: analisis.input_sha256, output_sha256: analisis.output_sha256 })
  return solicitudAPI<{ source_id: string; input_sha256: string; output_sha256: string; lookups: CotejoBibliografico[]; warning: string }>(
    `/projects/${encodeURIComponent(idProyecto)}/sources/${encodeURIComponent(idFuente)}/bibliography/lookups?${parametros.toString()}`,
  )
}

export function cotejarRevisionBibliograficaFuente(
  idProyecto: string, idFuente: string, reviewId: string, idempotencyKey: string, tokenCsrf: string,
): Promise<CotejoBibliografico> {
  return solicitudAPI<CotejoBibliografico>(
    `/projects/${encodeURIComponent(idProyecto)}/sources/${encodeURIComponent(idFuente)}/bibliography/reviews/${encodeURIComponent(reviewId)}/crossref`,
    { method: "POST", tokenCsrf, body: JSON.stringify({ idempotency_key: idempotencyKey }) },
  )
}

export type EntradaDecisionCotejoBibliografico = {
  decision: "ACCEPT_CANDIDATE" | "REJECT_CANDIDATES" | "CORRECT_METADATA"
  candidate_id?: string | null
  corrected_metadata?: Record<string, unknown>
  note?: string
  idempotency_key: string
}

export function guardarDecisionCotejoBibliograficoFuente(
  idProyecto: string, idFuente: string, lookupId: string,
  entrada: EntradaDecisionCotejoBibliografico, tokenCsrf: string,
): Promise<DecisionCotejoBibliografico> {
  return solicitudAPI<DecisionCotejoBibliografico>(
    `/projects/${encodeURIComponent(idProyecto)}/sources/${encodeURIComponent(idFuente)}/bibliography/lookups/${encodeURIComponent(lookupId)}/decisions`,
    { method: "POST", tokenCsrf, body: JSON.stringify(entrada) },
  )
}

export function asistirReferenciaBibliografiaIA(
  idProyecto: string,
  idFuente: string,
  entrada: {
    input_sha256: string
    output_sha256: string
    reference_id?: string | null
    raw_text: string
    physical_page: number
  },
  tokenCsrf: string,
): Promise<RespuestaAsistenciaBibliografiaIA> {
  return solicitudAPI<RespuestaAsistenciaBibliografiaIA>(
    `/projects/${encodeURIComponent(idProyecto)}/sources/${encodeURIComponent(idFuente)}/bibliography/ai-parse-reference`,
    { method: "POST", tokenCsrf, body: JSON.stringify(entrada) },
  )
}

export function asistirPaginasBibliografiaIA(
  idProyecto: string,
  idFuente: string,
  entrada: {
    input_sha256: string
    output_sha256: string
    pages: number[]
  },
  tokenCsrf: string,
): Promise<RespuestaAsistenciaBibliografiaIA> {
  return solicitudAPI<RespuestaAsistenciaBibliografiaIA>(
    `/projects/${encodeURIComponent(idProyecto)}/sources/${encodeURIComponent(idFuente)}/bibliography/ai-parse-pages`,
    { method: "POST", tokenCsrf, body: JSON.stringify(entrada) },
  )
}

export function cargarManuscrito(idProyecto: string, etiqueta: string, archivo: File, tokenCsrf: string): Promise<DocumentoManuscrito> {
  return cargarArchivoDirecto<DocumentoManuscrito>(
    idProyecto, "MANUSCRIPT", archivo, { label: etiqueta }, tokenCsrf,
  )
}

export function listarManuscritos(idProyecto: string): Promise<DocumentoManuscrito[]> {
  return solicitudAPI<DocumentoManuscrito[]>(`/projects/${encodeURIComponent(idProyecto)}/manuscripts`)
}

export function obtenerManuscrito(idProyecto: string, manuscriptId: string): Promise<DocumentoManuscrito> {
  return solicitudAPI<DocumentoManuscrito>(`/projects/${encodeURIComponent(idProyecto)}/manuscripts/${encodeURIComponent(manuscriptId)}`)
}

export function decidirDuplicadoFuente(idProyecto: string, cargaUtil: {
  source_id: string; other_source_id: string; decision: "MARK_DUPLICATE" | "KEEP_SEPARATE" | "SET_PRIMARY";
  primary_source_id?: string; note?: string; idempotency_key: string
}, tokenCsrf: string): Promise<Record<string, unknown>> {
  return solicitudAPI<Record<string, unknown>>(`/projects/${encodeURIComponent(idProyecto)}/sources/duplicate-decisions`, { method: "POST", tokenCsrf: tokenCsrf, body: JSON.stringify(cargaUtil) })
}

function normalizarCandidatoDescubrimiento(
  raw: Record<string, unknown>,
  proveedorPorDefecto: string,
): CandidatoDescubrimiento {
  const autores = Array.isArray(raw.authors) ? raw.authors.map((a) => String(a)) : []
  const instituciones = Array.isArray(raw.institutions) ? raw.institutions.map((i) => String(i)) : []
  return {
    provider: String(raw.provider ?? raw.source_origin ?? proveedorPorDefecto),
    provider_record_id: String(raw.provider_record_id ?? raw.record_id ?? raw.id ?? raw.title ?? ""),
    title: String(raw.title ?? "Sin título"),
    authors: autores,
    publication_year: typeof raw.publication_year === "number" ? raw.publication_year : null,
    doi: typeof raw.doi === "string" ? raw.doi : null,
    abstract: typeof raw.abstract === "string" ? raw.abstract : "",
    publication_venue: String(
      raw.publication_venue ?? raw.institution ?? (instituciones.length > 0 ? instituciones.join(", ") : ""),
    ),
    record_url: String(raw.record_url ?? raw.landing_page_url ?? raw.handle_url ?? ""),
    pdf_url: String(raw.pdf_url ?? raw.pdf_url_candidate ?? ""),
    search_execution_id: typeof raw.search_execution_id === "string" ? raw.search_execution_id : null,
  }
}

export async function buscarEnSemanticScholar(
  idProyecto: string,
  consulta: string,
  limiteLocal = 10,
): Promise<{ query: string; results: CandidatoDescubrimiento[] }> {
  const parametros = new URLSearchParams({ query: consulta, limit: String(limiteLocal) })
  const respuesta = await solicitudAPI<{ query?: string; results?: Record<string, unknown>[] }>(
    `/projects/${encodeURIComponent(idProyecto)}/discovery/semantic-scholar?${parametros.toString()}`,
  )
  const lista = Array.isArray(respuesta?.results) ? respuesta.results : []
  return {
    query: respuesta?.query ?? consulta,
    results: lista.map((item) => normalizarCandidatoDescubrimiento(item, "SEMANTIC_SCHOLAR")),
  }
}

export async function buscarDescubrimientoPeru(
  idProyecto: string,
  consulta: string,
  limiteLocal = 10,
): Promise<{ query: string; results: CandidatoDescubrimiento[] }> {
  const parametros = new URLSearchParams({ query: consulta, limit: String(limiteLocal) })
  const respuesta = await solicitudAPI<{
    query?: string
    results?: Record<string, unknown>[]
    resultados?: Record<string, unknown>[]
  }>(
    `/projects/${encodeURIComponent(idProyecto)}/discovery/peru?${parametros.toString()}`,
  )
  const lista = Array.isArray(respuesta?.results)
    ? respuesta.results
    : Array.isArray(respuesta?.resultados)
      ? respuesta.resultados
      : []
  return {
    query: respuesta?.query ?? consulta,
    results: lista.map((item) => normalizarCandidatoDescubrimiento(item, "ALICIA_PERU")),
  }
}

export function seleccionarCandidatoDescubrimiento(
  idProyecto: string,
  candidato: CandidatoDescubrimiento | Record<string, unknown>,
  tokenCsrf: string,
): Promise<Record<string, unknown>> {
  return solicitudAPI<Record<string, unknown>>(
    `/projects/${encodeURIComponent(idProyecto)}/sources/select-discovery`,
    {
      method: "POST",
      tokenCsrf: tokenCsrf,
      body: JSON.stringify(candidato),
    },
  )
}

export function listarEstrategiasBusqueda(idProyecto: string): Promise<EstrategiaBusqueda[]> {
  return solicitudAPI<{ strategies: EstrategiaBusqueda[] }>(
    `/projects/${encodeURIComponent(idProyecto)}/search-strategies`,
  ).then((resultado) => resultado.strategies)
}

export function crearEstrategiaBusqueda(
  idProyecto: string,
  estrategiaLocal: {
    provider: string
    title: string
    topic: string
    query_text: string
    search_equation?: string
    concepts?: string[]
    filters?: Record<string, unknown>
    search_url?: string
    idempotency_key: string
  },
  tokenCsrf: string,
): Promise<EstrategiaBusqueda> {
  return solicitudAPI<EstrategiaBusqueda>(
    `/projects/${encodeURIComponent(idProyecto)}/search-strategies`,
    {
      method: "POST",
      tokenCsrf: tokenCsrf,
      body: JSON.stringify(estrategiaLocal),
    },
  )
}

export function revisarEstrategiaBusqueda(
  idProyecto: string,
  idEstrategia: string,
  versionEsperada: number,
  estrategiaLocal: Omit<Parameters<typeof crearEstrategiaBusqueda>[1], "idempotency_key">,
  tokenCsrf: string,
): Promise<EstrategiaBusqueda> {
  return solicitudAPI<EstrategiaBusqueda>(
    `/projects/${encodeURIComponent(idProyecto)}/search-strategies/${encodeURIComponent(idEstrategia)}/revisions`,
    { method: "POST", tokenCsrf: tokenCsrf, body: JSON.stringify({ ...estrategiaLocal, expected_version: versionEsperada, idempotency_key: crypto.randomUUID() }) },
  )
}

export function registrarEjecucionBusquedaManual(
  idProyecto: string,
  idEstrategia: string,
  cargaUtil: { execution_date: string; reported_result_count: number | null; notes: string },
  tokenCsrf: string,
): Promise<EjecucionBusqueda> {
  return solicitudAPI<EjecucionBusqueda>(
    `/projects/${encodeURIComponent(idProyecto)}/search-strategies/${encodeURIComponent(idEstrategia)}/executions/manual`,
    { method: "POST", tokenCsrf: tokenCsrf, body: JSON.stringify({ ...cargaUtil, idempotency_key: crypto.randomUUID() }) },
  )
}

export function listarEjecucionesBusquedaManual(idProyecto: string, idEstrategia: string): Promise<EjecucionBusqueda[]> {
  return solicitudAPI<{ executions: EjecucionBusqueda[] }>(
    `/projects/${encodeURIComponent(idProyecto)}/search-strategies/${encodeURIComponent(idEstrategia)}/executions`,
  ).then((resultado) => resultado.executions)
}

/** Encola la indexación de pasajes de una fuente (kind INDEX del backend,
 * DocumentJob en cola; exige TEXT_CHECKED y rol OWNER). Devuelve el job 202. */
export function indexarPasajesFuente(
  idProyecto: string,
  idFuente: string,
  tokenCsrf: string,
): Promise<TrabajoDocumento> {
  return solicitudAPI<TrabajoDocumento>(
    `/projects/${encodeURIComponent(idProyecto)}/sources/${encodeURIComponent(idFuente)}/index`,
    {
      method: "POST",
      tokenCsrf: tokenCsrf,
    },
  )
}

export function obtenerEstadoZotero(): Promise<EstadoConexionZotero> {
  return solicitudAPI<EstadoConexionZotero>("/integrations/zotero")
}

export function conectarZoteroApiKey(
  apiKey: string,
  tokenCsrf: string,
  zoteroUserId?: string,
): Promise<Record<string, unknown>> {
  return solicitudAPI<Record<string, unknown>>("/integrations/zotero/connect-key", {
    method: "POST",
    tokenCsrf: tokenCsrf,
    body: JSON.stringify({
      api_key: apiKey,
      ...(zoteroUserId?.trim() ? { zotero_user_id: zoteroUserId.trim() } : {}),
    }),
  })
}

export function desconectarZotero(tokenCsrf: string): Promise<Record<string, unknown>> {
  return solicitudAPI<Record<string, unknown>>("/integrations/zotero", {
    method: "DELETE",
    tokenCsrf: tokenCsrf,
  })
}

export function listarElementosZotero(
  idProyecto: string,
  consulta = "",
  inicio = 0,
  limiteLocal = 25,
): Promise<Record<string, unknown>> {
  const parametros = new URLSearchParams({ query: consulta, start: String(inicio), limit: String(limiteLocal) })
  return solicitudAPI<Record<string, unknown>>(
    `/projects/${encodeURIComponent(idProyecto)}/sources/zotero?${parametros.toString()}`,
  )
}

export function importarElementoZotero(
  idProyecto: string,
  claveElemento: string,
  tokenCsrf: string,
): Promise<Record<string, unknown>> {
  return solicitudAPI<Record<string, unknown>>(
    `/projects/${encodeURIComponent(idProyecto)}/sources/import-zotero`,
    {
      method: "POST",
      tokenCsrf: tokenCsrf,
      body: JSON.stringify({ item_key: claveElemento }),
    },
  )
}

export function confirmarFichaBibliograficaFuente(
  idProyecto: string,
  idFuente: string,
  cargaUtil: {
    title: string
    authors: string[]
    publication_year: number | null
    doi: string
    publication_venue: string
    landing_page_url: string
    abstract?: string
    confirmation_origin?: "MANUAL" | "PDF_EXTRACT" | "EXTERNAL_LOOKUP"
    lookup_id?: number | null
    note?: string
  },
  tokenCsrf: string,
): Promise<DocumentoFuente> {
  return solicitudAPI<DocumentoFuente>(
    `/projects/${encodeURIComponent(idProyecto)}/sources/${encodeURIComponent(idFuente)}/bibliography/confirm-card`,
    {
      method: "POST",
      tokenCsrf: tokenCsrf,
      body: JSON.stringify(cargaUtil),
    },
  )
}

export type ProveedorDescubrimientoUnificado =
  | "OPENALEX"
  | "SEMANTIC_SCHOLAR"
  | "CROSSREF"
  | "ALICIA"
  | "OPEN_LIBRARY"
  | "ARXIV"
  | "DOAJ"
  | "OPENAIRE"
  | "EUROPE_PMC"

export type CandidatoDescubrimientoUnificado = {
  provider: ProveedorDescubrimientoUnificado
  provider_record_id: string
  title: string
  authors: string[]
  publication_year: number | null
  doi: string | null
  abstract: string
  publication_venue: string
  record_url: string
  landing_page_url: string
  pdf_url: string
  open_access_pdf_available: boolean
  source_type?: string
}

export type EstadoProveedorBusqueda = {
  provider: ProveedorDescubrimientoUnificado
  ok: boolean
  count: number
  error: string | null
  latency_ms: number
}

export type RespuestaDescubrimientoUnificado = {
  query: string
  total: number
  items: CandidatoDescubrimientoUnificado[]
  provider_statuses: EstadoProveedorBusqueda[]
}

export function buscarFuentesUnificadas(
  idProyecto: string,
  params: {
    query: string
    providers: ProveedorDescubrimientoUnificado[]
    year_from?: number | null
    year_to?: number | null
    only_open_pdf?: boolean
    limit_per_provider?: number
  },
): Promise<RespuestaDescubrimientoUnificado> {
  const qs = new URLSearchParams({
    query: params.query,
    providers: params.providers.join(","),
    limit_per_provider: String(params.limit_per_provider ?? 6),
  })
  if (params.year_from != null) qs.set("year_from", String(params.year_from))
  if (params.year_to != null) qs.set("year_to", String(params.year_to))
  if (params.only_open_pdf) qs.set("only_open_pdf", "true")
  return solicitudAPI<RespuestaDescubrimientoUnificado>(
    `/projects/${encodeURIComponent(idProyecto)}/discovery/unified?${qs.toString()}`,
  )
}
