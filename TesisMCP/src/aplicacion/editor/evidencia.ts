import { useCallback, useEffect, useState } from "react"
import { ErrorAPI } from "../../api/cliente"
import {
  agregarEvidenciaCita,
  decidirEvidenciaCita,
  obtenerCitasIEEECapitulo,
  listarEvidenciasCita,
} from "../../api/capitulos"
import { listarExtractosFuente } from "../../api/fuentes"
import type {
  ArbolContenidoCapitulo,
  RevisionEvidenciaCita,
  VistaCitasIEEE,
  ExtractoFuente,
} from "../../api/tipos"
import { utf16APuntosCodigo } from "./citas"

/** Opción de evidencia: un par (ocurrencia, fuente) aplanado de la vista IEEE.
 * Los pares source_ids[i] ↔ occurrence_ids[i] corresponden a la misma fuente
 * dentro del grupo de la cita (citation_evidence.py exige que el pasaje
 * pertenezca a la fuente de la ocurrencia). */
export type OpcionEvidencia = {
  idGrupo: string
  indice: number
  idAparicion: string
  idFuente: string
  textoCita: string
  idBloque: string
  position: number
  number: number
}

export function opcionesDeEvidencia(vista: VistaCitasIEEE | null): OpcionEvidencia[] {
  if (!vista || !Array.isArray(vista.marks)) return []
  const opciones: OpcionEvidencia[] = []
  for (const marca of vista.marks) {
    const fuentesMarca = Array.isArray(marca.source_ids) ? marca.source_ids : []
    const ocurrencias = Array.isArray(marca.occurrence_ids) ? marca.occurrence_ids : []
    const numeros = Array.isArray(marca.numbers) ? marca.numbers : []
    fuentesMarca.forEach((idFuente, indice) => {
      const idAparicion = ocurrencias[indice] ?? ""
      if (idAparicion) {
        opciones.push({
          idGrupo: marca.group_id,
          indice,
          idAparicion: idAparicion,
          idFuente,
          textoCita: marca.citation_text,
          idBloque: marca.block_id,
          position: marca.position,
          number: numeros[indice] ?? numeros[0] ?? 1,
        })
      }
    })
  }
  return opciones
}

/** Rango de afirmación por defecto: una ventana de hasta 1000 caracteres que
 * siempre incluye el ancla de la cita (regla del backend). */
export function rangoAfirmacionInicial(texto: string, position: number): { start: number; end: number } {
  const largo = utf16APuntosCodigo(texto, texto.length)
  const inicioLocal = Math.max(0, Math.min(position - 300, Math.max(0, largo - 1000)))
  const finLocal = Math.min(largo, inicioLocal + 1000)
  return { start: inicioLocal, end: Math.max(finLocal, inicioLocal + 1) }
}

function textoDeParrafo(borrador: ArbolContenidoCapitulo | null, idBloque: string): string | null {
  const bloque = borrador?.blocks.find((b) => b.id === idBloque)
  return bloque && bloque.type === "paragraph" ? bloque.text : null
}

/**
 * Estado y acciones del panel de evidencia de citas: carga la vista IEEE para
 * listar ocurrencias, carga los extractos de la fuente citada, permite al
 * tesista (owner_only en citation_evidence.py) crear un candidato con el
 * rango de afirmación y el rango del pasaje, y al asesor (solo rol ADVISOR)
 * decidir sobre la última revisión. Todo con estados y errores reales.
 */
