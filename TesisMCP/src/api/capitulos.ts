import { solicitudAPI } from "./cliente"
import type {
  ArbolContenidoCapitulo,
  DiagnosticoConcordanciaEvidencia,
  DocumentoCapitulo,
  EstadoCapitulo,
  RevisionEvidenciaCita,
  PropuestaReemplazoCita,
  VistaCitasIEEE,
} from "./tipos"

export function obtenerEstadoCapitulo(idProyecto: string, numeroCapitulo: number): Promise<EstadoCapitulo> {
  return solicitudAPI<EstadoCapitulo>(`/projects/${encodeURIComponent(idProyecto)}/chapters/${numeroCapitulo}`)
}

export function obtenerDocumentoCapitulo(idProyecto: string, numeroCapitulo: number): Promise<DocumentoCapitulo> {
  return solicitudAPI<DocumentoCapitulo>(`/projects/${encodeURIComponent(idProyecto)}/chapters/${numeroCapitulo}/document`)
}

export type EntradaGuardarCapitulo = {
  content_tree: ArbolContenidoCapitulo
  citations: Array<{
    group_id: string
    block_id: string
    position: number
    sources: Array<{ source_id: string; locator: string }>
  }>
  expected_version: number
  idempotency_key: string
}

export function guardarDocumentoCapitulo(
  idProyecto: string,
  numeroCapitulo: number,
  cargaUtil: EntradaGuardarCapitulo,
  tokenCsrf: string,
): Promise<DocumentoCapitulo> {
  return solicitudAPI<DocumentoCapitulo>(
    `/projects/${encodeURIComponent(idProyecto)}/chapters/${numeroCapitulo}/document`,
    { method: "PUT", tokenCsrf: tokenCsrf, body: JSON.stringify(cargaUtil) },
  )
}

export function limpiarPuntoCeroCapitulo1(
  idProyecto: string,
  tokenCsrf: string,
): Promise<DocumentoCapitulo> {
  return solicitudAPI<DocumentoCapitulo>(
    `/projects/${encodeURIComponent(idProyecto)}/chapters/1/clean-punto-cero`,
    { method: "POST", tokenCsrf, body: JSON.stringify({}) },
  )
}

export type RespuestaSintesisCapitulo = {
  chapter_no: number
  document_version: number
  before_content_md: string
  after_content_md: string
  after_tree: ArbolContenidoCapitulo
  summary: string
  word_count_before: number
  word_count_after: number
  evidence_concordance?: DiagnosticoConcordanciaEvidencia | null
}

export function sintetizarCapituloProsa(
  idProyecto: string,
  numeroCapitulo: number,
  focus: string,
  tokenCsrf: string,
): Promise<RespuestaSintesisCapitulo> {
  return solicitudAPI<RespuestaSintesisCapitulo>(
    `/projects/${encodeURIComponent(idProyecto)}/chapters/${numeroCapitulo}/synthesize-prose`,
    { method: "POST", tokenCsrf, body: JSON.stringify({ focus }) },
  )
}

export type RespuestaMejoraParrafo = {
  block_id: string
  mode: "expand" | "polish"
  original_text: string
  enhanced_text: string
  word_count_before: number
  word_count_after: number
  evidence_concordance?: DiagnosticoConcordanciaEvidencia | null
}

export function mejorarParrafoCapitulo(
  idProyecto: string,
  numeroCapitulo: number,
  cargaUtil: {
    block_id: string
    text: string
    mode: "expand" | "polish"
    instruction?: string
  },
  tokenCsrf: string,
): Promise<RespuestaMejoraParrafo> {
  return solicitudAPI<RespuestaMejoraParrafo>(
    `/projects/${encodeURIComponent(idProyecto)}/chapters/${numeroCapitulo}/paragraphs/enhance`,
    { method: "POST", tokenCsrf, body: JSON.stringify(cargaUtil) },
  )
}

