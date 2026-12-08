import { useEffect, useRef, useState } from "react"
import { IndicadorCarga } from "../../aplicacion/base"
import { useIndicadorPestanas } from "../../aplicacion/useIndicadorPestanas"
import {
  aceptarPropuesta,
  cancelarSintesisLote,
  cancelarLoteGeneracion,
  cancelarTrabajoGeneracion,
  crearSintesisLote,
  crearLoteGeneracion,
  decidirSintesisLote,
  generarPropuesta,
  obtenerLoteGeneracion,
  obtenerDiferenciasDocumentoGenerado,
  obtenerTrabajoGeneracion,
  listarTrabajosGeneracion,
  listarSintesisLotes,
  listarLotesGeneracion,
  rechazarPropuesta,
  recopilarContextoExtractosFuentes,
} from "../../api/generacion"
import { listarFuentes } from "../../api/fuentes"
import { IndicadorCumplimientoPrompt } from "./IndicadorCumplimientoPrompt"
import type {
  DocumentoFuente,
  LoteIA,
  TrabajoGeneracionIA,
  ProfundidadGeneracion,
  ProgresoGeneracionIA,
  SintesisLote,
  DiferenciasDocumento,
  EstadoRecorrido,
  TareaRecorrido,
} from "../../api/tipos"
import { obtenerEstadoRecorrido } from "../../api/recorridos"
import { crearConexionAgente, listarConexionesAgente, revocarConexionAgente } from "../../api/agentes"
import type { ConexionAgente, EntornoEjecucionAgente, ConexionAgenteCreada } from "../../api/agentes"
import { VisorPropuestaAcademica } from "./VisorPropuestaAcademica"

function generarUuid(): string {
  if (typeof crypto !== "undefined" && typeof crypto.randomUUID === "function") {
    return crypto.randomUUID()
  }
  return "xxxxxxxx-xxxx-4xxx-yxxx-xxxxxxxxxxxx".replace(/[xy]/g, (c) => {
    const r = (Math.random() * 16) | 0
    const v = c === "x" ? r : (r & 0x3) | 0x8
    return v.toString(16)
  })
}

export type PropiedadesPantallaAsistenteIA = {
  idProyecto: string
  nombreProyecto: string
  puedeEscribir: boolean
  tokenCsrf?: string
  versionEstado: number
  alVolver: () => void
  alCambiarVersionEstado?: (newVersion: number) => void
}

const ETIQUETAS_ESTADO: Record<string, string> = {
  QUEUED: "En cola",
  RUNNING: "En ejecución",
  SUCCEEDED: "Completado",
  FAILED: "Fallido",
  CANCELLED: "Cancelado",
}
const ETIQUETAS_ACEPTACION: Record<string, string> = {
  PENDING_ACCEPTANCE: "Pendiente de aceptación",
  ACCEPTED: "Aceptada",
  REJECTED: "Rechazada",
}

const CLASE_ESTADO_TRABAJO: Record<TrabajoGeneracionIA["status"], string> = {
  QUEUED: "en-cola",
  RUNNING: "en-ejecucion",
  SUCCEEDED: "completado",
  FAILED: "fallido",
  CANCELLED: "cancelado",
}
const CLASE_ESTADO_ACEPTACION: Record<TrabajoGeneracionIA["acceptance_status"], string> = {
  PENDING_ACCEPTANCE: "pendiente-aceptacion",
  ACCEPTED: "aceptado",
  REJECTED: "rechazado",
}

const PASOS_REDACCION_EXTENSA = new Set(["P05", "P06", "P07", "P08", "P19", "P29"])

type ClavePestanaAsistente = "propuestas" | "lotes" | "byoa"

interface EstadoLocalIA {
  pestanaActiva?: ClavePestanaAsistente
  idTareaSeleccionada?: string
  profundidadGeneracion?: ProfundidadGeneracion
  instruccionesNaturales?: string
  idsFuentesSeleccionadas?: string[]
  usarByoa?: boolean
  ejecucionAgente?: EntornoEjecucionAgente
  conexionAgenteSeleccionada?: string
}

function leerEstadoLocalIA(idProyecto: string): EstadoLocalIA | null {
  try {
    if (typeof window === "undefined") return null
    const raw = window.sessionStorage.getItem(`tesismcp:ia:state:${idProyecto}`)
    return raw ? (JSON.parse(raw) as EstadoLocalIA) : null
  } catch {
    return null
  }
}

