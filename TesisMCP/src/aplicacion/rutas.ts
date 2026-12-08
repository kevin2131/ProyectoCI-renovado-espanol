import { matchRoutes, type RouteObject } from "react-router"

/** Rutas de pantalla. La misma tabla sirve para resolver y renderizar el router. */
export const rutasPantalla: RouteObject[] = [
  { path: "/", id: "inicio" },
  { path: "/acceso", id: "acceso" },
  { path: "/cuenta/solicitar-restablecimiento", id: "cuenta_solicitar" },
  { path: "/cuenta/aceptar-invitacion", id: "cuenta_aceptar" },
  { path: "/cuenta/restablecer-contrasena", id: "cuenta_restablecer" },
  { path: "/proyectos", id: "proyectos" },
  { path: "/proyectos/:projectId", id: "inicio_proyecto" },
  { path: "/proyectos/:projectId/tesis", id: "tesis" },
  { path: "/proyectos/:projectId/tema", id: "tema" },
  { path: "/proyectos/:projectId/editor", id: "editor" },
  { path: "/proyectos/:projectId/fuentes", id: "fuentes" },
  { path: "/proyectos/:projectId/recorrido", id: "recorrido" },
  { path: "/proyectos/:projectId/revision", id: "revision" },
  { path: "/proyectos/:projectId/asesor", id: "asesor" },
  { path: "/proyectos/:projectId/ia", id: "ia" },
  { path: "/proyectos/:projectId/artefactos", id: "artefactos" },
  { path: "/apoyos/invitaciones/:invitationId", id: "apoyo" },
  { path: "/demostracion", id: "demostracion" },
  { path: "/preview-ui", id: "preview_ui" },
  { path: "*", id: "no_encontrada" },
]

export type IdRutaPantalla =
  | "inicio"
  | "acceso"
  | "cuenta_solicitar"
  | "cuenta_aceptar"
  | "cuenta_restablecer"
  | "proyectos"
  | "inicio_proyecto"
  | "tesis"
  | "tema"
  | "editor"
  | "fuentes"
  | "recorrido"
  | "revision"
  | "asesor"
  | "ia"
  | "artefactos"
  | "apoyo"
  | "demostracion"
  | "preview_ui"
  | "no_encontrada"

export function identificarRutaPantalla(ruta: string): {
  id: IdRutaPantalla
  projectId: string | null
  invitationId: string | null
} {
  const coincidencia = matchRoutes(rutasPantalla, { pathname: ruta })?.at(-1)
  const id = (coincidencia?.route.id ?? "no_encontrada") as IdRutaPantalla
  return {
    id,
    projectId: coincidencia?.params.projectId ?? null,
    invitationId: coincidencia?.params.invitationId ?? null,
  }
}

export type PantallaProyecto =
  | "tesis"
  | "tema"
  | "editor"
  | "fuentes"
  | "recorrido"
  | "revision"
  | "asesor"
  | "ia"
  | "artefactos"

export function rutaProyecto(projectId: string, pantalla: PantallaProyecto): string {
  return `/proyectos/${encodeURIComponent(projectId)}/${pantalla}`
}