export function obtenerCitasIEEECapitulo(
  idProyecto: string,
  numeroCapitulo: number,
): Promise<VistaCitasIEEE> {
  return solicitudAPI<VistaCitasIEEE>(
    `/projects/${encodeURIComponent(idProyecto)}/chapters/${numeroCapitulo}/citations/ieee`,
  )
}

export async function listarEvidenciasCita(
  idProyecto: string,
  numeroCapitulo: number,
  idAparicion: string,
): Promise<RevisionEvidenciaCita[]> {
  const respuestaAuxiliar = await solicitudAPI<{ reviews: RevisionEvidenciaCita[] }>(
    `/projects/${encodeURIComponent(idProyecto)}/chapters/${numeroCapitulo}/citations/${idAparicion}/evidence`,
  )
  return respuestaAuxiliar.reviews
}

export function agregarEvidenciaCita(
  idProyecto: string,
  numeroCapitulo: number,
  idAparicion: string,
  cargaUtil: {
    excerpt_id: number
    claim_start: number
    claim_end: number
    excerpt_start: number
    excerpt_end: number
    idempotency_key: string
  },
  tokenCsrf?: string,
): Promise<{ idempotent: boolean; review_id: string }> {
  return solicitudAPI(
    `/projects/${encodeURIComponent(idProyecto)}/chapters/${numeroCapitulo}/citations/${idAparicion}/evidence`,
    { method: "POST", tokenCsrf: tokenCsrf, body: JSON.stringify(cargaUtil) },
  )
}

export function decidirEvidenciaCita(
  idProyecto: string,
  numeroCapitulo: number,
  idRevision: string,
  cargaUtil: {
    status: "SUPPORTS" | "CONTRADICTS" | "UNRELATED" | "INSUFFICIENT"
    expected_version: number
    idempotency_key: string
    note?: string
  },
  tokenCsrf?: string,
): Promise<RevisionEvidenciaCita> {
  return solicitudAPI<RevisionEvidenciaCita>(
    `/projects/${encodeURIComponent(idProyecto)}/chapters/${numeroCapitulo}/citation-evidence/${idRevision}/decision`,
    { method: "POST", tokenCsrf: tokenCsrf, body: JSON.stringify(cargaUtil) },
  )
}

export function proponerReemplazoCita(
  idProyecto: string,
  numeroCapitulo: number,
  idAparicion: string,
  cargaUtil: {
    replacement_source_id: string
    rationale: string
    idempotency_key: string
  },
  tokenCsrf?: string,
): Promise<PropuestaReemplazoCita> {
  return solicitudAPI<PropuestaReemplazoCita>(
    `/projects/${encodeURIComponent(idProyecto)}/chapters/${numeroCapitulo}/citations/${idAparicion}/replacement-proposals`,
    { method: "POST", tokenCsrf: tokenCsrf, body: JSON.stringify(cargaUtil) },
  )
}

export function previsualizarReemplazoCita(
  idProyecto: string,
  numeroCapitulo: number,
  idPropuesta: string,
): Promise<PropuestaReemplazoCita> {
  return solicitudAPI<PropuestaReemplazoCita>(
    `/projects/${encodeURIComponent(idProyecto)}/chapters/${numeroCapitulo}/citation-replacement-proposals/${idPropuesta}`,
  )
}

export function decidirReemplazoCita(
  idProyecto: string,
  numeroCapitulo: number,
  idPropuesta: string,
  cargaUtil: {
    action: "ACCEPTED" | "REJECTED"
    expected_document_version: number
    idempotency_key: string
    reason?: string
  },
  tokenCsrf?: string,
): Promise<PropuestaReemplazoCita> {
  return solicitudAPI<PropuestaReemplazoCita>(
    `/projects/${encodeURIComponent(idProyecto)}/chapters/${numeroCapitulo}/citation-replacement-proposals/${idPropuesta}/decision`,
    { method: "POST", tokenCsrf: tokenCsrf, body: JSON.stringify(cargaUtil) },
  )
}