export function useEvidencia(args: {
  idProyecto: string
  numeroCapitulo: number | null
  tokenCsrf: string
  activa: boolean
  esPropietario: boolean
  esAsesor: boolean
  borrador: ArbolContenidoCapitulo | null
  alNoAutorizado: () => void
}) {
  const { idProyecto, numeroCapitulo, activa, borrador } = args
  const [vista, establecerVista] = useState<VistaCitasIEEE | null>(null)
  const [cargando, establecerCargando] = useState(false)
  const [errorLocal, establecerError] = useState<string | null>(null)
  const [aviso, establecerAviso] = useState<string | null>(null)
  const [opcion, establecerOpcion] = useState<OpcionEvidencia | null>(null)
  const [textoAfirmacion, establecerTextoAfirmacion] = useState<string | null>(null)
  const [extractos, establecerExtractos] = useState<ExtractoFuente[] | null>(null)
  const [extractoId, establecerIdExtracto] = useState<number | null>(null)
  const [inicioAfirmacion, establecerInicioAfirmacion] = useState(0)
  const [finAfirmacion, establecerFinAfirmacion] = useState(0)
  const [inicioExtracto, establecerInicioExtracto] = useState(0)
  const [finExtracto, establecerFinExtracto] = useState(0)
  const [creando, establecerCreando] = useState(false)
  const [historial, establecerHistorial] = useState<RevisionEvidenciaCita[] | null>(null)
  const [cargandoHistorial, establecerCargandoHistorial] = useState(false)
  const [nota, establecerNota] = useState("")
  const [decidiendo, establecerDecidiendo] = useState(false)

  const cargarHistorial = useCallback(async (idAparicion: string) => {
    if (numeroCapitulo === null) return
    establecerCargandoHistorial(true)
    try {
      establecerHistorial(await listarEvidenciasCita(idProyecto, numeroCapitulo, idAparicion))
    } catch (causa) {
      establecerHistorial(null)
      establecerError(causa instanceof Error ? causa.message : "No se pudo cargar el historial de evidencia.")
    } finally {
      establecerCargandoHistorial(false)
    }
  }, [idProyecto, numeroCapitulo])

  const cargarVista = useCallback(async () => {
    if (numeroCapitulo === null) return
    establecerCargando(true)
    establecerError(null)
    try {
      establecerVista(await obtenerCitasIEEECapitulo(idProyecto, numeroCapitulo))
    } catch (causa) {
      if (causa instanceof ErrorAPI && causa.status === 401) {
        args.alNoAutorizado()
        return
      }
      establecerVista(null)
      establecerError(causa instanceof Error ? causa.message : "No se pudo consultar la vista de citas IEEE.")
    } finally {
      establecerCargando(false)
    }
  }, [idProyecto, numeroCapitulo, args.alNoAutorizado])

  useEffect(() => {
    if (activa) void cargarVista()
  }, [activa, cargarVista])

  /** Elegir (ocurrencia, fuente): fija el texto del párrafo (del borrador,
   * que coincide con la revisión del servidor porque los bloques citados
   * están bloqueados), carga extractos de esa fuente e historial. */
  const elegirOpcion = async (o: OpcionEvidencia) => {
    establecerOpcion(o)
    establecerExtractos(null)
    establecerIdExtracto(null)
    establecerHistorial(null)
    establecerAviso(null)
    establecerError(null)
    const texto = textoDeParrafo(borrador, o.idBloque)
    establecerTextoAfirmacion(texto)
    if (texto) {
      const rango = rangoAfirmacionInicial(texto, o.position)
      establecerInicioAfirmacion(rango.start)
      establecerFinAfirmacion(rango.end)
    }
    void cargarHistorial(o.idAparicion)
    try {
      establecerExtractos((await listarExtractosFuente(idProyecto, o.idFuente)).excerpts)
    } catch (causa) {
      establecerExtractos(null)
      establecerError(causa instanceof Error ? causa.message : "No se pudieron cargar los extractos de la fuente.")
    }
  }

  /** Recalcula el rango de pasaje al elegir otro extracto. */
  const elegirExtracto = (evento: ExtractoFuente) => {
    establecerIdExtracto(evento.excerpt_id)
    establecerInicioExtracto(0)
    establecerFinExtracto(utf16APuntosCodigo(evento.text, evento.text.length))
  }

  const crearCandidato = async () => {
    if (!opcion || extractoId === null || !args.esPropietario || creando || !textoAfirmacion) return
    establecerCreando(true)
    establecerError(null)
    establecerAviso(null)
    try {
      await agregarEvidenciaCita(
        idProyecto,
        numeroCapitulo as number,
        opcion.idAparicion,
        {
          excerpt_id: extractoId,
          claim_start: inicioAfirmacion,
          claim_end: finAfirmacion,
          excerpt_start: inicioExtracto,
          excerpt_end: finExtracto,
          idempotency_key: crypto.randomUUID(),
        },
        args.tokenCsrf,
      )
      establecerAviso("Candidato de evidencia creado (CANDIDATE); queda pendiente de la decisión del asesor.")
      await cargarHistorial(opcion.idAparicion)
    } catch (causa) {
      if (causa instanceof ErrorAPI && causa.status === 401) {
        args.alNoAutorizado()
      } else {
        establecerError(causa instanceof Error ? causa.message : "No se pudo crear el candidato de evidencia.")
      }
    } finally {
      establecerCreando(false)
    }
  }

  const decidir = async (estado: "SUPPORTS" | "CONTRADICTS" | "UNRELATED" | "INSUFFICIENT") => {
    const ultima = historial?.[historial.length - 1]
    if (!opcion || !ultima || !args.esAsesor || decidiendo) return
    establecerDecidiendo(true)
    establecerError(null)
    establecerAviso(null)
    try {
      await decidirEvidenciaCita(idProyecto, numeroCapitulo as number, ultima.review_id, {
        status: estado,
        expected_version: ultima.review_version,
        idempotency_key: crypto.randomUUID(),
        note: nota,
      }, args.tokenCsrf)
      establecerAviso(`Decisión registrada: ${estado}.`)
      await cargarHistorial(opcion.idAparicion)
    } catch (causa) {
      if (causa instanceof ErrorAPI && causa.status === 401) {
        args.alNoAutorizado()
      } else {
        establecerError(causa instanceof Error ? causa.message : "No se pudo registrar la decisión.")
      }
    } finally {
      establecerDecidiendo(false)
    }
  }

  return {
    vista, cargando, error: errorLocal, notice: aviso, opcion, textoClaim: textoAfirmacion, extractos, extractoId,
    claimStart: inicioAfirmacion, claimEnd: finAfirmacion, exStart: inicioExtracto, exEnd: finExtracto, creando, historial, cargandoHistorial,
    nota, decidiendo,
    setClaimStart: establecerInicioAfirmacion, setClaimEnd: establecerFinAfirmacion, setExStart: establecerInicioExtracto, setExEnd: establecerFinExtracto, setNota: establecerNota,
    cargarVista, elegirOpcion, elegirExtracto, crearCandidato, decidir,
  }
}
