import {
  obtenerInstantaneaCapituloAPI,
  resolverComentario,
} from "../../api/revisiones"
import type { ComentarioRevision } from "../../api/tipos"
import type { ContextoEditor, ModoDocumento } from "./tipos"

/**
 * Cambio de modo del documento: borrador editable, versión enviada al asesor
 * o snapshot histórico (solo lectura). Los modos no borrador cargan el
 * detalle del snapshot con el contrato real del backend.
 */
export async function abrirModo(
  contexto: ContextoEditor,
  modo: ModoDocumento,
  idInstantanea?: string,
) {
  if (
    modo === contexto.modoDocumento &&
    !idInstantanea &&
    modo !== "instantanea"
  )
    return
  if (modo === "borrador") {
    contexto.establecerModoDocumento("borrador")
    contexto.establecerDetalleInstantanea(null)
    contexto.establecerAviso(null)
    contexto.establecerError(null)
    return
  }
  if (!contexto.cargado || contexto.numeroCapitulo === null) return
  const objetivo =
    modo === "enviado"
      ? contexto.cargado.estado.submitted_snapshot_id
      : modo === "instantanea"
        ? (idInstantanea ?? contexto.instantaneas[0]?.id ?? null)
        : null
  if (!objetivo) {
    contexto.establecerDetalleInstantanea(null)
    contexto.establecerModoDocumento(modo)
    contexto.establecerAviso(null)
    contexto.establecerError(null)
    return
  }
  contexto.establecerCargandoVersion(true)
  contexto.establecerError(null)
  try {
    const detalle = await obtenerInstantaneaCapituloAPI(
      contexto.proyecto.project_id,
      contexto.numeroCapitulo,
      objetivo,
    )
    contexto.establecerDetalleInstantanea(detalle)
    contexto.establecerModoDocumento(modo)
  } catch (causa) {
    contexto.establecerError(
      causa instanceof Error ? causa.message : "No se pudo cargar la versión.",
    )
  } finally {
    contexto.establecerCargandoVersion(false)
  }
}

/** Marca una observación como atendida (solo el rol asesor puede hacerlo). */
export async function resolverObservacion(
  contexto: ContextoEditor,
  c: ComentarioRevision,
) {
  if (
    !contexto.proyecto.permissions.can_review_chapters ||
    contexto.resolviendoId !== null
  )
    return
  contexto.establecerResolviendoId(c.comment_id)
  try {
    const actualizado = await resolverComentario(
      contexto.proyecto.project_id,
      c.comment_id,
      contexto.tokenCsrf,
    )
    contexto.establecerComentarios((lista) =>
      lista.map((elemento) =>
        elemento.comment_id === actualizado.comment_id
          ? { ...elemento, status: actualizado.status }
          : elemento,
      ),
    )
  } catch (causa) {
    contexto.establecerError(
      causa instanceof Error
        ? causa.message
        : "No se pudo resolver la observación.",
    )
  } finally {
    contexto.establecerResolviendoId(null)
  }
}
