import { descargarAPI, solicitudAPI } from "./cliente"
import type { EspacioApoyo } from "./tipos"

export function aceptarInvitacionApoyo(
  idInvitacion: string,
  inviteToken: string,
  tokenCsrf: string,
): Promise<Record<string, unknown>> {
  return solicitudAPI<Record<string, unknown>>(
    `/projects/support-invitations/${encodeURIComponent(idInvitacion)}/accept`,
    { method: "POST", tokenCsrf: tokenCsrf, body: JSON.stringify({ invite_token: inviteToken }) },
  )
}

export function obtenerEspacioApoyo(idInvitacion: string): Promise<EspacioApoyo> {
  return solicitudAPI<EspacioApoyo>(
    `/projects/support-invitations/${encodeURIComponent(idInvitacion)}/workspace`,
  )
}

export function enviarContribucionApoyo(
  idInvitacion: string,
  cargaUtil: { response_text: string; source_excerpt_ids: number[]; idempotency_key: string },
  tokenCsrf: string,
): Promise<{ contribution_id: string; created_at: string }> {
  return solicitudAPI(
    `/projects/support-invitations/${encodeURIComponent(idInvitacion)}/contributions`,
    { method: "POST", tokenCsrf: tokenCsrf, body: JSON.stringify(cargaUtil) },
  )
}

export function descargarFuenteApoyo(
  idInvitacion: string,
  idFuente: string,
): Promise<{ blob: Blob; filename?: string }> {
  return descargarAPI(
    `/projects/support-invitations/${encodeURIComponent(idInvitacion)}/sources/${encodeURIComponent(idFuente)}/file`,
  )
}
