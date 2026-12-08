import { solicitudAPI } from "./cliente"
import type {
  ProyectoPanelAsesor,
  DetalleInstantaneaCapituloAPI,
  DetalleInstantaneaCapitulo,
  ResumenInstantaneaCapituloAPI,
  ResumenInstantaneaCapitulo,
  EstadoCapitulo,
  ComentarioRevision,
  ContribucionApoyo,
  ContribucionApoyoProyecto,
  InvitacionApoyo,
  InformeCalidadCapitulo,
  NotaPrivadaAsesorCapitulo,
  RubricaAsesor,
} from "./tipos"

export function obtenerCalidadCapitulo(idProyecto: string, numeroCapitulo: number): Promise<InformeCalidadCapitulo> {
  return solicitudAPI<InformeCalidadCapitulo>(`/projects/${encodeURIComponent(idProyecto)}/chapters/${numeroCapitulo}/quality`)
}

export function solicitarEvaluacionCalidad(idProyecto: string, numeroCapitulo: number, tokenCsrf: string): Promise<{assessment_id: string; status: string}> {
  return solicitudAPI<{assessment_id: string; status: string}>(
    `/projects/${encodeURIComponent(idProyecto)}/chapters/${numeroCapitulo}/quality/assess`,
    { method: "POST", tokenCsrf, body: JSON.stringify({}) },
  )
}

export function obtenerPanelAsesor(): Promise<ProyectoPanelAsesor[]> {
  return solicitudAPI<ProyectoPanelAsesor[]>("/projects/advisor/dashboard")
}

export function enviarCapitulo(
  idProyecto: string,
  numeroCapitulo: number,
  tokenCsrf: string,
): Promise<Record<string, unknown>> {
  return solicitudAPI<Record<string, unknown>>(
    `/projects/${encodeURIComponent(idProyecto)}/chapters/${numeroCapitulo}/submit`,
    {
      method: "POST",
      tokenCsrf: tokenCsrf,
      body: JSON.stringify({}),
    },
  )
}

export function listarInstantaneasCapitulo(
  idProyecto: string,
  numeroCapitulo: number,
): Promise<ResumenInstantaneaCapitulo[]> {
  return solicitudAPI<ResumenInstantaneaCapitulo[]>(
    `/projects/${encodeURIComponent(idProyecto)}/chapters/${numeroCapitulo}/snapshots`,
  )
}

export function listarInstantaneasCapituloAPI(idProyecto: string, numeroCapitulo: number): Promise<ResumenInstantaneaCapituloAPI[]> {
  return solicitudAPI<ResumenInstantaneaCapituloAPI[]>(
    `/projects/${encodeURIComponent(idProyecto)}/chapters/${numeroCapitulo}/snapshots`,
  )
}

export function obtenerInstantaneaCapitulo(
  idProyecto: string,
  numeroCapitulo: number,
  idInstantanea: string,
): Promise<DetalleInstantaneaCapitulo> {
  return solicitudAPI<DetalleInstantaneaCapitulo>(
    `/projects/${encodeURIComponent(idProyecto)}/chapters/${numeroCapitulo}/snapshots/${encodeURIComponent(idInstantanea)}`,
  )
}

export function obtenerInstantaneaCapituloAPI(idProyecto: string, numeroCapitulo: number, idInstantanea: string): Promise<DetalleInstantaneaCapituloAPI> {
  return solicitudAPI<DetalleInstantaneaCapituloAPI>(
    `/projects/${encodeURIComponent(idProyecto)}/chapters/${numeroCapitulo}/snapshots/${encodeURIComponent(idInstantanea)}`,
  )
}

export function listarComentarios(
  idProyecto: string,
  numeroCapitulo: number,
  idInstantanea?: string,
): Promise<ComentarioRevision[]> {
  const consultaLocal = idInstantanea ? `?snapshot_id=${encodeURIComponent(idInstantanea)}` : ""
  return solicitudAPI<ComentarioRevision[]>(
    `/projects/${encodeURIComponent(idProyecto)}/chapters/${numeroCapitulo}/comments${consultaLocal}`,
  )
}

