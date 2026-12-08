import { solicitudAPI } from "./cliente"
import type {
  EjecucionesTareasPersonalizadas,
  PromptVigente,
  EntradaPublicacionRecorrido,
  EntradaRestauracionRecorrido,
  CargaGuardarPaso,
  EntradaBorradorRecorrido,
  EstadoRecorrido,
  EntradaEjecucionTareaRecorrido,
  ResultadoValidacionRecorrido,
} from "./tipos"

export function obtenerEstadoRecorrido(idProyecto: string): Promise<EstadoRecorrido> {
  return solicitudAPI<EstadoRecorrido>(`/projects/${encodeURIComponent(idProyecto)}/workflow`)
}

export function actualizarBorradorRecorrido(
  idProyecto: string,
  cargaUtil: EntradaBorradorRecorrido,
  tokenCsrf: string,
): Promise<EstadoRecorrido> {
  return solicitudAPI<EstadoRecorrido>(
    `/projects/${encodeURIComponent(idProyecto)}/workflow/draft`,
    {
      method: "PUT",
      tokenCsrf: tokenCsrf,
      body: JSON.stringify(cargaUtil),
    },
  )
}

export function validarBorradorRecorrido(
  idProyecto: string,
  tokenCsrf: string,
): Promise<ResultadoValidacionRecorrido> {
  return solicitudAPI<ResultadoValidacionRecorrido>(
    `/projects/${encodeURIComponent(idProyecto)}/workflow/validate`,
    {
      method: "POST",
      tokenCsrf: tokenCsrf,
      body: JSON.stringify({}),
    },
  )
}

export function publicarBorradorRecorrido(
  idProyecto: string,
  cargaUtil: EntradaPublicacionRecorrido,
  tokenCsrf: string,
): Promise<EstadoRecorrido> {
  return solicitudAPI<EstadoRecorrido>(
    `/projects/${encodeURIComponent(idProyecto)}/workflow/publish`,
    {
      method: "POST",
      tokenCsrf: tokenCsrf,
      body: JSON.stringify(cargaUtil),
    },
  )
}

export function restaurarVersionRecorrido(
  idProyecto: string,
  cargaUtil: EntradaRestauracionRecorrido,
  tokenCsrf: string,
): Promise<EstadoRecorrido> {
  return solicitudAPI<EstadoRecorrido>(
    `/projects/${encodeURIComponent(idProyecto)}/workflow/restore`,
    {
      method: "POST",
      tokenCsrf: tokenCsrf,
      body: JSON.stringify(cargaUtil),
    },
  )
}

export function obtenerPromptVigente(idProyecto: string, idTarea: string): Promise<PromptVigente> {
  return solicitudAPI<PromptVigente>(
    `/projects/${encodeURIComponent(idProyecto)}/workflow/tasks/${encodeURIComponent(idTarea)}/prompt`,
  )
}

export function actualizarPromptVigente(
  idProyecto: string,
  idTarea: string,
  cargaUtil: { prompt_text?: string; reset_to_default?: boolean },
  tokenCsrf: string,
): Promise<PromptVigente> {
  return solicitudAPI<PromptVigente>(
    `/projects/${encodeURIComponent(idProyecto)}/workflow/tasks/${encodeURIComponent(idTarea)}/prompt`,
    {
      method: "PUT",
      tokenCsrf,
      body: JSON.stringify(cargaUtil),
    },
  )
}

export function ejecutarTareaPersonalizadaRecorrido(
  idProyecto: string,
  idTarea: string,
  cargaUtil: EntradaEjecucionTareaRecorrido,
  tokenCsrf: string,
): Promise<Record<string, unknown>> {
  return solicitudAPI<Record<string, unknown>>(
    `/projects/${encodeURIComponent(idProyecto)}/workflow/tasks/${encodeURIComponent(idTarea)}/execute`,
    {
      method: "POST",
      tokenCsrf: tokenCsrf,
      body: JSON.stringify(cargaUtil),
    },
  )
}

export function obtenerEjecucionesTareaPersonalizada(
  idProyecto: string,
  idTarea: string,
  numeroVersionRecorrido?: number,
): Promise<EjecucionesTareasPersonalizadas> {
  const consultaLocal = numeroVersionRecorrido !== undefined ? `?workflow_version_no=${numeroVersionRecorrido}` : ""
  return solicitudAPI<EjecucionesTareasPersonalizadas>(
    `/projects/${encodeURIComponent(idProyecto)}/workflow/tasks/${encodeURIComponent(idTarea)}/executions${consultaLocal}`,
  )
}

export function guardarPaso(
  idProyecto: string,
  codigoPaso: string,
  cargaUtil: CargaGuardarPaso,
  tokenCsrf: string,
): Promise<Record<string, unknown>> {
  return solicitudAPI<Record<string, unknown>>(
    `/projects/${encodeURIComponent(idProyecto)}/steps/${encodeURIComponent(codigoPaso)}`,
    {
      method: "PUT",
      tokenCsrf: tokenCsrf,
      body: JSON.stringify(cargaUtil),
    },
  )
}
