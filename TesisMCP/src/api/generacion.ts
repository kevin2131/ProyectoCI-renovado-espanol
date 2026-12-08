import { solicitudAPI } from "./cliente"
import { listarExtractosFuente } from "./fuentes"
import type {
  CargaAceptarPropuesta,
  LoteIA,
  TrabajoGeneracionIA,
  SintesisLote,
  DiferenciasDocumento,
  CargaRechazarPropuesta,
} from "./tipos"

export async function recopilarContextoExtractosFuentes(
  idProyecto: string,
  idsFuentes: string[],
  extractosPorFuente = 3,
  maxTotalExtractos = 9,
): Promise<Array<{ kind: "source_excerpt"; id: string }>> {
  const seleccion = idsFuentes.filter(Boolean).slice(0, 4)
  if (seleccion.length === 0) return []
  const respuestas = await Promise.all(
    seleccion.map((idFuente) =>
      listarExtractosFuente(idProyecto, idFuente, undefined, extractosPorFuente).catch(() => ({ excerpts: [] })),
    ),
  )
  const vistos = new Set<string>()
  const refs: Array<{ kind: "source_excerpt"; id: string }> = []
  for (const res of respuestas) {
    for (const ext of res.excerpts ?? []) {
      const clave = String(ext.excerpt_id)
      if (!vistos.has(clave)) {
        vistos.add(clave)
        refs.push({ kind: "source_excerpt", id: clave })
        if (refs.length >= maxTotalExtractos) return refs
      }
    }
  }
  return refs
}

export async function generarPropuesta(
  idProyecto: string,
  idTarea: string,
  cargaUtil: {
    input_data?: Record<string, unknown>
    context_refs?: Record<string, unknown>[]
    expected_state_version?: number
    workflow_version_no?: number
    execution_mode?: "SERVER" | "BYOA"
    agent_connection_id?: string
    prompt_override?: string
    idempotency_key: string
  },
  tokenCsrf?: string,
): Promise<TrabajoGeneracionIA> {
  return solicitudAPI<TrabajoGeneracionIA>(
    `/projects/${idProyecto}/workflow/tasks/${idTarea}/generate`,
    {
      method: "POST",
      body: JSON.stringify(cargaUtil),
      tokenCsrf: tokenCsrf,
    },
  )
}

export type TonoPromptMaster = "ACADEMICO_FORMAL" | "ANALITICO_CRITICO" | "TECNICO_APLICADO"

export async function mejorarInstruccionPrompt(
  idProyecto: string,
  cargaUtil: {
    raw_instruction: string
    chapter_no?: number | null
    task_id?: string
    tone?: TonoPromptMaster
    depth?: "STANDARD" | "EXTENDED"
    focus?: string
  },
  tokenCsrf?: string,
): Promise<{ improved_instruction: string; provider: string; model: string }> {
  return solicitudAPI<{ improved_instruction: string; provider: string; model: string }>(
    `/projects/${idProyecto}/ai-prompts/improve`,
    {
      method: "POST",
      body: JSON.stringify(cargaUtil),
      tokenCsrf: tokenCsrf,
    },
  )
}

export async function obtenerTrabajoGeneracion(
  idProyecto: string,
  idTrabajo: string,
): Promise<TrabajoGeneracionIA> {
  return solicitudAPI<TrabajoGeneracionIA>(`/projects/${idProyecto}/ai-jobs/${idTrabajo}`)
}

export async function listarTrabajosGeneracion(
  idProyecto: string,
): Promise<TrabajoGeneracionIA[]> {
  const res = await solicitudAPI<{ items: TrabajoGeneracionIA[] }>(`/projects/${idProyecto}/ai-jobs`)
  return res.items ?? []
}

export async function obtenerDiferenciasDocumentoGenerado(
  idProyecto: string,
  idTrabajo: string,
): Promise<DiferenciasDocumento> {
  return solicitudAPI<DiferenciasDocumento>(
    `/projects/${idProyecto}/ai-jobs/${idTrabajo}/document-diff`,
  )
}

export async function cancelarTrabajoGeneracion(
  idProyecto: string,
  idTrabajo: string,
  tokenCsrf?: string,
): Promise<TrabajoGeneracionIA> {
  return solicitudAPI<TrabajoGeneracionIA>(
    `/projects/${idProyecto}/ai-jobs/${idTrabajo}/cancel`,
    {
      method: "POST",
      tokenCsrf: tokenCsrf,
    },
  )
}

