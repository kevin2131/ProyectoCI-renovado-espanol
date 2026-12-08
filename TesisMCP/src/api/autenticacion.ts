import { solicitudAPI } from "./cliente"
import type { RespuestaSesion, UsuarioSesion } from "./tipos"

export function obtenerSesion(): Promise<RespuestaSesion> {
  return solicitudAPI<RespuestaSesion>("/auth/session/")
}

export function iniciarSesion(correo: string, contrasena: string, tokenCsrf: string): Promise<RespuestaSesion> {
  return solicitudAPI<RespuestaSesion>("/auth/login/", {
    method: "POST",
    tokenCsrf: tokenCsrf,
    body: JSON.stringify({ email: correo, password: contrasena }),
  })
}

export function registrarCuenta(nombre: string, correo: string, contrasena: string, tokenCsrf: string): Promise<RespuestaSesion> {
  return solicitudAPI<RespuestaSesion>("/auth/register/", {
    method: "POST",
    tokenCsrf,
    body: JSON.stringify({ display_name: nombre, email: correo, password: contrasena }),
  })
}

export function cerrarSesion(tokenCsrf: string): Promise<{ authenticated: false }> {
  return solicitudAPI<{ authenticated: false }>("/auth/logout/", {
    method: "POST",
    tokenCsrf: tokenCsrf,
  })
}

export interface ResultadoVerificacionInvitacion {
  valida: boolean
  correo?: string
}

export type EstadoEntregaInvitacion = "PENDING" | "PROCESSING" | "SENT" | "FAILED" | "CANCELLED" | "SKIPPED"

export interface ResultadoRevocacionInvitacion {
  invitacion_id: string
  estado: "REVOCADA" | "EXPIRADA"
  estado_entrega: EstadoEntregaInvitacion | null
}

export interface ResultadoCreacionInvitacion {
  invitacion_id: string
  correo: string
  expira_en: string
  estado_entrega: "PENDING"
  detail: string
}

export function crearInvitacionCuenta(correo: string, tokenCsrf: string): Promise<ResultadoCreacionInvitacion> {
  return solicitudAPI<ResultadoCreacionInvitacion>("/auth/invitaciones/", {
    method: "POST",
    tokenCsrf,
    body: JSON.stringify({ correo }),
  })
}

export function revocarInvitacionCuenta(
  invitacionId: number,
  tokenCsrf: string,
): Promise<ResultadoRevocacionInvitacion> {
  return solicitudAPI<ResultadoRevocacionInvitacion>(`/auth/invitaciones/${invitacionId}/revocar/`, {
    method: "POST",
    tokenCsrf,
  })
}

export function verificarInvitacionCuenta(token: string, tokenCsrf: string): Promise<ResultadoVerificacionInvitacion> {
  return solicitudAPI<ResultadoVerificacionInvitacion>("/auth/invitaciones/verificar/", {
    method: "POST",
    tokenCsrf,
    body: JSON.stringify({ token }),
  })
}

export function aceptarInvitacionCuenta(
  token: string,
  nombreVisible: string,
  contrasena: string,
  tokenCsrf: string,
): Promise<{ creada: true }> {
  return solicitudAPI<{ creada: true }>("/auth/invitaciones/aceptar/", {
    method: "POST",
    tokenCsrf,
    body: JSON.stringify({ token, nombre_visible: nombreVisible, contrasena }),
  })
}

export function solicitarRestablecimiento(correo: string, tokenCsrf: string): Promise<{ detail: string }> {
  return solicitudAPI<{ detail: string }>("/auth/recuperacion/solicitar/", {
    method: "POST",
    tokenCsrf,
    body: JSON.stringify({ correo }),
  })
}

export function confirmarRestablecimiento(
  uid: string,
  token: string,
  contrasena: string,
  tokenCsrf: string,
): Promise<{ actualizada: true }> {
  return solicitudAPI<{ actualizada: true }>("/auth/recuperacion/confirmar/", {
    method: "POST",
    tokenCsrf,
    body: JSON.stringify({ uid, token, contrasena }),
  })
}

export interface ProveedorLLMDisponible {
  id: string
  label: string
  default_model: string
  models: string[]
  requires_base_url: boolean
}

export interface EstadoApiKeyIA {
  configured: boolean
  provider: string
  model: string
  base_url?: string
  key_hint: string | null
  updated_at: string | null
  available_models: string[]
  available_providers?: ProveedorLLMDisponible[]
}

export function obtenerEstadoApiKeyIA(): Promise<EstadoApiKeyIA> {
  return solicitudAPI<EstadoApiKeyIA>("/auth/llm-key/")
}

export function guardarApiKeyIA(
  payload: { provider?: string; model: string; api_key?: string; base_url?: string },
  tokenCsrf: string,
): Promise<EstadoApiKeyIA> {
  return solicitudAPI<EstadoApiKeyIA>("/auth/llm-key/", {
    method: "PUT",
    tokenCsrf,
    body: JSON.stringify(payload),
  })
}

export function listarModelosApiKeyIA(
  payload: { provider: string; api_key?: string; base_url?: string },
  tokenCsrf: string,
): Promise<{ provider: string; models: string[]; source: string }> {
  return solicitudAPI<{ provider: string; models: string[]; source: string }>("/auth/llm-key/models", {
    method: "POST",
    tokenCsrf,
    body: JSON.stringify(payload),
  })
}

export function eliminarApiKeyIA(tokenCsrf: string): Promise<EstadoApiKeyIA> {
  return solicitudAPI<EstadoApiKeyIA>("/auth/llm-key/", {
    method: "DELETE",
    tokenCsrf,
  })
}

export function actualizarPerfilUsuario(
  carga: { display_name?: string; current_password?: string; new_password?: string },
  tokenCsrf: string,
): Promise<{ user: UsuarioSesion; password_updated: boolean }> {
  return solicitudAPI<{ user: UsuarioSesion; password_updated: boolean }>("/auth/profile/", {
    method: "PATCH",
    tokenCsrf,
    body: JSON.stringify(carga),
  })
}
