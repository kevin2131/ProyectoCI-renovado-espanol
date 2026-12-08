import type { Dispatch, SetStateAction } from "react"
import type { EntradaGuardarCapitulo } from "../../api/capitulos"
import type {
  ArbolContenidoCapitulo,
  DocumentoCapitulo,
  DetalleInstantaneaCapituloAPI,
  ResumenInstantaneaCapituloAPI,
  EstadoCapitulo,
  ResumenProyecto,
  ComentarioRevision,
} from "../../api/tipos"

export type CapituloCargado = {
  estado: EstadoCapitulo
  documento: DocumentoCapitulo
}
export type ModoDocumento = "borrador" | "enviado" | "instantanea"
export type CitaParaGuardar = EntradaGuardarCapitulo["citations"][number]
export type GuardadoPendiente = EntradaGuardarCapitulo

/**
 * Contexto de una renderización del editor: lecturas del render actual más
 * setters estables. Las acciones (guardado, versiones, observaciones) lo
 * reciben como parámetro explícito para mantener la lógica en archivos
 * separados del JSX, con la misma semántica de cierre que tenía la versión
 * monolítica (el objeto se construye en el render vigente y se consume en el
 * momento del evento, sin valores retardados).
 */
export interface ContextoEditor {
  proyecto: ResumenProyecto
  tokenCsrf: string
  numeroCapitulo: number | null
  cargado: CapituloCargado | null
  borrador: ArbolContenidoCapitulo | null
  pendiente: GuardadoPendiente | null
  /** Citas agregadas o retiradas localmente; null = el manifiesto del documento cargado. */
  citasLocales: CitaParaGuardar[] | null
  ocupado: boolean
  editable: boolean
  necesitaGuardado: boolean
  tieneTrabajoLocal: boolean
  modoDocumento: ModoDocumento
  instantaneas: ResumenInstantaneaCapituloAPI[]
  resolviendoId: number | null
  secuenciaCarga: { current: number }
  cargarCapitulo: (numero: number) => Promise<void>
  alNoAutorizado: () => void
  alPerderAcceso: () => void
  alActualizarCsrf: () => Promise<void>
  establecerCargado: Dispatch<SetStateAction<CapituloCargado | null>>
  establecerBorrador: Dispatch<SetStateAction<ArbolContenidoCapitulo | null>>
  establecerPendiente: Dispatch<SetStateAction<GuardadoPendiente | null>>
  establecerEscrituraBloqueada: Dispatch<SetStateAction<boolean>>
  establecerDocumentoServidor: Dispatch<SetStateAction<DocumentoCapitulo | null>>
  establecerCargando: Dispatch<SetStateAction<boolean>>
  establecerGuardando: Dispatch<SetStateAction<boolean>>
  establecerError: Dispatch<SetStateAction<string | null>>
  establecerAviso: Dispatch<SetStateAction<string | null>>
  establecerInstantaneas: Dispatch<SetStateAction<ResumenInstantaneaCapituloAPI[]>>
  establecerDetalleInstantanea: Dispatch<SetStateAction<DetalleInstantaneaCapituloAPI | null>>
  establecerCargandoVersion: Dispatch<SetStateAction<boolean>>
  establecerComentarios: Dispatch<SetStateAction<ComentarioRevision[]>>
  establecerResolviendoId: Dispatch<SetStateAction<number | null>>
  establecerModoDocumento: Dispatch<SetStateAction<ModoDocumento>>
  establecerNumeroCapitulo: Dispatch<SetStateAction<number | null>>
  establecerCitasLocales: Dispatch<SetStateAction<CitaParaGuardar[] | null>>
}