export function PantallaAsistenteIA({
  idProyecto,
  nombreProyecto,
  puedeEscribir,
  tokenCsrf,
  versionEstado,
  alVolver,
  alCambiarVersionEstado,
}: PropiedadesPantallaAsistenteIA) {
  const estadoInicialLocal = useRef<EstadoLocalIA | null>(leerEstadoLocalIA(idProyecto)).current
  const [pestanaActiva, establecerPestanaActiva] = useState<ClavePestanaAsistente>(() => {
    const p = estadoInicialLocal?.pestanaActiva
    if (p && (puedeEscribir || p === "lotes")) return p
    return puedeEscribir ? "propuestas" : "lotes"
  })
  const refPestanas = useIndicadorPestanas<HTMLDivElement>(pestanaActiva)
  const [recorridoLocal, establecerRecorrido] = useState<EstadoRecorrido | null>(null)
  const [idTareaSeleccionada, establecerIdTareaSeleccionada] = useState<string>(
    () => estadoInicialLocal?.idTareaSeleccionada || "P01",
  )
  const [profundidadGeneracion, establecerProfundidadGeneracion] = useState<ProfundidadGeneracion>(
    () => estadoInicialLocal?.profundidadGeneracion || "STANDARD",
  )
  const [instruccionesNaturales, establecerInstruccionesNaturales] = useState<string>(
    () => estadoInicialLocal?.instruccionesNaturales || "",
  )
  const [promptBaseEditable, establecerPromptBaseEditable] = useState<string>("")
  const [fuentesVerificadas, establecerFuentesVerificadas] = useState<DocumentoFuente[]>([])
  const [idsFuentesSeleccionadas, establecerIdsFuentesSeleccionadas] = useState<string[]>(
    () => (Array.isArray(estadoInicialLocal?.idsFuentesSeleccionadas) ? estadoInicialLocal.idsFuentesSeleccionadas : []),
  )
  const [trabajoActivo, establecerTrabajoActivo] = useState<TrabajoGeneracionIA | null>(null)
  const [diferencia, establecerDiferencia] = useState<DiferenciasDocumento | null>(null)
  const [lotes, establecerLotes] = useState<LoteIA[]>([])
  const [loteSeleccionado, establecerLoteSeleccionado] = useState<LoteIA | null>(null)
  const [idsTareasLote, establecerIdsTareasLote] = useState<string[]>([])
  const [sintesis, establecerSintesis] = useState<SintesisLote[]>([])
  const [cargando, establecerCargando] = useState<boolean>(false)
  const [loteOcupado, establecerLoteOcupado] = useState<boolean>(false)
  const [mensajeError, establecerMensajeError] = useState<string | null>(null)
  const [mensajeExito, establecerMensajeExito] = useState<string | null>(null)
  const [proveedorNoDisponible, establecerProveedorNoDisponible] = useState<boolean>(false)
  const [conexionesAgente, establecerConexionesAgente] = useState<ConexionAgente[]>([])
  const [ejecucionAgente, establecerEjecucionAgente] = useState<EntornoEjecucionAgente>(
    () => estadoInicialLocal?.ejecucionAgente || "CODEX_CLI",
  )
  const [usarByoa, establecerUsarByoa] = useState<boolean>(() => Boolean(estadoInicialLocal?.usarByoa))
  const [nombreAgente, establecerNombreAgente] = useState("Mi agente local")
  const [conexionAgenteSeleccionada, establecerConexionAgenteSeleccionada] = useState<string>(
    () => estadoInicialLocal?.conexionAgenteSeleccionada || "",
  )
  const [credencialesAgenteCreadas, establecerCredencialesAgenteCreadas] = useState<ConexionAgenteCreada | null>(null)
  const [sistemaTerminalByoa, establecerSistemaTerminalByoa] = useState<"BASH" | "POWERSHELL">("BASH")
  const [comandoCopiadoByoa, establecerComandoCopiadoByoa] = useState(false)
  const [actualizandoByoa, establecerActualizandoByoa] = useState(false)

// Referencia para consultar el trabajo de generación.
  const refIntervaloConsulta = useRef<number | null>(null)
  const secuenciaCargaSintesis = useRef(0)
  const refSaltarAutoProfundidad = useRef(Boolean(estadoInicialLocal?.profundidadGeneracion))

  // Persiste las selecciones de IA en sessionStorage mientras dure la sesión.
  useEffect(() => {
    try {
      if (typeof window === "undefined") return
      window.sessionStorage.setItem(
        `tesismcp:ia:state:${idProyecto}`,
        JSON.stringify({
          pestanaActiva,
          idTareaSeleccionada,
          profundidadGeneracion,
          instruccionesNaturales,
          idsFuentesSeleccionadas,
          usarByoa,
          ejecucionAgente,
          conexionAgenteSeleccionada,
        } satisfies EstadoLocalIA),
      )
    } catch {
      /* ignorar cuota o modo privado */
    }
  }, [
    idProyecto,
    pestanaActiva,
    idTareaSeleccionada,
    profundidadGeneracion,
    instruccionesNaturales,
    idsFuentesSeleccionadas,
    usarByoa,
    ejecucionAgente,
    conexionAgenteSeleccionada,
  ])

  // Preselecciona redacción extensa CogWriter para los 6 pasos narrativos centrales al cambiar de tarea.
  useEffect(() => {
    if (refSaltarAutoProfundidad.current) {
      refSaltarAutoProfundidad.current = false
      return
    }
    establecerProfundidadGeneracion(PASOS_REDACCION_EXTENSA.has(idTareaSeleccionada) ? "EXTENDED" : "STANDARD")
  }, [idTareaSeleccionada])

  // Carga las tareas del recorrido al iniciar el componente.
  const tieneSintesisPendiente = sintesis.some((elemento) => elemento.status === "QUEUED" || elemento.status === "RUNNING")
  useEffect(() => {
    let montado = true
    const guardadoLocal = leerEstadoLocalIA(idProyecto)
    obtenerEstadoRecorrido(idProyecto)
      .then((wf) => {
        if (!montado) return
        establecerRecorrido(wf)
        const recorridoActual = wf.published ?? wf.draft
        if (recorridoActual && recorridoActual.tasks.length > 0) {
          establecerIdTareaSeleccionada((actual) =>
            recorridoActual.tasks.some((t) => t.task_id === actual)
              ? actual
              : recorridoActual.tasks[0].task_id,
          )
        }
      })
      .catch((errorCapturado) => {
        if (!montado) return
        establecerMensajeError(errorCapturado instanceof Error ? errorCapturado.message : String(errorCapturado))
      })
    listarFuentes(idProyecto)
      .then((lista) => {
        if (!montado) return
        const verificadas = (Array.isArray(lista) ? lista : []).filter(
          (f) => f.verification_status === "TEXT_CHECKED",
        )
        establecerFuentesVerificadas(verificadas)
        const idsVerificados = new Set(verificadas.map((f) => f.source_id))
        const previas = guardadoLocal?.idsFuentesSeleccionadas
        if (Array.isArray(previas)) {
          const validas = previas.filter((id) => idsVerificados.has(id))
          if (validas.length > 0 || previas.length === 0) {
            establecerIdsFuentesSeleccionadas(validas)
            return
          }
        }
        establecerIdsFuentesSeleccionadas(verificadas.slice(0, 4).map((f) => f.source_id))
      })
      .catch(() => {})
    listarTrabajosGeneracion(idProyecto)
      .then(async (trabajos) => {
        if (!montado || !Array.isArray(trabajos) || trabajos.length === 0) return
        const recuperable =
          trabajos.find((t) => t.status === "QUEUED" || t.status === "RUNNING") ??
          trabajos.find((t) => t.status === "SUCCEEDED" && t.acceptance_status === "PENDING_ACCEPTANCE") ??
          trabajos[0]
        if (!recuperable) return
        establecerTrabajoActivo((actual) => actual ?? recuperable)
        if (!guardadoLocal?.idTareaSeleccionada) {
          establecerIdTareaSeleccionada(recuperable.task_id)
        }
        if (recuperable.status === "SUCCEEDED" && recuperable.acceptance_status === "PENDING_ACCEPTANCE") {
          try {
            const datosDif = await obtenerDiferenciasDocumentoGenerado(idProyecto, recuperable.job_id)
            if (montado) establecerDiferencia((actual) => actual ?? datosDif)
          } catch {
            // Opcional si la tarea no proyecta diff de capítulo.
          }
        }
      })
      .catch(() => {})
    if (puedeEscribir) {
      listarConexionesAgente(idProyecto).then((resultado) => {
        if (montado) establecerConexionesAgente(resultado.items)
      }).catch((errorCapturado) => {
        if (montado) establecerMensajeError(errorCapturado instanceof Error ? errorCapturado.message : String(errorCapturado))
      })
    }
    return () => {
      montado = false
    }
  }, [idProyecto, puedeEscribir])

  const refrescarConexionesByoa = async () => {
    if (!puedeEscribir) return
    establecerActualizandoByoa(true)
    try {
      const resultado = await listarConexionesAgente(idProyecto)
      establecerConexionesAgente(resultado.items)
    } catch {
      // Silencioso en sondeo de estado; los errores explícitos se muestran al crear/revocar.
    } finally {
      establecerActualizandoByoa(false)
    }
  }

  useEffect(() => {
    if (pestanaActiva !== "byoa" || !puedeEscribir) return
    const hayActivas = conexionesAgente.some((c) => c.active)
    if (!hayActivas && !credencialesAgenteCreadas) return
    const timer = window.setInterval(() => {
      void refrescarConexionesByoa()
    }, 5000)
    return () => window.clearInterval(timer)
  }, [pestanaActiva, puedeEscribir, conexionesAgente, credencialesAgenteCreadas, idProyecto])

// Consultar periódicamente el trabajo activo si está en cola o en ejecución.
  useEffect(() => {
    if (!trabajoActivo || (trabajoActivo.status !== "QUEUED" && trabajoActivo.status !== "RUNNING")) {
      if (refIntervaloConsulta.current) {
        clearInterval(refIntervaloConsulta.current)
        refIntervaloConsulta.current = null
      }
      return
    }

    refIntervaloConsulta.current = window.setInterval(async () => {
      try {
        const actualizado = await obtenerTrabajoGeneracion(idProyecto, trabajoActivo.job_id)
        establecerTrabajoActivo(actualizado)
        if (actualizado.status === "SUCCEEDED" || actualizado.status === "FAILED" || actualizado.status === "CANCELLED") {
          if (refIntervaloConsulta.current) {
            clearInterval(refIntervaloConsulta.current)
            refIntervaloConsulta.current = null
          }
          if (actualizado.status === "SUCCEEDED") {
            establecerMensajeExito(`Propuesta generada con éxito (ID: ${actualizado.job_id.slice(0, 8)}).`)
            try {
              const datosDiferencias = await obtenerDiferenciasDocumentoGenerado(idProyecto, actualizado.job_id)
              establecerDiferencia(datosDiferencias)
            } catch {
              // Opcional cuando el capítulo está aprobado o la tarea no proyecta diff.
            }
          } else if (actualizado.status === "FAILED") {
            establecerMensajeError(`Falló la generación: ${actualizado.error_message || actualizado.error_code || "Error desconocido"}`)
          }
        }
      } catch (errorCapturado) {
        console.error("Error polling AI job:", errorCapturado)
      }
    }, 2500)

    return () => {
      if (refIntervaloConsulta.current) {
        clearInterval(refIntervaloConsulta.current)
        refIntervaloConsulta.current = null
      }
    }
  }, [idProyecto, trabajoActivo])

// Cargar los lotes al abrir esa pestaña.
  useEffect(() => {
    if (pestanaActiva === "lotes") {
      void cargarLotes()
    }
  }, [pestanaActiva, idProyecto])

  const cargarLotes = async (idLotePreferido?: string) => {
    try {
      const listaLocal = await listarLotesGeneracion(idProyecto)
      establecerLotes(Array.isArray(listaLocal) ? listaLocal : [])
      const seleccionado = listaLocal.find((elemento) => elemento.batch_id === (idLotePreferido ?? loteSeleccionado?.batch_id)) ?? listaLocal[0] ?? null
      establecerLoteSeleccionado(seleccionado)
      if (seleccionado) await cargarSintesis(seleccionado.batch_id)
      else establecerSintesis([])
    } catch (errorCapturado) {
      establecerMensajeError(errorCapturado instanceof Error ? errorCapturado.message : String(errorCapturado))
    }
  }

  const cargarSintesis = async (idLote: string) => {
    const secuencia = ++secuenciaCargaSintesis.current
    try {
      const listaLocal = await listarSintesisLotes(idProyecto, idLote)
      if (secuencia === secuenciaCargaSintesis.current) establecerSintesis(Array.isArray(listaLocal) ? listaLocal : [])
    } catch (errorCapturado) {
      if (secuencia === secuenciaCargaSintesis.current) establecerMensajeError(errorCapturado instanceof Error ? errorCapturado.message : "No se pudieron cargar las síntesis del lote.")
    }
  }

  useEffect(() => {
    if (pestanaActiva !== "lotes" || !loteSeleccionado) return
    const idLote = loteSeleccionado.batch_id
    const lotePendiente = loteSeleccionado.status === "QUEUED" || loteSeleccionado.status === "RUNNING"
    if (!lotePendiente && !tieneSintesisPendiente) return
    let activo = true
    const temporizador = window.setInterval(async () => {
      try {
        const [lote, sintesisActuales] = await Promise.all([
          obtenerLoteGeneracion(idProyecto, idLote), listarSintesisLotes(idProyecto, idLote),
        ])
        if (!activo) return
        establecerLoteSeleccionado((actual) => actual?.batch_id === idLote ? lote : actual)
        establecerLotes((actual) => actual.map((elemento) => elemento.batch_id === idLote ? lote : elemento))
        establecerSintesis(sintesisActuales)
      } catch (errorCapturado) {
        if (activo) establecerMensajeError(errorCapturado instanceof Error ? errorCapturado.message : String(errorCapturado))
      }
    }, 3000)
    return () => { activo = false; window.clearInterval(temporizador) }
  }, [pestanaActiva, idProyecto, loteSeleccionado?.batch_id, loteSeleccionado?.status, tieneSintesisPendiente])

  const manejarCreacionLote = async () => {
    if (!puedeEscribir) return
    const recorridoActual = recorridoLocal?.published ?? recorridoLocal?.draft
    if (!recorridoActual || idsTareasLote.length < 1 || idsTareasLote.length > 8) return
    establecerLoteOcupado(true)
    establecerMensajeError(null)
    try {
      const lote = await crearLoteGeneracion(idProyecto, {
        tasks: idsTareasLote.map((task_id) => ({ task_id, input_data: {}, context_refs: [] })),
        expected_state_version: versionEstado,
        workflow_version_no: recorridoActual.version_no,
        idempotency_key: generarUuid(),
      }, tokenCsrf)
      establecerIdsTareasLote([])
      await cargarLotes(lote.batch_id)
      establecerMensajeExito(`Lote ${lote.batch_id.slice(0, 8)} solicitado. Revisa el estado de cada trabajo antes de sintetizar.`)
    } catch (errorCapturado) {
      establecerMensajeError(errorCapturado instanceof Error ? errorCapturado.message : String(errorCapturado))
    } finally {
      establecerLoteOcupado(false)
    }
  }

  const manejarGeneracion = async () => {
    if (!puedeEscribir) return
    establecerCargando(true)
    establecerMensajeError(null)
    establecerMensajeExito(null)
    establecerProveedorNoDisponible(false)
    establecerDiferencia(null)

    const entradaProcesada: Record<string, unknown> = {}
    if (instruccionesNaturales.trim()) {
      entradaProcesada.user_instruction = instruccionesNaturales.trim()
    }
    if (idsFuentesSeleccionadas.length > 0) {
      entradaProcesada.source_ids = idsFuentesSeleccionadas
    }
    if (PASOS_REDACCION_EXTENSA.has(idTareaSeleccionada) && !usarByoa) {
      entradaProcesada.generation_depth = profundidadGeneracion
    }

    const claveIdempotencia = generarUuid()

    const recorridoActivo = recorridoLocal?.published ?? recorridoLocal?.draft
    const conexionSeleccionada = conexionesAgente.find((conexion) => conexion.id === conexionAgenteSeleccionada && conexion.active)
    if (usarByoa && !conexionSeleccionada) {
      establecerMensajeError("Selecciona una conexión BYOA activa en la pestaña del agente antes de solicitar esta propuesta.")
      establecerCargando(false)
      return
    }

    try {
      const refsContexto = await recopilarContextoExtractosFuentes(idProyecto, idsFuentesSeleccionadas)
      const trabajo = await generarPropuesta(
        idProyecto,
        idTareaSeleccionada,
        {
          input_data: entradaProcesada,
          context_refs: refsContexto,
          expected_state_version: versionEstado,
          workflow_version_no: recorridoActivo?.version_no,
          execution_mode: usarByoa ? "BYOA" : "SERVER",
          ...(usarByoa && conexionSeleccionada ? { agent_connection_id: conexionSeleccionada.id } : {}),
          ...(promptBaseEditable.trim() && promptBaseEditable.trim() !== (tareaSeleccionada?.prompt?.prompt_text ?? "").trim()
            ? { prompt_override: promptBaseEditable.trim() }
            : {}),
          idempotency_key: claveIdempotencia,
        },
        tokenCsrf,
      )
      establecerTrabajoActivo(trabajo)
      establecerMensajeExito(`Trabajo de generación encolado (ID: ${trabajo.job_id.slice(0, 8)}).`)
    } catch (errorCapturado) {
      const mensajeLocal = errorCapturado instanceof Error ? errorCapturado.message : String(errorCapturado)
      if (mensajeLocal.includes("PROVIDER_UNAVAILABLE") || mensajeLocal.includes("LLMProviderUnavailableError")) {
        establecerProveedorNoDisponible(true)
        const detalle = mensajeLocal.replace(/^(PROVIDER_UNAVAILABLE:\s*|LLMProviderUnavailableError:\s*)/i, "").trim()
        establecerMensajeError(
          detalle && detalle !== "PROVIDER_UNAVAILABLE" && detalle !== "LLMProviderUnavailableError"
            ? detalle
            : "No hay API key de IA configurada o válida. Configura tu API key personal en el panel superior."
        )
      } else {
        establecerMensajeError(mensajeLocal)
      }
    } finally {
      establecerCargando(false)
    }
  }

  const manejarCreacionConexionAgente = async () => {
    if (!puedeEscribir || !tokenCsrf) return
    establecerMensajeError(null)
    establecerMensajeExito(null)
    establecerCredencialesAgenteCreadas(null)
    try {
      const creado = await crearConexionAgente(idProyecto, nombreAgente, tokenCsrf, ejecucionAgente)
      establecerCredencialesAgenteCreadas(creado)
      establecerConexionesAgente((elementosLocales) => [creado, ...elementosLocales])
      establecerConexionAgenteSeleccionada(creado.id)
      establecerMensajeExito(`${creado.runtime} quedó vinculado a este proyecto. Guarda las credenciales de esta vista; no volverán a mostrarse.`)
    } catch (errorCapturado) {
      establecerMensajeError(errorCapturado instanceof Error ? errorCapturado.message : String(errorCapturado))
    }
  }

  const manejarRevocacionConexionAgente = async (idConexion: string) => {
    if (!puedeEscribir || !tokenCsrf) return
    try {
      const revocado = await revocarConexionAgente(idConexion, tokenCsrf)
      establecerConexionesAgente((elementosLocales) => elementosLocales.map((elemento) => elemento.id === idConexion ? revocado : elemento))
      if (conexionAgenteSeleccionada === idConexion) establecerConexionAgenteSeleccionada("")
      if (credencialesAgenteCreadas?.id === idConexion) establecerCredencialesAgenteCreadas(null)
      establecerMensajeExito("La conexión fue revocada y sus trabajos pendientes cancelados.")
    } catch (errorCapturado) {
      establecerMensajeError(errorCapturado instanceof Error ? errorCapturado.message : String(errorCapturado))
    }
  }

  const manejarCancelacionTrabajo = async () => {
    if (!puedeEscribir) return
    if (!trabajoActivo) return
    establecerCargando(true)
    try {
      const actualizado = await cancelarTrabajoGeneracion(idProyecto, trabajoActivo.job_id, tokenCsrf)
      establecerTrabajoActivo(actualizado)
      establecerMensajeExito("Trabajo cancelado.")
    } catch (errorCapturado) {
      establecerMensajeError(errorCapturado instanceof Error ? errorCapturado.message : String(errorCapturado))
    } finally {
      establecerCargando(false)
    }
  }

  const manejarCargaDiferencias = async () => {
    if (!trabajoActivo) return
    establecerCargando(true)
    try {
      const datosDiferencias = await obtenerDiferenciasDocumentoGenerado(idProyecto, trabajoActivo.job_id)
      establecerDiferencia(datosDiferencias)
      establecerMensajeExito("Diferencia calculada respecto al borrador actual.")
    } catch (errorCapturado) {
      establecerMensajeError(errorCapturado instanceof Error ? errorCapturado.message : String(errorCapturado))
    } finally {
      establecerCargando(false)
    }
  }

  const manejarAceptacionPropuesta = async () => {
    if (!puedeEscribir) return
    if (!trabajoActivo) return
    const requiereDiferenciaDocumento = trabajoActivo.task_id === "P05" || trabajoActivo.task_id === "P29"
    let difEfectiva = diferencia && diferencia.job_id === trabajoActivo.job_id ? diferencia : null
    if (!difEfectiva) {
      try {
        difEfectiva = await obtenerDiferenciasDocumentoGenerado(idProyecto, trabajoActivo.job_id)
        establecerDiferencia(difEfectiva)
      } catch {
        difEfectiva = null
      }
    }
    if (requiereDiferenciaDocumento && !difEfectiva) {
      establecerMensajeError("Revisa primero la comparación vigente con el manuscrito.")
      return
    }
    if (!window.confirm(requiereDiferenciaDocumento
      ? "¿Aceptar la propuesta e incorporar la revisión de paso y el cambio mostrado en el manuscrito?"
      : "¿Aceptar esta propuesta e incorporarla como resultado de la tarea del proyecto?")) return

    establecerCargando(true)
    establecerMensajeError(null)
    establecerMensajeExito(null)

    const claveDecision = generarUuid()

    try {
      const respuestaAuxiliar = await aceptarPropuesta(
        idProyecto,
        trabajoActivo.job_id,
        {
          expected_state_version: difEfectiva?.expected_state_version ?? versionEstado,
          decision_key: claveDecision,
          expected_document_version: difEfectiva?.expected_document_version,
          proposal_sha256: difEfectiva?.proposal_sha256,
        },
        tokenCsrf,
      )
      establecerTrabajoActivo((anteriorLocal) => (anteriorLocal ? {
        ...anteriorLocal, acceptance_status: "ACCEPTED",
        result_revision_id: respuestaAuxiliar.result_revision_id,
        result_execution_id: respuestaAuxiliar.result_execution_id,
        result_document_revision_id: respuestaAuxiliar.result_document_revision_id,
      } : null))
      const resultado = respuestaAuxiliar.result_document_revision_id
        ? `Revisión del manuscrito ${respuestaAuxiliar.result_document_revision_id.slice(0, 8)}.`
        : respuestaAuxiliar.result_revision_id !== null
          ? `Revisión del paso ${respuestaAuxiliar.result_revision_id}.`
          : respuestaAuxiliar.result_execution_id !== null
            ? `Ejecución de tarea ${respuestaAuxiliar.result_execution_id}.`
            : "Decisión registrada."
      establecerMensajeExito(`Propuesta aceptada. ${resultado}`)
      if (respuestaAuxiliar.state_version !== undefined && alCambiarVersionEstado) {
        alCambiarVersionEstado(respuestaAuxiliar.state_version)
      }
    } catch (errorCapturado) {
      establecerMensajeError(errorCapturado instanceof Error ? errorCapturado.message : String(errorCapturado))
    } finally {
      establecerCargando(false)
    }
  }

  const manejarRechazoPropuesta = async () => {
    if (!puedeEscribir) return
    if (!trabajoActivo) return
    const motivoLocal = window.prompt("Motivo del rechazo de la propuesta (opcional):")
    if (motivoLocal === null) return

    establecerCargando(true)
    establecerMensajeError(null)
    establecerMensajeExito(null)

    const claveDecision = generarUuid()

    try {
      const respuestaAuxiliar = await rechazarPropuesta(
        idProyecto,
        trabajoActivo.job_id,
        {
          decision_key: claveDecision,
          reason: motivoLocal.trim(),
        },
        tokenCsrf,
      )
      establecerTrabajoActivo((anteriorLocal) => (anteriorLocal ? { ...anteriorLocal, acceptance_status: "REJECTED", decision_reason: respuestaAuxiliar.decision_reason } : null))
      establecerMensajeExito("Propuesta rechazada explícitamente.")
    } catch (errorCapturado) {
      establecerMensajeError(errorCapturado instanceof Error ? errorCapturado.message : String(errorCapturado))
    } finally {
      establecerCargando(false)
    }
  }

  const versionActiva = recorridoLocal?.published ?? recorridoLocal?.draft
  const tareaSeleccionada = versionActiva?.tasks.find((t: TareaRecorrido) => t.task_id === idTareaSeleccionada)
  const promptBaseOriginal = tareaSeleccionada?.prompt?.prompt_text ?? ""

  useEffect(() => {
    establecerPromptBaseEditable(promptBaseOriginal)
  }, [promptBaseOriginal, idTareaSeleccionada])

  return (
    <main className="conectado-pantalla ia-pantalla">
      <header className="pantalla-encabezado">
        <div>
          <button className="boton-auxiliar-secundario" onClick={alVolver}>
            ← Volver al Proyecto
          </button>
          <h2>Consola de Borradores Asistidos y Auditoría Humana</h2>
          <p className="pantalla-subtitulo">
            Proyecto: <strong>{nombreProyecto}</strong> (v{versionEstado}) · Recorrido: v{versionActiva?.version_no ?? 1} · 0 auto-aprobaciones de IA
          </p>
        </div>
      </header>

      {mensajeError && (
        <div className="alerta alerta-error" role="alert">
          {mensajeError}
        </div>
      )}

      {mensajeExito && (
        <div className="alerta alerta-exito" role="alert">
          {mensajeExito}
        </div>
      )}

      {proveedorNoDisponible && (
        <div className="alerta alerta-advertencia" role="alert">
          <strong>Aviso de Configuración del Servidor:</strong>
          <p>
            El adaptador LLM interno del servidor no tiene configurada una clave de API (falta{" "}
            <code>GEMINI_API_KEY</code> en las variables de entorno de Django).
          </p>
          <p>
            Para trabajar con IA en este entorno, puedes configurar dicha clave o utilizar el modelo{" "}
            <strong>BYOA (Bring Your Own Agent)</strong> conectando tu agente personal mediante el servidor MCP.
          </p>
        </div>
      )}

      <div ref={refPestanas} className="pantalla-pestanas asistencia-pestanas">
        {puedeEscribir && <button
          className={`pestana-boton-compacto ${pestanaActiva === "propuestas" ? "activo" : ""}`}
          onClick={() => establecerPestanaActiva("propuestas")}
        >
          Generación y Propuestas
        </button>}
        <button
          className={`pestana-boton-compacto ${pestanaActiva === "lotes" ? "activo" : ""}`}
          onClick={() => establecerPestanaActiva("lotes")}
        >
          Lotes y Síntesis
        </button>
        <button
          className={`pestana-boton-compacto ${pestanaActiva === "byoa" ? "activo" : ""}`}
          onClick={() => establecerPestanaActiva("byoa")}
        >
          Arquitectura BYOA & MCP
        </button>
      </div>

      {puedeEscribir && pestanaActiva === "propuestas" && (
        <div className="pestana-contenido ia-propuestas-cuadricula">
          {/* Panel Izquierdo: Selección y Generación */}
          <div className="ia-controles-tarjeta">
            <h3>1. Solicitar Propuesta Asistida</h3>
            <p className="campo-indicacion">
              Selecciona una tarea activa del recorrido para que el asistente analice las entradas y genere una propuesta estructurada.
            </p>

            <div className="formulario-grupo">
              <label htmlFor="task-select">Tarea del Recorrido:</label>
              <select
                id="task-select"
                value={idTareaSeleccionada}
                onChange={(evento) => establecerIdTareaSeleccionada(evento.target.value)}
                disabled={cargando}
              >
                {versionActiva?.tasks.map((tarea: TareaRecorrido) => (
                  <option key={tarea.task_id} value={tarea.task_id}>
                    {tarea.task_id} - {tarea.title} {tarea.is_active ? "" : "(Inactiva)"}
                  </option>
                ))}
              </select>
            </div>

            <div className="formulario-grupo">
              <label>
                <input type="checkbox" checked={usarByoa} onChange={(evento) => establecerUsarByoa(evento.target.checked)} disabled={cargando} />
                {" "}Ejecutar con mi agente local (BYOA)
              </label>
              {usarByoa && (
                <>
                  <select aria-label="Conexión de agente BYOA" value={conexionAgenteSeleccionada} onChange={(evento) => establecerConexionAgenteSeleccionada(evento.target.value)} disabled={cargando}>
                    <option value="">Selecciona una conexión activa</option>
                    {conexionesAgente.filter((conexion) => conexion.active).map((conexion) => (
                      <option key={conexion.id} value={conexion.id}>{conexion.name} · {conexion.runtime}</option>
                    ))}
                  </select>
                  {conexionesAgente.filter((conexion) => conexion.active).length === 0 && (
                    <p className="campo-indicacion">Primero vincula Codex CLI, OpenCode o Antigravity desde la pestaña BYOA.</p>
                  )}
                </>
              )}
            </div>

            {tareaSeleccionada && (
              <div className="tarea-vista-previa-informacion">
                <span className="insignia insignia-informacion">Capítulo {tareaSeleccionada.chapter_no}</span>
                {tareaSeleccionada.is_optional && <span className="insignia insignia-advertencia">Opcional</span>}
                <p className="tarea-descripcion">{tareaSeleccionada.description || "Sin descripción adicional."}</p>
              </div>
            )}

            {PASOS_REDACCION_EXTENSA.has(idTareaSeleccionada) && !usarByoa && (
              <div className="formulario-grupo selector-profundidad">
                <label htmlFor="depth-select">Profundidad de redacción:</label>
                <select
                  id="depth-select"
                  value={profundidadGeneracion}
                  onChange={(evento) => establecerProfundidadGeneracion(evento.target.value as ProfundidadGeneracion)}
                  disabled={cargando}
                >
                  <option value="EXTENDED">Tesis extensa por secciones (~1,500–3,000 pal.)</option>
                  <option value="STANDARD">Estándar (1 llamada rápida)</option>
                </select>
                <small className="campo-indicacion">
                  {profundidadGeneracion === "EXTENDED"
                    ? "Ejecuta varias subsecciones con RAG focalizado en páginas interiores (~1.5–3.5 min en modelos gratuitos)."
                    : "Genera una única llamada JSON optimizada."}
                </small>
              </div>
            )}

            <div className="formulario-grupo">
              <details>
                <summary style={{ cursor: "pointer", fontSize: "12px", fontWeight: 600, color: "var(--azul-marino)" }}>
                  Prompt base del paso (editable para esta generación) {promptBaseEditable.trim() !== promptBaseOriginal.trim() ? "· modificado" : ""}
                </summary>
                <div style={{ display: "grid", gap: "6px", marginTop: "8px" }}>
                  <textarea
                    id="input-prompt-base"
                    rows={4}
                    value={promptBaseEditable}
                    onChange={(evento) => establecerPromptBaseEditable(evento.target.value)}
                    disabled={cargando}
                  />
                  {promptBaseEditable.trim() !== promptBaseOriginal.trim() && (
                    <button
                      type="button"
                      className="boton-auxiliar-secundario boton-auxiliar-pequeno"
                      style={{ justifySelf: "start" }}
                      onClick={() => establecerPromptBaseEditable(promptBaseOriginal)}
                      disabled={cargando}
                    >
                      Restaurar prompt base
                    </button>
                  )}
                </div>
              </details>
            </div>

            <div className="formulario-grupo">
              <label htmlFor="input-natural">Instrucciones para la IA (en lenguaje natural):</label>
              <textarea
                id="input-natural"
                rows={4}
                value={instruccionesNaturales}
                onChange={(evento) => establecerInstruccionesNaturales(evento.target.value)}
                placeholder="Describe qué quieres que redacte o analice la IA (enfoque, extensión, aspectos metodológicos, fuentes a priorizar)…"
                disabled={cargando}
              />
            </div>

            <div className="formulario-grupo">
              <label>Fuentes verificadas incluidas como respaldo ({idsFuentesSeleccionadas.length}/{fuentesVerificadas.length}):</label>
              {fuentesVerificadas.length === 0 ? (
                <p className="campo-indicacion">Aún no hay fuentes PDF/DOCX procesadas; puedes cargarlas en Fuentes.</p>
              ) : (
                <div className="propuesta-fuentes-selector">
                  {fuentesVerificadas.map((f) => {
                    const marcada = idsFuentesSeleccionadas.includes(f.source_id)
                    const tituloFuente = f.confirmed_bibliography?.title || f.title || f.display_label || f.original_filename || f.source_id
                    return (
                      <label key={f.source_id} className="propuesta-fuente-opcion">
                        <input
                          type="checkbox"
                          checked={marcada}
                          disabled={cargando}
                          onChange={(evento) =>
                            establecerIdsFuentesSeleccionadas((prev) =>
                              evento.target.checked
                                ? [...prev, f.source_id]
                                : prev.filter((id) => id !== f.source_id),
                            )
                          }
                        />
                        <span>
                          <strong>{tituloFuente}</strong>
                          {f.physical_page_count ? ` (${f.physical_page_count} págs.)` : ""}
                        </span>
                      </label>
                    )
                  })}
                </div>
              )}
            </div>

            <div className="acciones-fila">
              <button
                className="boton-auxiliar-principal"
                onClick={manejarGeneracion}
                disabled={cargando || !tareaSeleccionada?.is_active}
              >
                {cargando ? <IndicadorCarga>Procesando…</IndicadorCarga> : "Generar Propuesta con IA"}
              </button>
            </div>
          </div>

          {/* Panel Derecho: Estado, Propuesta y Decisión Humana */}
          <div className="ia-resultados-tarjeta">
            <h3>2. Revisión y Decisión Humana</h3>
            {!trabajoActivo ? (
              <p className="vacio-indicacion">No hay un trabajo de generación activo en este momento.</p>
            ) : (
              <div className="trabajo-detalles">
                <div className="trabajo-encabezado">
                  <div>
                    <strong>Trabajo:</strong> <code>{trabajoActivo.job_id.slice(0, 8)}</code>
                    <span className="separator">{" · "}</span>
                    <strong>Tarea:</strong> <code>{trabajoActivo.task_id}</code>
                  </div>
                  <div className="trabajo-insignias">
                    <span className={`insignia insignia-estado-${trabajoActivo.status.toLowerCase()}`}>
                      {ETIQUETAS_ESTADO[trabajoActivo.status] ?? trabajoActivo.status}
                    </span>
                    <span className={`insignia insignia-aceptacion-${trabajoActivo.acceptance_status.toLowerCase()}`}>
                      {ETIQUETAS_ACEPTACION[trabajoActivo.acceptance_status] ?? trabajoActivo.acceptance_status}
                    </span>
                  </div>
                </div>

                {trabajoActivo.status === "QUEUED" && (
                  <div className="trabajo-progreso-caja">
                    <p>En cola de procesamiento. Esperando asignación...</p>
                    <button className="boton-auxiliar-peligro boton-auxiliar-pequeno" onClick={manejarCancelacionTrabajo} disabled={cargando}>
                      Cancelar Solicitud
                    </button>
                  </div>
                )}

                {trabajoActivo.status === "RUNNING" && (() => {
                  const progreso = (trabajoActivo.usage as { progreso?: ProgresoGeneracionIA } | undefined)?.progreso
                  const esExtenso = trabajoActivo.input_data?.generation_depth === "EXTENDED"
                  const totalPasos = progreso?.total_pasos ?? 0
                  const pasoActual = progreso?.paso_actual ?? 0
                  const pct = totalPasos > 0 ? Math.min(100, Math.round((pasoActual / totalPasos) * 100)) : 0
                  return (
                    <div className="trabajo-progreso-caja">
                      <p>
                        {progreso?.etapa
                          ? progreso.etapa
                          : "El modelo está razonando y generando la propuesta estructurada..."}
                      </p>
                      {totalPasos > 0 && (
                        <>
                          <div className="barra-progreso-ia" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100}>
                            <div className="barra-progreso-ia-relleno" style={{ width: `${Math.max(8, pct)}%` }} />
                          </div>
                          <div className="progreso-meta-ia">
                            <span>Subsección {pasoActual}/{totalPasos}</span>
                            <span>{progreso?.palabras_acumuladas ?? 0} palabras acumuladas</span>
                          </div>
                        </>
                      )}
                      {esExtenso && (
                        <button
                          className="boton-auxiliar-peligro boton-auxiliar-pequeno"
                          style={{ marginTop: "10px" }}
                          onClick={manejarCancelacionTrabajo}
                          disabled={cargando}
                        >
                          Cancelar generación
                        </button>
                      )}
                    </div>
                  )
                })()}

                {trabajoActivo.status === "FAILED" && (
                  <div className="alerta alerta-error" role="alert">
                    <strong>No se pudo completar la generación:</strong>{" "}
                    {trabajoActivo.error_message || trabajoActivo.error_code || "Error desconocido"}
                  </div>
                )}

                {trabajoActivo.status === "SUCCEEDED" && (
                  <div className="trabajo-output-caja">
                    <div className="output-meta" style={{ display: "flex", flexWrap: "wrap", gap: "8px 14px" }}>
                      <span>Proveedor: {trabajoActivo.provider || "No informado"}</span>
                      <span>Modelo: {trabajoActivo.model || "No informado"}</span>
                      {trabajoActivo.output_sha256 && (
                        <span>Hash: <code>{trabajoActivo.output_sha256.slice(0, 12)}...</code></span>
                      )}
                    </div>

                    {tareaSeleccionada?.chapter_no != null && (
                      <div className="diferencia-accion-fila">
                        <button className="boton-auxiliar-secundario boton-auxiliar-pequeno" onClick={manejarCargaDiferencias} disabled={cargando}>
                          {diferencia ? "Actualizar Comparación Diff" : "Comparar impacto en el Capítulo"}
                        </button>
                      </div>
                    )}

                    {diferencia && (
                      <div className="diferencia-visor">
                        <h4>Comparación de Manuscrito (Capítulo {diferencia.chapter_no}):</h4>
                        <div className="diferencia-columnas">
                          <div className="diferencia-columna diferencia-before">
                            <h5>Borrador Actual (v{diferencia.expected_document_version})</h5>
                            <pre className="diferencia-contenido">{diferencia.before_content_md || "(Capítulo vacío)"}</pre>
                          </div>
                          <div className="diferencia-columna diferencia-after">
                            <h5>Propuesta Nueva ({diferencia.operation === "REPLACE_DOCUMENT" ? "Reemplazo completo" : "Nueva sección"})</h5>
                            <pre className="diferencia-contenido">{diferencia.after_content_md}</pre>
                          </div>
                        </div>
                        <div className="diferencia-meta">
                          <small>Hash de propuesta validada: <code>{diferencia.proposal_sha256.slice(0, 16)}...</code></small>
                        </div>
                      </div>
                    )}

                    <div className="output-contenido">
                      <h4>Propuesta Redactada para Revisión Humana:</h4>
                      <IndicadorCumplimientoPrompt informe={trabajoActivo.prompt_compliance_report} idProyecto={idProyecto} />
                      <VisorPropuestaAcademica
                        taskId={trabajoActivo.task_id}
                        outputData={trabajoActivo.output_data}
                      />
                    </div>

                    {trabajoActivo.acceptance_status === "PENDING_ACCEPTANCE" && (
                      <div className="decision-acciones">
                        <div className="franja-propuesta-pendiente" role="status">
                          PROPUESTA NO VÁLIDA HASTA REVISIÓN Y ACEPTACIÓN DEL TESISTA
                        </div>
                        <p className="decision-aviso">
                          <strong>Acción Humana Requerida:</strong> La IA propone; tú decides. Ningún cambio se incorporará a la tesis sin tu aprobación explícita.
                        </p>
                        <div className="acciones-botones">
                          <button
                            className="boton-auxiliar-exito"
                            onClick={manejarAceptacionPropuesta}
                            disabled={cargando || ((trabajoActivo.task_id === "P05" || trabajoActivo.task_id === "P29") && diferencia?.job_id !== trabajoActivo.job_id)}
                          >
                            {diferencia?.job_id === trabajoActivo.job_id ? "Aceptar e incorporar al manuscrito" : "Aceptar resultado de la tarea"}
                          </button>
                          <button
                            className="boton-auxiliar-peligro"
                            onClick={manejarRechazoPropuesta}
                            disabled={cargando}
                          >
                            Rechazar Propuesta
                          </button>
                        </div>
                      </div>
                    )}

                    {trabajoActivo.acceptance_status === "ACCEPTED" && (
                      <div className="decision-resuelto-caja aceptado">
                        ✓ Propuesta aceptada en el proyecto.
                        {trabajoActivo.result_revision_id && (
                          <span> (Revisión #{trabajoActivo.result_revision_id})</span>
                        )}
                        {trabajoActivo.result_execution_id && <span> (Ejecución #{trabajoActivo.result_execution_id})</span>}
                        {trabajoActivo.result_document_revision_id && <span> (Documento {trabajoActivo.result_document_revision_id.slice(0, 8)})</span>}
                      </div>
                    )}

                    {trabajoActivo.acceptance_status === "REJECTED" && (
                      <div className="decision-resuelto-caja rechazado">
                        ✗ Propuesta rechazada. Motivo: {trabajoActivo.decision_reason || "No especificado"}.
                      </div>
                    )}
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      )}

      {pestanaActiva === "lotes" && (
        <div className="pestana-contenido ia-lotes-vista">
          <div className="lotes-barra-lateral">
            <div className="barra-lateral-encabezado">
              <h3>Lotes de Generación</h3>
              <button className="boton-auxiliar-secundario boton-auxiliar-pequeno" onClick={() => void cargarLotes()}>
                Actualizar
              </button>
            </div>
            {puedeEscribir && <div className="formulario-grupo">
              <label>Crear lote (1 a 8 tareas activas)</label>
              {(versionActiva?.tasks ?? []).filter((tarea) => tarea.is_active).map((tarea) => (
                <label key={tarea.task_id} className={`lote-tarea-eleccion ${idsTareasLote.includes(tarea.task_id) ? "seleccionada" : ""}`}>
                  <input type="checkbox" checked={idsTareasLote.includes(tarea.task_id)} disabled={loteOcupado || (!idsTareasLote.includes(tarea.task_id) && idsTareasLote.length >= 8)}
                    onChange={(evento) => establecerIdsTareasLote((actual) => evento.target.checked
                      ? [...actual, tarea.task_id] : actual.filter((identificador) => identificador !== tarea.task_id))} />
                  {tarea.task_id} · {tarea.title}
                </label>
              ))}
              <button className="boton-auxiliar-principal boton-auxiliar-pequeno" disabled={loteOcupado || idsTareasLote.length === 0} onClick={() => void manejarCreacionLote()}>
                {loteOcupado ? "Solicitando…" : `Solicitar lote (${idsTareasLote.length})`}
              </button>
              <small>Este lote envía <code>{"{}"}</code> como entrada de cada tarea. Usa la generación individual cuando debas indicar parámetros distintos.</small>
            </div>}
            {lotes.length === 0 ? (
              <p className="vacio-indicacion">No hay lotes creados.</p>
            ) : (
              <div className="lotes-lista">
                {lotes.map((b) => (
                  <div
                    key={b.batch_id}
                    className={`lote-elemento ${loteSeleccionado?.batch_id === b.batch_id ? "seleccionado" : ""}`}
                    onClick={() => {
                      establecerLoteSeleccionado(b)
                      cargarSintesis(b.batch_id)
                    }}
                  >
                    <div className="lote-titulo">
                      <strong>Lote #{b.batch_id.slice(0, 6)}</strong>
                      <span className={`insignia insignia-pequeno insignia-estado-${b.status.toLowerCase()}`}>
                        {ETIQUETAS_ESTADO[b.status] ?? b.status}
                      </span>
                    </div>
                    <div className="lote-sub">
                      <span>{b.item_count} tareas</span> · <span>v{b.workflow_version_no}</span>
                    </div>
                  </div>
                ))}
              </div>
            )}
          </div>

          <div className="lote-detalle-panel">
            {loteSeleccionado ? (
              <div>
                <div className="lote-encabezado-fila">
                  <div>
                    <h4>Detalle de Lote: <code>{loteSeleccionado.batch_id}</code></h4>
                    <p>Estado: <strong>{ETIQUETAS_ESTADO[loteSeleccionado.status] ?? loteSeleccionado.status}</strong> · Creado: {new Date(loteSeleccionado.created_at).toLocaleString()}</p>
                  </div>
                  {puedeEscribir && loteSeleccionado.status === "QUEUED" && (
                    <button
                      className="boton-auxiliar-peligro boton-auxiliar-pequeno"
                      onClick={async () => {
                        try {
                          await cancelarLoteGeneracion(idProyecto, loteSeleccionado.batch_id, tokenCsrf)
                          await cargarLotes()
                        } catch (errorCapturado) {
                          establecerMensajeError(errorCapturado instanceof Error ? errorCapturado.message : String(errorCapturado))
                        }
                      }}
                    >
                      Cancelar Lote
                    </button>
                  )}
                </div>

                <h5>Tareas en este Lote:</h5>
                <table className="datos-tabla">
                  <thead>
                    <tr>
                      <th>Tarea</th>
                      <th>Estado</th>
                      <th>Job ID</th>
                      <th>Error</th>
                    </tr>
                  </thead>
                  <tbody>
                    {loteSeleccionado.items.map((t) => (
                      <tr key={t.task_id}>
                        <td><strong>{t.task_id}</strong></td>
                        <td><span className="insignia insignia-pequeno">{t.status}</span></td>
                        <td><code>{t.job_id.slice(0, 8)}</code></td>
                        <td>{t.error_message || "-"}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>

                <div className="sintesis-seccion">
                  <div className="seccion-encabezado-fila">
                    <h5>Síntesis del Lote:</h5>
                    {puedeEscribir && <button
                      className="boton-auxiliar-secundario boton-auxiliar-pequeno"
                      onClick={async () => {
                        const trabajosCompletados = loteSeleccionado.items.filter((elemento) => elemento.status === "SUCCEEDED").map((elemento) => elemento.job_id)
                        if (trabajosCompletados.length < 2) {
                          establecerMensajeError("La síntesis requiere al menos dos trabajos completados con éxito en este lote.")
                          return
                        }
                        try {
                          establecerLoteOcupado(true)
                          await crearSintesisLote(
                            idProyecto,
                            loteSeleccionado.batch_id,
                            { job_ids: trabajosCompletados, idempotency_key: generarUuid() },
                            tokenCsrf,
                          )
                          await cargarSintesis(loteSeleccionado.batch_id)
                        } catch (errorCapturado) {
                          establecerMensajeError(errorCapturado instanceof Error ? errorCapturado.message : String(errorCapturado))
                        } finally {
                          establecerLoteOcupado(false)
                        }
                      }}
                      disabled={loteOcupado || loteSeleccionado.items.filter((elemento) => elemento.status === "SUCCEEDED").length < 2}
                    >
                      + Solicitar Nueva Síntesis
                    </button>}
                  </div>
                  <p className="campo-indicacion">Se requieren de 2 a 8 trabajos completados con éxito. Actualiza el lote para consultar su estado.</p>

                  {sintesis.length === 0 ? (
                    <p className="vacio-indicacion">No hay síntesis solicitadas para este lote.</p>
                  ) : (
                    <div className="sintesis-lista">
                      {sintesis.map((s) => (
                        <div key={s.synthesis_id} className="sintesis-tarjeta">
                          <div className="sintesis-encabezado">
                            <strong>Síntesis #{s.synthesis_id.slice(0, 8)}</strong>
                            <span className="insignia insignia-pequeno">{s.status}</span>
                            <span className="insignia insignia-pequeno">{s.decision_status}</span>
                          </div>
                          {s.output_data && (
                            <VisorPropuestaAcademica taskId="SINTESIS_LOTE" outputData={s.output_data} compacto />
                          )}
                          {s.error_message && <p role="alert">{s.error_code ? `${s.error_code}: ` : ""}{s.error_message}</p>}
                          {puedeEscribir && s.status === "QUEUED" && <button className="boton-auxiliar-peligro boton-auxiliar-pequeno" disabled={loteOcupado} onClick={async () => {
                            try {
                              establecerLoteOcupado(true)
                              await cancelarSintesisLote(idProyecto, loteSeleccionado.batch_id, s.synthesis_id, tokenCsrf)
                              await cargarSintesis(loteSeleccionado.batch_id)
                            } catch (errorCapturado) {
                              establecerMensajeError(errorCapturado instanceof Error ? errorCapturado.message : String(errorCapturado))
                            } finally {
                              establecerLoteOcupado(false)
                            }
                          }}>Cancelar síntesis en cola</button>}
                          {puedeEscribir && s.decision_status === "PENDING_REVIEW" && s.status === "SUCCEEDED" && (
                            <div className="decision-fila">
                              <button
                                className="boton-auxiliar-exito boton-auxiliar-pequeno"
                                onClick={async () => {
                                  try {
                                    await decidirSintesisLote(
                                      idProyecto,
                                      loteSeleccionado.batch_id,
                                      s.synthesis_id,
                                      { decision: "ACCEPTED", decision_key: generarUuid() },
                                      tokenCsrf,
                                    )
                                    await cargarSintesis(loteSeleccionado.batch_id)
                                  } catch (errorCapturado) {
                                    establecerMensajeError(errorCapturado instanceof Error ? errorCapturado.message : String(errorCapturado))
                                  }
                                }}
                              >
                                Aceptar informe auxiliar
                              </button>
                              <button
                                className="boton-auxiliar-peligro boton-auxiliar-pequeno"
                                onClick={async () => {
                                  try {
                                    await decidirSintesisLote(
                                      idProyecto,
                                      loteSeleccionado.batch_id,
                                      s.synthesis_id,
                                      { decision: "REJECTED", decision_key: generarUuid() },
                                      tokenCsrf,
                                    )
                                    await cargarSintesis(loteSeleccionado.batch_id)
                                  } catch (errorCapturado) {
                                    establecerMensajeError(errorCapturado instanceof Error ? errorCapturado.message : String(errorCapturado))
                                  }
                                }}
                              >
                                Rechazar
                              </button>
                            </div>
                          )}
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            ) : (
              <p className="vacio-indicacion">Selecciona un lote de la lista izquierda.</p>
            )}
          </div>
        </div>
      )}

      {pestanaActiva === "byoa" && (
        <div className="pestana-contenido byoa-architecture-vista">
          <div className="byoa-tarjeta">
            <div style={{ display: "grid", gridTemplateColumns: "repeat(auto-fit, minmax(180px, 1fr))", gap: "8px", marginBottom: "14px" }}>
              <div style={{ padding: "10px", borderRadius: "8px", border: "1px solid var(--linea)", background: "var(--ed-surface-subtle, #fafafa)" }}>
                <strong style={{ fontSize: "12px", color: "var(--ed-accent, var(--azul-marino))" }}>1. Vincula tu CLI</strong>
                <p style={{ margin: "4px 0 0", fontSize: "11px", color: "var(--ed-text-secondary, var(--atenuado))" }}>Genera tokens revocables acotados solo a este proyecto.</p>
              </div>
              <div style={{ padding: "10px", borderRadius: "8px", border: "1px solid var(--linea)", background: "var(--ed-surface-subtle, #fafafa)" }}>
                <strong style={{ fontSize: "12px", color: "var(--ed-accent, var(--azul-marino))" }}>2. Ejecuta en 1 clic</strong>
                <p style={{ margin: "4px 0 0", fontSize: "11px", color: "var(--ed-text-secondary, var(--atenuado))" }}>Copia el comando (Bash o PowerShell). Sin DATABASE_URL.</p>
              </div>
              <div style={{ padding: "10px", borderRadius: "8px", border: "1px solid var(--linea)", background: "var(--ed-surface-subtle, #fafafa)" }}>
                <strong style={{ fontSize: "12px", color: "var(--ed-accent, var(--azul-marino))" }}>3. Latido en vivo</strong>
                <p style={{ margin: "4px 0 0", fontSize: "11px", color: "var(--ed-text-secondary, var(--atenuado))" }}>Cuando el conector haga polling verás el estado en línea aquí.</p>
              </div>
            </div>

            <h3>Conecta tu runtime local</h3>
            <p>Elige la CLI que ya usas. La aplicación no recibe tu contraseña del proveedor: genera credenciales revocables de TesisMCP y el conector local usa la autenticación que ya configuraste en esa CLI.</p>
            {puedeEscribir && (
              <div className="ia-controles-tarjeta">
                <div className="formulario-grupo">
                  <label htmlFor="byoa-runtime">Agente / runtime</label>
                  <select id="byoa-runtime" value={ejecucionAgente} onChange={(evento) => establecerEjecucionAgente(evento.target.value as EntornoEjecucionAgente)}>
                    <option value="CODEX_CLI">OpenAI Codex CLI (Codex local)</option>
                    <option value="OPENCODE_CLI">OpenCode CLI</option>
                    <option value="ANTIGRAVITY_CLI">Antigravity CLI</option>
                  </select>
                </div>
                <div className="formulario-grupo">
                  <label htmlFor="byoa-name">Nombre de esta conexión</label>
                  <input id="byoa-name" value={nombreAgente} maxLength={100} onChange={(evento) => establecerNombreAgente(evento.target.value)} />
                </div>
                <button className="boton-auxiliar-principal" onClick={() => void manejarCreacionConexionAgente()} disabled={!tokenCsrf || !nombreAgente.trim()}>
                  Vincular runtime
                </button>
              </div>
            )}

            {credencialesAgenteCreadas && (() => {
              const apiBase = typeof window !== "undefined" ? window.location.origin : "http://127.0.0.1:8001"
              const comandoTexto = sistemaTerminalByoa === "BASH"
                ? [
                    `export TESISMCP_API_BASE_URL='${apiBase}'`,
                    `export TESISMCP_MCP_HTTP=1`,
                    `export TESISMCP_CONNECTOR_TOKEN='${credencialesAgenteCreadas.connector_token}'`,
                    `export TESISMCP_MCP_TOKEN='${credencialesAgenteCreadas.mcp_token}'`,
                    `export TESISMCP_RUNTIME=${credencialesAgenteCreadas.runtime}`,
                    `DJANGO_DEBUG=1 .venv/bin/python backend/manage.py run_byoa_connector --runtime ${credencialesAgenteCreadas.runtime}`,
                  ].join("\n")
                : [
                    `$env:TESISMCP_API_BASE_URL='${apiBase}'`,
                    `$env:TESISMCP_MCP_HTTP='1'`,
                    `$env:TESISMCP_CONNECTOR_TOKEN='${credencialesAgenteCreadas.connector_token}'`,
                    `$env:TESISMCP_MCP_TOKEN='${credencialesAgenteCreadas.mcp_token}'`,
                    `$env:TESISMCP_RUNTIME='${credencialesAgenteCreadas.runtime}'`,
                    `$env:DJANGO_DEBUG='1'; .venv\\Scripts\\python.exe backend\\manage.py run_byoa_connector --runtime ${credencialesAgenteCreadas.runtime}`,
                  ].join("\n")
              return (
                <div className="alerta alerta-advertencia" role="status">
                  <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "8px", flexWrap: "wrap", marginBottom: "8px" }}>
                    <strong>Guarda estas credenciales ahora. Solo se muestran una vez.</strong>
                    <div style={{ display: "flex", gap: "6px" }}>
                      <button
                        type="button"
                        className={sistemaTerminalByoa === "BASH" ? "boton-auxiliar-principal" : "boton-auxiliar-secundario"}
                        onClick={() => establecerSistemaTerminalByoa("BASH")}
                      >
                        Linux / macOS (Bash)
                      </button>
                      <button
                        type="button"
                        className={sistemaTerminalByoa === "POWERSHELL" ? "boton-auxiliar-principal" : "boton-auxiliar-secundario"}
                        onClick={() => establecerSistemaTerminalByoa("POWERSHELL")}
                      >
                        Windows (PowerShell)
                      </button>
                    </div>
                  </div>
                  <p style={{ margin: "4px 0", fontSize: "12px" }}>Conector: <code>{credencialesAgenteCreadas.connector_token}</code></p>
                  <p style={{ margin: "4px 0", fontSize: "12px" }}>Token MCP: <code>{credencialesAgenteCreadas.mcp_token}</code></p>
                  <p style={{ margin: "6px 0 4px", fontSize: "12px" }}>
                    Ejecuta esto en tu terminal (el conector consulta el proyecto por HTTPS usando el puente MCP remoto, sin necesitar <code>DATABASE_URL</code>):
                  </p>
                  <pre className="codigo-bloque">{comandoTexto}</pre>
                  <div style={{ display: "flex", gap: "8px", flexWrap: "wrap", marginTop: "8px" }}>
                    <button
                      type="button"
                      className="boton-auxiliar-principal"
                      onClick={() => {
                        void navigator.clipboard?.writeText(comandoTexto)
                        establecerComandoCopiadoByoa(true)
                        window.setTimeout(() => establecerComandoCopiadoByoa(false), 2500)
                      }}
                    >
                      {comandoCopiadoByoa ? "✓ Comando copiado" : "Copiar comando completo"}
                    </button>
                    <button type="button" className="boton-auxiliar-secundario" onClick={() => establecerCredencialesAgenteCreadas(null)}>
                      Ocultar credenciales
                    </button>
                  </div>
                </div>
              )
            })()}

            {puedeEscribir && (
              <section aria-label="Conexiones BYOA registradas">
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "8px", flexWrap: "wrap", marginBottom: "8px" }}>
                  <h4 style={{ margin: 0 }}>Conexiones de este proyecto</h4>
                  <button
                    type="button"
                    className="boton-auxiliar-secundario"
                    onClick={() => void refrescarConexionesByoa()}
                    disabled={actualizandoByoa}
                  >
                    {actualizandoByoa ? "Comprobando…" : "↻ Comprobar estado en vivo"}
                  </button>
                </div>
                {conexionesAgente.length === 0 ? <p className="campo-indicacion">Todavía no hay conexiones BYOA vinculadas.</p> : (
                  <ul style={{ display: "grid", gap: "8px", paddingLeft: 0, listStyle: "none" }}>
                    {conexionesAgente.map((conexion) => {
                      const ultimoLatidoMs = conexion.last_seen_at ? Date.parse(conexion.last_seen_at) : NaN
                      const segundosAtras = Number.isFinite(ultimoLatidoMs)
                        ? Math.max(0, Math.round((Date.now() - ultimoLatidoMs) / 1000))
                        : null
                      const enLinea = conexion.active && segundosAtras !== null && segundosAtras <= 30
                      return (
                        <li
                          key={conexion.id}
                          style={{
                            display: "flex",
                            justifyContent: "space-between",
                            alignItems: "center",
                            gap: "10px",
                            flexWrap: "wrap",
                            padding: "10px 12px",
                            border: "1px solid var(--linea)",
                            borderRadius: "8px",
                            background: "var(--ed-surface, #fff)",
                          }}
                        >
                          <div>
                            <strong>{conexion.name}</strong> · <span>{conexion.runtime}</span>{" "}
                            {!conexion.active ? (
                              <span style={{ fontSize: "11px", color: "var(--rojo)", fontWeight: 600 }}>· Revocada / vencida</span>
                            ) : enLinea ? (
                              <span style={{ fontSize: "11px", color: "var(--verde)", fontWeight: 600 }}>· ● En línea (hace {segundosAtras}s)</span>
                            ) : segundosAtras !== null ? (
                              <span style={{ fontSize: "11px", color: "var(--azul)", fontWeight: 600 }}>· Último latido hace {segundosAtras < 60 ? `${segundosAtras}s` : `${Math.round(segundosAtras / 60)}m`}</span>
                            ) : (
                              <span style={{ fontSize: "11px", color: "var(--ambar)", fontWeight: 600 }}>· Esperando conector local…</span>
                            )}
                          </div>
                          {conexion.active && (
                            <div style={{ display: "flex", gap: "6px", flexWrap: "wrap" }}>
                              <button
                                type="button"
                                className="boton-auxiliar-principal"
                                onClick={() => {
                                  establecerUsarByoa(true)
                                  establecerConexionAgenteSeleccionada(conexion.id)
                                  establecerPestanaActiva("propuestas")
                                }}
                              >
                                Usar en Generación →
                              </button>
                              <button
                                type="button"
                                className="boton-auxiliar-secundario"
                                onClick={() => void manejarRevocacionConexionAgente(conexion.id)}
                              >
                                Revocar
                              </button>
                            </div>
                          )}
                        </li>
                      )
                    })}
                  </ul>
                )}
              </section>
            )}

            <h3>Arquitectura BYOA (Bring Your Own Agent) & Servidor MCP</h3>
            <p>
              TesisMCP delega la ejecución en un runtime local seleccionado por el usuario. En esta versión los adaptadores disponibles son Codex CLI, OpenCode CLI y Antigravity CLI; conectar cualquier otra aplicación requiere implementar y probar su adaptador.
            </p>

            <div className="byoa-diagrama-flujo">
              <div className="byoa-caja web-caja">
                <strong>Web TesisMCP</strong>
                <p>Navegador del Tesista</p>
                <small>Inicia tareas, revisa diffs y decide</small>
              </div>
              <div className="byoa-flecha">⇄ (API REST)</div>
              <div className="byoa-caja backend-caja">
                <strong>Backend Django</strong>
                <p>PostgreSQL + pgvector</p>
                <small>Autorización, estados y versiones</small>
              </div>
              <div className="byoa-flecha">⇄ (MCP)</div>
              <div className="byoa-caja mcp-caja">
                <strong>Servidor MCP</strong>
                <p>mcp_server</p>
                <small>Búsqueda, pasajes, capítulos</small>
              </div>
              <div className="byoa-flecha">⇄</div>
              <div className="byoa-caja agent-caja">
                <strong>Runtime elegido</strong>
                <p>Codex CLI / OpenCode / Antigravity</p>
                <small>Razona, consulta herramientas</small>
              </div>
            </div>

            <div className="byoa-reglas">
              <h4>Garantías de Seguridad y Rigor Académico:</h4>
              <ul>
                <li><strong>Cero auto-aprobación del modelo:</strong> El agente puede redactar y proponer, pero jamás puede aprobar directamente su propia salida ni sobrescribir el manuscrito sin revisión humana.</li>
                <li><strong>Permisos por identidad:</strong> El servidor MCP valida tokens y membresías en la base de datos; el agente no puede acceder a proyectos ni fuentes ajenas.</li>
                <li><strong>Privacidad de credenciales:</strong> TesisMCP no solicita tus claves privadas de suscripciones comerciales; tu agente se ejecuta en tu propio equipo.</li>
              </ul>
            </div>

            <div className="byoa-configuracion">
              <h4>Configuración Local de MCP:</h4>
              <p>El cliente MCP debe iniciar el proceso desde la raíz del proyecto renovado. Configura en tu entorno local la conexión a PostgreSQL y un token MCP emitido para tu cuenta; no pegues el token en la web ni en documentos compartidos.</p>
              <pre className="codigo-bloque">
{`{
  "mcpServers": {
    "tesismcp": {
      "command": "python",
      "args": ["-m", "mcp_server.server"]
    }
  }
}`}
              </pre>
              <p>Variables requeridas para ese proceso: <code>DATABASE_URL</code> y <code>TESISMCP_MCP_TOKEN</code>; en desarrollo local, <code>DJANGO_DEBUG=1</code>. Usa el Python del entorno del proyecto. La guía de <code>mcp_server/README.md</code> explica cómo emitir el token y arrancar el servicio.</p>
            </div>
          </div>
        </div>
      )}
    </main>
  )
}
