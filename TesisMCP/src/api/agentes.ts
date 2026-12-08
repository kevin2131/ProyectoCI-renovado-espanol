import { solicitudAPI } from "./cliente"

export type EntornoEjecucionAgente = "ANTIGRAVITY_CLI" | "CODEX_CLI" | "OPENCODE_CLI"

export type ConexionAgente = {
  id: string
  project_id: string
  name: string
  runtime: EntornoEjecucionAgente
  created_at: string
  expires_at: string
  last_seen_at: string | null
  revoked_at: string | null
  active: boolean
}

export type ConexionAgenteCreada = ConexionAgente & {
  connector_token: string
  mcp_token: string
  credentials_shown_once: true
}

export function listarConexionesAgente(idProyecto: string): Promise<{ items: ConexionAgente[] }> {
  return solicitudAPI(`/integrations/agents?project_id=${encodeURIComponent(idProyecto)}`)
}

export function crearConexionAgente(
  idProyecto: string,
  nombre: string,
  tokenCsrf: string,
  runtime: EntornoEjecucionAgente = "ANTIGRAVITY_CLI",
): Promise<ConexionAgenteCreada> {
  return solicitudAPI("/integrations/agents", {
    method: "POST",
    tokenCsrf: tokenCsrf,
    body: JSON.stringify({
      project_id: idProyecto,
      name: nombre,
      runtime,
    }),
  })
}

export function revocarConexionAgente(
  idConexion: string,
  tokenCsrf: string,
): Promise<ConexionAgente> {
  return solicitudAPI(`/integrations/agents/${encodeURIComponent(idConexion)}`, {
    method: "DELETE",
    tokenCsrf: tokenCsrf,
  })
}
