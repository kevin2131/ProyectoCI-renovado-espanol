import type { Dispatch, SetStateAction } from "react"
import { ErrorAPI } from "../../api/cliente"
import { agregarComentario, enviarDecisionCapitulo, obtenerInstantaneaCapitulo, listarComentarios, resolverComentario } from "../../api/revisiones"
import type {
  DetalleInstantaneaCapituloAPI,
  ResumenInstantaneaCapituloAPI,
  EstadoCapitulo,
  ComentarioRevision,
} from "../../api/tipos"
import type { Anclaje } from "./anclaje"
import { etiquetaEstadoCapitulo } from "./etiquetas"

/**
 * Contexto del render vigente de la revisión del asesor: lecturas actuales y
 * setters estables; las acciones lo reciben explícito, con la misma semántica
 * de cierre que tenía la versión monolítica.
 */
export interface ContextoRevision {
  idProyecto: string
  capituloNo: number
  tokenCsrf: string
  procesando: string | null
  motivo: string
  anclaje: Anclaje | null
  establecerEstado: Dispatch<SetStateAction<EstadoCapitulo | null>>
  establecerDetalle: Dispatch<SetStateAction<DetalleInstantaneaCapituloAPI | null>>
  establecerComentarios: Dispatch<SetStateAction<ComentarioRevision[]>>
  establecerAnclaje: Dispatch<SetStateAction<Anclaje | null>>
  establecerProcesando: Dispatch<SetStateAction<string | null>>
  establecerError: Dispatch<SetStateAction<string | null>>
  establecerAviso: Dispatch<SetStateAction<string | null>>
  establecerMotivo: Dispatch<SetStateAction<string>>
  alNoAutorizado: () => void
  alPerderAcceso: () => void
  alActualizarCsrf: () => Promise<void>
  alRefrescar: () => Promise<void>
}

/** Abre un snapshot del historial y sus comentarios asociados. */
export async function abrirVersionEnviada(contexto: ContextoRevision, s: ResumenInstantaneaCapituloAPI) {
  contexto.establecerError(null)
  contexto.establecerAnclaje(null)
  contexto.establecerProcesando(`version:${s.id}`)
  try {
    const det = (await obtenerInstantaneaCapitulo(contexto.idProyecto, contexto.capituloNo, s.id)) as unknown as DetalleInstantaneaCapituloAPI
    contexto.establecerDetalle(det)
    contexto.establecerComentarios(await listarComentarios(contexto.idProyecto, contexto.capituloNo, s.id).catch(() => []))
  } catch (causa) {
    contexto.establecerError(causa instanceof Error ? causa.message : "No se pudo cargar la versión.")
  } finally {
    contexto.establecerProcesando(null)
  }
}

/** Registra la observación anclada al snapshot vigente (start_cp/end_cp en
 * puntos de código Unicode). */
export async function registrarObservacion(contexto: ContextoRevision) {
  const anclaje = contexto.anclaje
  if (!anclaje) return
  const cuerpo = (contexto.motivo || "").trim()
  if (!cuerpo) {
    contexto.establecerError("Escribe el contenido de la observación antes de registrarla.")
    return
  }
  contexto.establecerProcesando("comentario")
  contexto.establecerError(null)
  try {
    const creado = await agregarComentario(contexto.idProyecto, contexto.capituloNo, {
      start_cp: anclaje.start_cp,
      end_cp: anclaje.end_cp,
      selected_text: anclaje.selected_text,
      body: cuerpo,
      snapshot_id: anclaje.snapshot_id,
    }, contexto.tokenCsrf)
    contexto.establecerComentarios((lista) => [...lista, creado])
    contexto.establecerAnclaje(null)
    contexto.establecerMotivo("")
    contexto.establecerAviso("Observación registrada sobre la versión enviada.")
  } catch (c2) {
    if (c2 instanceof ErrorAPI && c2.status === 401) contexto.alNoAutorizado()
    else if (c2 instanceof ErrorAPI && c2.status === 404) contexto.alPerderAcceso()
    else contexto.establecerError(c2 instanceof Error ? c2.message : "No se pudo registrar la observación.")
  } finally {
    contexto.establecerProcesando(null)
  }
}

/** Decisión del asesor sobre el capítulo (cambios / aprobar / reabrir). */
export async function decidirCapitulo(contexto: ContextoRevision, accion: "REQUEST_CHANGES" | "APPROVE" | "REOPEN") {
  contexto.establecerProcesando(accion)
  contexto.establecerError(null)
  try {
    const nuevo = await enviarDecisionCapitulo(contexto.idProyecto, contexto.capituloNo, accion, contexto.motivo, contexto.tokenCsrf)
    contexto.establecerEstado(nuevo)
    contexto.establecerMotivo("")
    contexto.establecerAviso(`Decisión registrada: ${etiquetaEstadoCapitulo(nuevo.status)}.`)
    await contexto.alRefrescar()
  } catch (c2) {
    if (c2 instanceof ErrorAPI && c2.status === 401) contexto.alNoAutorizado()
    else if (c2 instanceof ErrorAPI && c2.status === 404) contexto.alPerderAcceso()
    else if (c2 instanceof ErrorAPI && c2.kind === "csrf") {
      try { await contexto.alActualizarCsrf() } catch { /* conservar estado */ }
      contexto.establecerError("Falló la protección CSRF. Vuelve a intentar la decisión.")
    } else contexto.establecerError(c2 instanceof Error ? c2.message : "No se pudo registrar la decisión.")
  } finally {
    contexto.establecerProcesando(null)
  }
}

/** Marca una observación como atendida (RESOLVED). */
export async function resolverComentarioAsesor(contexto: ContextoRevision, c: ComentarioRevision) {
  if (contexto.procesando !== null) return
  contexto.establecerProcesando(`resolver:${c.comment_id}`)
  contexto.establecerError(null)
  try {
    const r = await resolverComentario(contexto.idProyecto, c.comment_id, contexto.tokenCsrf)
    contexto.establecerComentarios((lista) =>
      lista.map((elemento) => (elemento.comment_id === r.comment_id ? { ...elemento, status: r.status } : elemento)),
    )
  } catch (c2) {
    contexto.establecerError(c2 instanceof Error ? c2.message : "No se pudo resolver la observación.")
  } finally {
    contexto.establecerProcesando(null)
  }
}
