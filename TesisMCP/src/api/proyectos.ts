import { solicitudAPI } from "./cliente"
import type { PaginaProyectos, EstadoProyecto } from "./tipos"

export function listarProyectos(desplazamiento = 0, limiteLocal = 50): Promise<PaginaProyectos> {
  const consultaLocal = new URLSearchParams({ offset: String(desplazamiento), limit: String(limiteLocal) })
  return solicitudAPI<PaginaProyectos>(`/projects?${consultaLocal.toString()}`)
}

export function crearProyecto(
  nombre: string,
  titulo: string | undefined,
  tokenCsrf: string,
): Promise<EstadoProyecto> {
  return solicitudAPI<EstadoProyecto>("/projects", {
    method: "POST",
    tokenCsrf: tokenCsrf,
    body: JSON.stringify({ name: nombre, ...(titulo ? { title: titulo } : {}) }),
  })
}

export function obtenerProyecto(idProyecto: string): Promise<EstadoProyecto> {
  return solicitudAPI<EstadoProyecto>(`/projects/${encodeURIComponent(idProyecto)}`)
}

export function asignarAsesorProyecto(idProyecto: string, correo: string, tokenCsrf: string): Promise<{
  project_id: string
  advisor_id: number
  advisor_email: string
}> {
  return solicitudAPI(`/projects/${encodeURIComponent(idProyecto)}/advisor`, {
    method: "POST",
    tokenCsrf: tokenCsrf,
    body: JSON.stringify({ email: correo }),
  })
}

export type PreliminaresUTP = {
  universidad: string
  facultad: string
  carrera: string
  grado_optar: string
  tipo_documento: string
  autor_nombre: string
  asesor_nombre: string
  ciudad: string
  pais: string
  anio: string
  dedicatoria: string
  agradecimiento: string
  resumen: string
  palabras_clave: string[]
  abstract: string
  keywords: string[]
  titulo_tesis?: string
}

export function obtenerPreliminaresProyecto(idProyecto: string): Promise<PreliminaresUTP> {
  return solicitudAPI<PreliminaresUTP>(`/projects/${encodeURIComponent(idProyecto)}/preliminaries`)
}

export function actualizarPreliminaresProyecto(
  idProyecto: string,
  datos: Partial<PreliminaresUTP>,
  tokenCsrf: string,
): Promise<PreliminaresUTP> {
  return solicitudAPI<PreliminaresUTP>(`/projects/${encodeURIComponent(idProyecto)}/preliminaries`, {
    method: "PATCH",
    tokenCsrf,
    body: JSON.stringify(datos),
  })
}

export function generarResumenAbstractProyecto(
  idProyecto: string,
  guardar: boolean,
  tokenCsrf: string,
): Promise<{
  resumen: string
  palabras_clave: string[]
  abstract: string
  keywords: string[]
  provider: string
  model: string
}> {
  return solicitudAPI(`/projects/${encodeURIComponent(idProyecto)}/preliminaries/generate-abstract`, {
    method: "POST",
    tokenCsrf,
    body: JSON.stringify({ guardar }),
  })
}