export function agregarComentario(
  idProyecto: string,
  numeroCapitulo: number,
  cargaUtil: {
    start_cp: number
    end_cp: number
    anchor_block_id?: string
    anchor_segment_index?: number
    anchor_start_cp?: number
    anchor_end_cp?: number
    selected_text: string
    body: string
    snapshot_id?: string
  },
  tokenCsrf: string,
): Promise<ComentarioRevision> {
  return solicitudAPI<ComentarioRevision>(
    `/projects/${encodeURIComponent(idProyecto)}/chapters/${numeroCapitulo}/comments`,
    {
      method: "POST",
      tokenCsrf: tokenCsrf,
      body: JSON.stringify(cargaUtil),
    },
  )
}

export function resolverComentario(
  idProyecto: string,
  idComentario: number,
  tokenCsrf: string,
): Promise<ComentarioRevision> {
  return solicitudAPI<ComentarioRevision>(
    `/projects/${encodeURIComponent(idProyecto)}/comments/${idComentario}/resolve`,
    {
      method: "POST",
      tokenCsrf: tokenCsrf,
      body: JSON.stringify({}),
    },
  )
}

export function enviarDecisionCapitulo(
  idProyecto: string,
  numeroCapitulo: number,
  accion: "REQUEST_CHANGES" | "APPROVE" | "REOPEN",
  motivo: string,
  tokenCsrf: string,
): Promise<EstadoCapitulo> {
  return solicitudAPI<EstadoCapitulo>(
    `/projects/${encodeURIComponent(idProyecto)}/chapters/${numeroCapitulo}/decision`,
    {
      method: "POST",
      tokenCsrf: tokenCsrf,
      body: JSON.stringify({ action: accion, reason: motivo }),
    },
  )
}

export function listarInvitacionesApoyo(
  idProyecto: string,
): Promise<{ items: InvitacionApoyo[] }> {
  return solicitudAPI<{ items: InvitacionApoyo[] }>(
    `/projects/${encodeURIComponent(idProyecto)}/support-invitations`,
  )
}

export function crearInvitacionApoyo(
  idProyecto: string,
  cargaUtil: {
    invited_email: string
    task_id: string
    task_instructions: string
    source_ids?: string[]
    ttl_hours?: number
  },
  tokenCsrf: string,
): Promise<InvitacionApoyo> {
  return solicitudAPI<InvitacionApoyo>(
    `/projects/${encodeURIComponent(idProyecto)}/support-invitations`,
    {
      method: "POST",
      tokenCsrf: tokenCsrf,
      body: JSON.stringify(cargaUtil),
    },
  )
}

export function revocarInvitacionApoyo(
  idProyecto: string,
  idInvitacion: string,
  tokenCsrf: string,
): Promise<Record<string, unknown>> {
  return solicitudAPI<Record<string, unknown>>(
    `/projects/${encodeURIComponent(idProyecto)}/support-invitations/${encodeURIComponent(idInvitacion)}/revoke`,
    {
      method: "POST",
      tokenCsrf: tokenCsrf,
      body: JSON.stringify({}),
    },
  )
}

export function listarContribucionesApoyo(
  idProyecto: string,
  idInvitacion: string,
): Promise<{ items: ContribucionApoyo[] }> {
  return solicitudAPI<{ items: ContribucionApoyo[] }>(
    `/projects/${encodeURIComponent(idProyecto)}/support-invitations/${encodeURIComponent(idInvitacion)}/contributions`,
  )
}

export function listarTodasContribucionesProyecto(
  idProyecto: string,
): Promise<{ items: ContribucionApoyoProyecto[] }> {
  return solicitudAPI<{ items: ContribucionApoyoProyecto[] }>(
    `/projects/${encodeURIComponent(idProyecto)}/support-contributions`,
  )
}

export function obtenerNotaAsesorCapitulo(
  idProyecto: string,
  numeroCapitulo: number,
): Promise<NotaPrivadaAsesorCapitulo> {
  return solicitudAPI<NotaPrivadaAsesorCapitulo>(
    `/projects/${encodeURIComponent(idProyecto)}/chapters/${numeroCapitulo}/advisor-note`,
  )
}

export function guardarNotaAsesorCapitulo(
  idProyecto: string,
  numeroCapitulo: number,
  rubric: RubricaAsesor,
  private_note: string,
  tokenCsrf: string,
): Promise<NotaPrivadaAsesorCapitulo> {
  return solicitudAPI<NotaPrivadaAsesorCapitulo>(
    `/projects/${encodeURIComponent(idProyecto)}/chapters/${numeroCapitulo}/advisor-note`,
    {
      method: "PUT",
      tokenCsrf,
      body: JSON.stringify({ rubric, private_note }),
    },
  )
}