export async function aceptarPropuesta(
  idProyecto: string,
  idTrabajo: string,
  cargaUtil: CargaAceptarPropuesta,
  tokenCsrf?: string,
): Promise<{
  job_id: string
  acceptance_status: string
  result_revision_id: number | null
  result_execution_id: number | null
  result_document_revision_id: string | null
  workflow_version_no: number
  state_version?: number
  idempotent: boolean
}> {
  return solicitudAPI(`/projects/${idProyecto}/ai-jobs/${idTrabajo}/accept`, {
    method: "POST",
    body: JSON.stringify(cargaUtil),
    tokenCsrf: tokenCsrf,
  })
}

export async function rechazarPropuesta(
  idProyecto: string,
  idTrabajo: string,
  cargaUtil: CargaRechazarPropuesta,
  tokenCsrf?: string,
): Promise<{
  job_id: string
  acceptance_status: string
  decision_reason: string | null
  idempotent: boolean
}> {
  return solicitudAPI(`/projects/${idProyecto}/ai-jobs/${idTrabajo}/reject`, {
    method: "POST",
    body: JSON.stringify(cargaUtil),
    tokenCsrf: tokenCsrf,
  })
}

export async function crearLoteGeneracion(
  idProyecto: string,
  cargaUtil: {
    tasks: Array<{
      task_id: string
      input_data?: Record<string, unknown>
      context_refs?: Record<string, unknown>[]
    }>
    expected_state_version: number
    workflow_version_no: number
    idempotency_key: string
  },
  tokenCsrf?: string,
): Promise<LoteIA> {
  return solicitudAPI<LoteIA>(`/projects/${idProyecto}/ai-batches`, {
    method: "POST",
    body: JSON.stringify(cargaUtil),
    tokenCsrf: tokenCsrf,
  })
}

export async function listarLotesGeneracion(
  idProyecto: string,
): Promise<LoteIA[]> {
  const respuestaAuxiliar = await solicitudAPI<{ items: LoteIA[] }>(
    `/projects/${idProyecto}/ai-batches`,
  )
  return respuestaAuxiliar.items
}

export async function obtenerLoteGeneracion(
  idProyecto: string,
  idLote: string,
): Promise<LoteIA> {
  return solicitudAPI<LoteIA>(`/projects/${idProyecto}/ai-batches/${idLote}`)
}

export async function cancelarLoteGeneracion(
  idProyecto: string,
  idLote: string,
  tokenCsrf?: string,
): Promise<LoteIA> {
  return solicitudAPI<LoteIA>(
    `/projects/${idProyecto}/ai-batches/${idLote}/cancel`,
    {
      method: "POST",
      tokenCsrf: tokenCsrf,
    },
  )
}

export async function crearSintesisLote(
  idProyecto: string,
  idLote: string,
  cargaUtil: {
    job_ids: string[]
    idempotency_key: string
  },
  tokenCsrf?: string,
): Promise<SintesisLote> {
  return solicitudAPI<SintesisLote>(
    `/projects/${idProyecto}/ai-batches/${idLote}/syntheses`,
    {
      method: "POST",
      body: JSON.stringify(cargaUtil),
      tokenCsrf: tokenCsrf,
    },
  )
}

export async function listarSintesisLotes(
  idProyecto: string,
  idLote: string,
): Promise<SintesisLote[]> {
  const respuestaAuxiliar = await solicitudAPI<{ items: SintesisLote[] }>(
    `/projects/${idProyecto}/ai-batches/${idLote}/syntheses`,
  )
  return respuestaAuxiliar.items
}

export async function obtenerSintesisLote(
  idProyecto: string,
  idLote: string,
  synthesisId: string,
): Promise<SintesisLote> {
  return solicitudAPI<SintesisLote>(
    `/projects/${idProyecto}/ai-batches/${idLote}/syntheses/${synthesisId}`,
  )
}

export async function cancelarSintesisLote(
  idProyecto: string,
  idLote: string,
  synthesisId: string,
  tokenCsrf?: string,
): Promise<SintesisLote> {
  return solicitudAPI<SintesisLote>(
    `/projects/${idProyecto}/ai-batches/${idLote}/syntheses/${synthesisId}/cancel`,
    {
      method: "POST",
      tokenCsrf: tokenCsrf,
    },
  )
}

export async function decidirSintesisLote(
  idProyecto: string,
  idLote: string,
  synthesisId: string,
  cargaUtil: {
    decision: "ACCEPTED" | "REJECTED"
    decision_key: string
    reason?: string
  },
  tokenCsrf?: string,
): Promise<SintesisLote> {
  return solicitudAPI<SintesisLote>(
    `/projects/${idProyecto}/ai-batches/${idLote}/syntheses/${synthesisId}/decision`,
    {
      method: "POST",
      body: JSON.stringify(cargaUtil),
      tokenCsrf: tokenCsrf,
    },
  )
}
