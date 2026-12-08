import { useCallback } from "react"
import type { Dispatch, SetStateAction } from "react"
import { ErrorAPI } from "../../api/cliente"
import {
  obtenerDocumentoCapitulo,
  obtenerEstadoCapitulo,
} from "../../api/capitulos"
import {
  listarInstantaneasCapituloAPI,
  listarComentarios,
} from "../../api/revisiones"
import type {
  DocumentoCapitulo,
  DetalleInstantaneaCapituloAPI,
  ResumenInstantaneaCapituloAPI,
  EstadoCapitulo,
  ArbolContenidoCapitulo,
  ComentarioRevision,
} from "../../api/tipos"
import { motivoDocumentoNoAdmitido } from "../documento_editor"
import { leerBorradorLocal, limpiarBorradorLocal } from "./persistenciaLocal"
import type {
  CapituloCargado,
  ModoDocumento,
  GuardadoPendiente,
  CitaParaGuardar,
} from "./tipos"

/**
 * Carga de un capítulo del editor: estado + documento + versiones (snapshots
 * con el contrato real) + comentarios, con guardia de secuencia para descartar
 * respuestas atrasadas. Devuelve callbacks estables con las mismas
 * dependencias que tenía la versión monolítica de VistaEditor, de modo que el
 * efecto de carga se comporta exactamente igual.
 */
export function useCargaCapitulo(args: {
  idProyecto: string
  alNoAutorizado: () => void
  alPerderAcceso: () => void
  secuenciaCarga: { current: number }
  establecerCargando: Dispatch<SetStateAction<boolean>>
  establecerError: Dispatch<SetStateAction<string | null>>
  establecerAviso: Dispatch<SetStateAction<string | null>>
  establecerPendiente: Dispatch<SetStateAction<GuardadoPendiente | null>>
  establecerEscrituraBloqueada: Dispatch<SetStateAction<boolean>>
  establecerDocumentoServidor: Dispatch<SetStateAction<DocumentoCapitulo | null>>
  establecerDetalleInstantanea: Dispatch<SetStateAction<DetalleInstantaneaCapituloAPI | null>>
  establecerModoDocumento: Dispatch<SetStateAction<ModoDocumento>>
  establecerCargado: Dispatch<SetStateAction<CapituloCargado | null>>
  establecerBorrador: Dispatch<SetStateAction<ArbolContenidoCapitulo | null>>
  establecerCitasLocales: Dispatch<SetStateAction<CitaParaGuardar[] | null>>
  establecerInstantaneas: Dispatch<SetStateAction<ResumenInstantaneaCapituloAPI[]>>
  establecerComentarios: Dispatch<SetStateAction<ComentarioRevision[]>>
}) {
  const {
    idProyecto,
    alNoAutorizado,
    alPerderAcceso,
    secuenciaCarga,
    establecerCargando,
    establecerError,
    establecerAviso,
    establecerPendiente,
    establecerEscrituraBloqueada,
    establecerDocumentoServidor,
    establecerDetalleInstantanea,
    establecerModoDocumento,
    establecerCargado,
    establecerBorrador,
    establecerCitasLocales,
    establecerInstantaneas,
    establecerComentarios,
  } = args

  const cargarComentarios = useCallback(
    async (capitulo: number) => {
      const resumen = await listarInstantaneasCapituloAPI(idProyecto, capitulo)
      const base = await listarComentarios(idProyecto, capitulo)
      const detalle = await Promise.allSettled(
        resumen.map((s) => listarComentarios(idProyecto, capitulo, s.id)),
      )
      const porSnapshot = detalle
        .map((r) =>
          r.status === "fulfilled"
            ? (r as PromiseFulfilledResult<ComentarioRevision[]>).value
            : [],
        )
        .flat()
      const vistos = new Set(porSnapshot.map((c) => c.comment_id))
      return {
        snapshots: resumen,
        comentarios: [
          ...base.filter((c) => !vistos.has(c.comment_id)),
          ...porSnapshot,
        ],
      }
    },
    [idProyecto],
  )

  const cargarCapitulo = useCallback(
    async (numero: number) => {
      const secuencia = ++secuenciaCarga.current
      establecerCargando(true)
      establecerError(null)
      establecerAviso(null)
      establecerPendiente(null)
      establecerEscrituraBloqueada(false)
      establecerDocumentoServidor(null)
      establecerDetalleInstantanea(null)
      establecerModoDocumento("borrador")
      try {
        const [estadoLocal, documentoLocal, versiones] = await Promise.all([
          obtenerEstadoCapitulo(idProyecto, numero) as Promise<EstadoCapitulo>,
          obtenerDocumentoCapitulo(
            idProyecto,
            numero,
          ) as Promise<DocumentoCapitulo>,
          cargarComentarios(numero),
        ])
        if (secuencia !== secuenciaCarga.current) return
        if (
          estadoLocal.chapter_no !== numero ||
          documentoLocal.chapter_no !== numero
        ) {
          throw new Error("El backend respondió con otro capítulo.")
        }
        const incompatibleLocal = motivoDocumentoNoAdmitido(documentoLocal)
        establecerCargado({ estado: estadoLocal, documento: documentoLocal })
        const borradorPersistido = !incompatibleLocal
          ? leerBorradorLocal(idProyecto, numero)
          : null
        const coincideVersion =
          borradorPersistido !== null &&
          borradorPersistido.document_version ===
            documentoLocal.document_version &&
          borradorPersistido.revision_id ===
            (documentoLocal.revision_id ?? null)
        if (coincideVersion && borradorPersistido) {
          establecerBorrador(structuredClone(borradorPersistido.borrador))
          establecerCitasLocales(
            borradorPersistido.citasLocales
              ? structuredClone(borradorPersistido.citasLocales)
              : null,
          )
          establecerAviso("Se restauraron tus cambios locales sin guardar.")
        } else {
          if (borradorPersistido) limpiarBorradorLocal(idProyecto, numero)
          establecerBorrador(
            incompatibleLocal
              ? null
              : structuredClone(documentoLocal.content_tree),
          )
          establecerCitasLocales(null)
        }
        establecerInstantaneas(versiones.snapshots)
        establecerComentarios(versiones.comentarios)
        if (incompatibleLocal) establecerError(incompatibleLocal)
      } catch (causa) {
        if (secuencia !== secuenciaCarga.current) return
        if (causa instanceof ErrorAPI && causa.status === 401) alNoAutorizado()
        if (causa instanceof ErrorAPI && causa.status === 404) alPerderAcceso()
        establecerCargado(null)
        establecerBorrador(null)
        establecerError(
          causa instanceof Error
            ? causa.message
            : "No se pudo cargar el capítulo.",
        )
      } finally {
        if (secuencia === secuenciaCarga.current) establecerCargando(false)
      }
    },
    [
      idProyecto,
      alNoAutorizado,
      alPerderAcceso,
      cargarComentarios,
      secuenciaCarga,
    ],
  )

  return { cargarComentarios, cargarCapitulo }
}
