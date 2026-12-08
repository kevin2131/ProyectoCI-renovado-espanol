import { useCallback } from "react"
import type { Dispatch, SetStateAction } from "react"
import { ErrorAPI } from "../../api/cliente"
import { obtenerEstadoCapitulo } from "../../api/capitulos"
import { obtenerInstantaneaCapitulo, listarInstantaneasCapitulo, listarComentarios } from "../../api/revisiones"
import type {
  DetalleInstantaneaCapituloAPI,
  ResumenInstantaneaCapituloAPI,
  EstadoCapitulo,
  ComentarioRevision,
} from "../../api/tipos"
import type { Anclaje } from "./anclaje"

/**
 * Carga inicial de la revisión del asesor: estado del capítulo, snapshots con
 * el contrato real (el módulo legacy de demo en src/funcionalidades/ comparte
 * getChapterSnapshot/listChapterSnapshots con el contrato antiguo; aquí se
 * ajusta sin tocarlo), comentarios y detalle del snapshot enviado. Con guardia
 * de secuencia para descartar respuestas atrasadas.
 */
export function useCargaRevision(args: {
  idProyecto: string
  alNoAutorizado: () => void
  alPerderAcceso: () => void
  secuencia: { current: number }
  establecerEstado: Dispatch<SetStateAction<EstadoCapitulo | null>>
  establecerInstantaneas: Dispatch<SetStateAction<ResumenInstantaneaCapituloAPI[]>>
  establecerComentarios: Dispatch<SetStateAction<ComentarioRevision[]>>
  establecerDetalle: Dispatch<SetStateAction<DetalleInstantaneaCapituloAPI | null>>
  establecerAnclaje: Dispatch<SetStateAction<Anclaje | null>>
  establecerCargandoDatos: Dispatch<SetStateAction<boolean>>
  establecerError: Dispatch<SetStateAction<string | null>>
  establecerAviso: Dispatch<SetStateAction<string | null>>
}) {
  const {
    idProyecto,
    alNoAutorizado,
    alPerderAcceso,
    secuencia,
    establecerEstado,
    establecerInstantaneas,
    establecerComentarios,
    establecerDetalle,
    establecerAnclaje,
    establecerCargandoDatos,
    establecerError,
    establecerAviso,
  } = args

  const cargar = useCallback(
    async (n: number) => {
      const s = ++secuencia.current
      establecerCargandoDatos(true)
      establecerError(null)
      establecerAviso(null)
      establecerAnclaje(null)
      establecerDetalle(null)
      try {
        const [st, snaps, comunicaciones] = await Promise.all([
          obtenerEstadoCapitulo(idProyecto, n) as Promise<EstadoCapitulo>,
          listarInstantaneasCapitulo(idProyecto, n)
            .then((r) => r as unknown as ResumenInstantaneaCapituloAPI[])
            .catch(() => [] as ResumenInstantaneaCapituloAPI[]),
          listarComentarios(idProyecto, n).catch(() => [] as ComentarioRevision[]),
        ])
        if (s !== secuencia.current) return
        establecerEstado(st)
        establecerInstantaneas(snaps)
        establecerComentarios(comunicaciones)
        if (st.submitted_snapshot_id) {
          const det = (await obtenerInstantaneaCapitulo(idProyecto, n, st.submitted_snapshot_id)) as unknown as DetalleInstantaneaCapituloAPI
          if (s !== secuencia.current) return
          establecerDetalle(det)
        }
      } catch (causa) {
        if (s !== secuencia.current) return
        if (causa instanceof ErrorAPI && causa.status === 401) alNoAutorizado()
        else if (causa instanceof ErrorAPI && causa.status === 404) alPerderAcceso()
        establecerEstado(null)
        establecerError(causa instanceof Error ? causa.message : "Error al cargar los datos de revisión.")
      } finally {
        if (s === secuencia.current) establecerCargandoDatos(false)
      }
    },
    [idProyecto, alNoAutorizado, alPerderAcceso, secuencia],
  )

  return { cargar }
}
