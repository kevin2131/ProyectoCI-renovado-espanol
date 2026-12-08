import { useEffect, useMemo, useRef, useState } from "react"
import { IndicadorCarga } from "../base"
import {
  aceptarPropuesta,
  cancelarTrabajoGeneracion,
  generarPropuesta,
  listarTrabajosGeneracion,
  mejorarInstruccionPrompt,
  obtenerDiferenciasDocumentoGenerado,
  obtenerTrabajoGeneracion,
  rechazarPropuesta,
  recopilarContextoExtractosFuentes,
  type TonoPromptMaster,
} from "../../api/generacion"
import { actualizarPromptVigente, obtenerEstadoRecorrido } from "../../api/recorridos"
import { PASOS_PUNTO_CERO } from "../etiquetasComunes"
import { listarFuentes } from "../../api/fuentes"
import { obtenerProyecto } from "../../api/proyectos"
import { listarConexionesAgente, type ConexionAgente } from "../../api/agentes"
import { CajaApiKeyIA } from "../../funcionalidades/ia/CajaApiKeyIA"
import { IndicadorCumplimientoPrompt } from "../../funcionalidades/ia/IndicadorCumplimientoPrompt"
import { VisorPropuestaAcademica } from "../../funcionalidades/ia/VisorPropuestaAcademica"
import { TextoInlineEnriquecido } from "./textoEnriquecido"
import type {
  DiferenciasDocumento,
  DocumentoFuente,
  EstadoRecorrido,
  ProfundidadGeneracion,
  ProgresoGeneracionIA,
  TareaRecorrido,
  TrabajoGeneracionIA,
} from "../../api/tipos"

const PASOS_REDACCION_EXTENSA = new Set(["P05", "P06", "P07", "P08", "P19", "P29"])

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

interface EstadoLocalPanelIA {
  idTarea?: string
  profundidad?: ProfundidadGeneracion
  usarByoa?: boolean
  idConexion?: string
  instruccionChat?: string
}

function leerEstadoLocalPanelIA(idProyecto: string, numeroCapitulo: number | null): EstadoLocalPanelIA | null {
  try {
    if (typeof window === "undefined") return null
    const raw = window.sessionStorage.getItem(`tesismcp:panel-ia:${idProyecto}:${numeroCapitulo ?? "all"}`)
    return raw ? (JSON.parse(raw) as EstadoLocalPanelIA) : null
  } catch {
    return null
  }
}

export type InsumoExternoBorrador = {
  id: string
  origen: "OBSERVACION_ASESOR" | "APORTE_AYUDANTE"
  titulo: string
  texto: string
  citaBloque?: string
}

/**
 * Panel lateral derecho estilo Google Docs para solicitar, revisar (diff) y
 * aceptar o rechazar borradores asistidos vinculados al capítulo abierto.
 */
export function PanelBorradorAsistido({
  idProyecto,
  numeroCapitulo,
  tokenCsrf,
  puedeEscribir,
  versionEstado,
  alRecargarDocumento,
  alCambiarVersionEstado,
  alNoAutorizado,
  insumoExterno,
  alLimpiarInsumoExterno,
}: {
  idProyecto: string
  numeroCapitulo: number | null
  tokenCsrf: string
  puedeEscribir: boolean
  versionEstado: number
  alRecargarDocumento: () => void
  alCambiarVersionEstado?: (nuevaVersion: number) => void
  alNoAutorizado: () => void
  insumoExterno?: InsumoExternoBorrador | null
  alLimpiarInsumoExterno?: () => void
}) {
  const inicialLocal = useRef<EstadoLocalPanelIA | null>(leerEstadoLocalPanelIA(idProyecto, numeroCapitulo)).current
  const [recorrido, establecerRecorrido] = useState<EstadoRecorrido | null>(null)
  const [idTarea, establecerIdTarea] = useState<string>(() => inicialLocal?.idTarea || (numeroCapitulo === 1 ? "P05" : "P01"))
  const [profundidad, establecerProfundidad] = useState<ProfundidadGeneracion>(
    () => inicialLocal?.profundidad || "STANDARD",
  )
  const [tonoPrompt, establecerTonoPrompt] = useState<TonoPromptMaster>("ACADEMICO_FORMAL")
  const [focoPrompt, establecerFocoPrompt] = useState("")
  const [guardandoPlantilla, establecerGuardandoPlantilla] = useState(false)
  const [usarByoa, establecerUsarByoa] = useState(() => Boolean(inicialLocal?.usarByoa))
  const [conexiones, establecerConexiones] = useState<ConexionAgente[]>([])
  const [idConexion, establecerIdConexion] = useState(() => inicialLocal?.idConexion || "")
  const [fuentes, establecerFuentes] = useState<DocumentoFuente[]>([])
  const [instruccionChat, establecerInstruccionChat] = useState(() => inicialLocal?.instruccionChat || "")
  const [promptBaseEditable, establecerPromptBaseEditable] = useState("")
  const [trabajo, establecerTrabajo] = useState<TrabajoGeneracionIA | null>(null)
  const [diferencia, establecerDiferencia] = useState<DiferenciasDocumento | null>(null)
  const [motivoRechazo, establecerMotivoRechazo] = useState("Requiere mayor respaldo documental antes de incorporar.")
  const [cargando, establecerCargando] = useState(false)
  const [mejorandoPrompt, establecerMejorandoPrompt] = useState(false)
  const [errorLocal, establecerErrorLocal] = useState<string | null>(null)
  const [avisoLocal, establecerAvisoLocal] = useState<string | null>(null)
  const refPoll = useRef<number | null>(null)
  const refDiffCargadoId = useRef<string | null>(null)
  const refSaltarAutoProfundidad = useRef(Boolean(inicialLocal?.profundidad))

  useEffect(() => {
    if (!insumoExterno) return
    const prefijo =
      insumoExterno.origen === "OBSERVACION_ASESOR"
        ? `Atender observación del asesor (${insumoExterno.titulo}): ${insumoExterno.texto}`
        : `Incorporar aporte de ayudante externo (${insumoExterno.titulo}): ${insumoExterno.texto}`
    const conFragmento = insumoExterno.citaBloque
      ? `${prefijo}\n\nFragmento observado: «${insumoExterno.citaBloque}»`
      : prefijo
    establecerInstruccionChat(conFragmento)
  }, [insumoExterno])

  useEffect(() => {
    const guardado = leerEstadoLocalPanelIA(idProyecto, numeroCapitulo)
    if (guardado) {
      if (guardado.idTarea) establecerIdTarea(guardado.idTarea)
      if (guardado.profundidad) {
        refSaltarAutoProfundidad.current = true
        establecerProfundidad(guardado.profundidad)
      }
      if (typeof guardado.usarByoa === "boolean") establecerUsarByoa(guardado.usarByoa)
      if (typeof guardado.idConexion === "string") establecerIdConexion(guardado.idConexion)
      if (!insumoExterno && typeof guardado.instruccionChat === "string") establecerInstruccionChat(guardado.instruccionChat)
    }
  }, [idProyecto, numeroCapitulo])

  useEffect(() => {
    try {
      if (typeof window === "undefined") return
      window.sessionStorage.setItem(
        `tesismcp:panel-ia:${idProyecto}:${numeroCapitulo ?? "all"}`,
        JSON.stringify({
          idTarea,
          profundidad,
          usarByoa,
          idConexion,
          instruccionChat,
        } satisfies EstadoLocalPanelIA),
      )
    } catch {
      /* ignorar cuota o modo privado */
    }
  }, [idProyecto, numeroCapitulo, idTarea, profundidad, usarByoa, idConexion, instruccionChat])

  useEffect(() => {
    let activo = true
    obtenerEstadoRecorrido(idProyecto)
      .then((wf) => {
        if (!activo) return
        establecerRecorrido(wf)
        const todas = (wf.published ?? wf.draft)?.tasks ?? []
        const filtradas = numeroCapitulo === null ? todas : todas.filter((t) => t.chapter_no === numeroCapitulo)
        const idsCapitulo = new Set((filtradas.length > 0 ? filtradas : todas).map((t) => t.task_id))
        listarTrabajosGeneracion(idProyecto)
          .then(async (trabajos) => {
            if (!activo || !Array.isArray(trabajos) || trabajos.length === 0) return
            const delCapitulo = trabajos.filter((t) => idsCapitulo.has(t.task_id))
            const elegido =
              delCapitulo.find((t) => t.status === "QUEUED" || t.status === "RUNNING") ??
              delCapitulo.find((t) => t.status === "SUCCEEDED" && t.acceptance_status === "PENDING_ACCEPTANCE") ??
              delCapitulo[0]
            if (!elegido) return
            establecerTrabajo(elegido)
            if (
              puedeEscribir &&
              elegido.status === "SUCCEEDED" &&
              elegido.acceptance_status === "PENDING_ACCEPTANCE" &&
              !PASOS_PUNTO_CERO.has(elegido.task_id) &&
              refDiffCargadoId.current !== elegido.job_id
            ) {
              refDiffCargadoId.current = elegido.job_id
              try {
                const diff = await obtenerDiferenciasDocumentoGenerado(idProyecto, elegido.job_id)
                if (activo) establecerDiferencia(diff)
              } catch { /* diff opcional */ }
            } else if (elegido.status === "QUEUED" || elegido.status === "RUNNING") {
              if (refPoll.current !== null) window.clearInterval(refPoll.current)
              refPoll.current = window.setInterval(async () => {
                try {
                  const actual = await obtenerTrabajoGeneracion(idProyecto, elegido.job_id)
                  if (!activo) return
                  establecerTrabajo(actual)
                  if (actual.status === "SUCCEEDED") {
                    if (refPoll.current !== null) {
                      window.clearInterval(refPoll.current)
                      refPoll.current = null
                    }
                    if (
                      puedeEscribir &&
                      actual.acceptance_status === "PENDING_ACCEPTANCE" &&
                      !PASOS_PUNTO_CERO.has(actual.task_id) &&
                      refDiffCargadoId.current !== actual.job_id
                    ) {
                      refDiffCargadoId.current = actual.job_id
                      try {
                        const diff = await obtenerDiferenciasDocumentoGenerado(idProyecto, elegido.job_id)
                        if (activo) establecerDiferencia(diff)
                      } catch { /* diff opcional */ }
                    }
                  } else if (actual.status === "FAILED" || actual.status === "CANCELLED") {
                    if (refPoll.current !== null) {
                      window.clearInterval(refPoll.current)
                      refPoll.current = null
                    }
                  }
                } catch { /* silenciar error transitorio */ }
              }, 2000)
            }
          })
          .catch(() => {})
      })
      .catch(() => {})
    if (puedeEscribir) {
      listarConexionesAgente(idProyecto)
        .then((lista) => {
          if (!activo) return
          const seguras = Array.isArray(lista?.items) ? lista.items.filter((c) => c.active) : []
          establecerConexiones(seguras)
          if (seguras.length > 0 && !idConexion) establecerIdConexion(seguras[0].id)
        })
        .catch(() => {})
    }
    listarFuentes(idProyecto)
      .then((res) => {
        if (activo) establecerFuentes(Array.isArray(res) ? res : [])
      })
      .catch(() => {})
    return () => {
      activo = false
      if (refPoll.current !== null) window.clearInterval(refPoll.current)
    }
  }, [idProyecto, numeroCapitulo, puedeEscribir])

  const tareasCapitulo = useMemo<TareaRecorrido[]>(() => {
    const todas = (recorrido?.published ?? recorrido?.draft)?.tasks ?? []
    if (numeroCapitulo === null) return todas
    const filtradas = todas.filter((t: TareaRecorrido) => t.chapter_no === numeroCapitulo)
    if (numeroCapitulo === 1) {
      const sinPuntoCero = filtradas.filter((t) => !PASOS_PUNTO_CERO.has(t.task_id))
      if (sinPuntoCero.length > 0) return sinPuntoCero
    }
    return filtradas.length > 0 ? filtradas : todas
  }, [recorrido, numeroCapitulo])

  const tareaActivaSeleccionada = useMemo(
    () => tareasCapitulo.find((t) => t.task_id === idTarea) ?? null,
    [tareasCapitulo, idTarea],
  )
  const promptBaseOriginal = tareaActivaSeleccionada?.prompt?.prompt_text ?? ""

  useEffect(() => {
    establecerPromptBaseEditable(promptBaseOriginal)
  }, [promptBaseOriginal, idTarea])

  useEffect(() => {
    if (tareasCapitulo.length > 0 && !tareasCapitulo.some((t) => t.task_id === idTarea)) {
      establecerIdTarea(tareasCapitulo[0].task_id)
    }
  }, [tareasCapitulo, idTarea])

  useEffect(() => {
    if (refSaltarAutoProfundidad.current) {
      refSaltarAutoProfundidad.current = false
      return
    }
    establecerProfundidad(PASOS_REDACCION_EXTENSA.has(idTarea) ? "EXTENDED" : "STANDARD")
  }, [idTarea])

  async function cancelarEnCurso() {
    if (!trabajo || !puedeEscribir) return
    try {
      const actualizado = await cancelarTrabajoGeneracion(idProyecto, trabajo.job_id, tokenCsrf)
      establecerTrabajo(actualizado)
      if (refPoll.current !== null) {
        window.clearInterval(refPoll.current)
        refPoll.current = null
      }
      establecerCargando(false)
      establecerAvisoLocal("Generación cancelada por el usuario.")
    } catch (causa) {
      establecerErrorLocal(causa instanceof Error ? causa.message : "No se pudo cancelar el trabajo.")
    }
  }

  async function solicitarBorrador() {
    if (!puedeEscribir || cargando) return
    establecerCargando(true)
    establecerErrorLocal(null)
    establecerAvisoLocal(null)
    establecerDiferencia(null)
    try {
      let versionVigente = versionEstado
      try {
        const proyectoActual = await obtenerProyecto(idProyecto)
        versionVigente = proyectoActual.state_version
        if (versionVigente !== versionEstado) {
          alCambiarVersionEstado?.(versionVigente)
        }
      } catch {
        /* conservar versionEstado si la consulta de respaldo falla */
      }
      const idsFuentesVerificadas = fuentes
        .filter((f) => f.verification_status === "TEXT_CHECKED")
        .map((f) => f.source_id)
      const contextRefs = await recopilarContextoExtractosFuentes(idProyecto, idsFuentesVerificadas)
      const creado = await generarPropuesta(
        idProyecto,
        idTarea,
        {
          idempotency_key: generarUuid(),
          expected_state_version: versionVigente,
          context_refs: contextRefs,
          input_data: {
            ...(numeroCapitulo !== null ? { chapter_no: numeroCapitulo } : {}),
            ...(instruccionChat.trim() ? { user_instruction: instruccionChat.trim() } : {}),
            tone: tonoPrompt,
            ...(focoPrompt.trim() ? { focus: focoPrompt.trim() } : {}),
            ...(PASOS_REDACCION_EXTENSA.has(idTarea) && !usarByoa ? { generation_depth: profundidad } : {}),
            source_ids: idsFuentesVerificadas,
          },
          ...(promptBaseEditable.trim() && promptBaseEditable.trim() !== promptBaseOriginal.trim()
            ? { prompt_override: promptBaseEditable.trim() }
            : {}),
          ...(usarByoa && idConexion ? { execution_mode: "BYOA" as const, agent_connection_id: idConexion } : {}),
        },
        tokenCsrf,
      )
      establecerTrabajo(creado)
      const verificar = async (jobId: string) => {
        const actual = await obtenerTrabajoGeneracion(idProyecto, jobId)
        establecerTrabajo(actual)
        if (actual.status === "SUCCEEDED") {
          if (refPoll.current !== null) {
            window.clearInterval(refPoll.current)
            refPoll.current = null
          }
          if (
            puedeEscribir &&
            actual.acceptance_status === "PENDING_ACCEPTANCE" &&
            !PASOS_PUNTO_CERO.has(actual.task_id) &&
            refDiffCargadoId.current !== jobId
          ) {
            refDiffCargadoId.current = jobId
            try {
              const diff = await obtenerDiferenciasDocumentoGenerado(idProyecto, jobId)
              establecerDiferencia(diff)
            } catch { /* diff opcional */ }
          }
          establecerCargando(false)
        } else if (actual.status === "FAILED" || actual.status === "CANCELLED") {
          if (actual.status === "FAILED") {
            establecerErrorLocal(actual.error_message || actual.error_code || "No se pudo completar la generación.")
          }
          if (refPoll.current !== null) {
            window.clearInterval(refPoll.current)
            refPoll.current = null
          }
          establecerCargando(false)
        }
      }
      if (creado.status === "SUCCEEDED") {
        await verificar(creado.job_id)
      } else {
        if (refPoll.current !== null) window.clearInterval(refPoll.current)
        refPoll.current = window.setInterval(() => {
          void verificar(creado.job_id).catch(() => {})
        }, 1500)
      }
    } catch (causa) {
      const msg = causa instanceof Error ? causa.message : "No se pudo solicitar el borrador asistido."
      if (msg.includes("401")) alNoAutorizado()
      establecerErrorLocal(msg)
      establecerCargando(false)
    }
  }

  async function aceptarCambio() {
    if (!trabajo || cargando) return
    establecerCargando(true)
    establecerErrorLocal(null)
    try {
      const res = await aceptarPropuesta(
        idProyecto,
        trabajo.job_id,
        {
          expected_state_version: diferencia?.expected_state_version ?? versionEstado,
          decision_key: generarUuid(),
          expected_document_version: diferencia?.expected_document_version,
          proposal_sha256: diferencia?.proposal_sha256,
        },
        tokenCsrf,
      )
      establecerTrabajo((prev) => (prev ? { ...prev, acceptance_status: "ACCEPTED" } : prev))
      establecerAvisoLocal(res.result_document_revision_id ? "Cambio aceptado e incorporado al manuscrito." : "Propuesta aceptada por el tesista.")
      alRecargarDocumento()
      obtenerProyecto(idProyecto)
        .then((actualizado) => alCambiarVersionEstado?.(actualizado.state_version))
        .catch(() => {})
    } catch (causa) {
      establecerErrorLocal(causa instanceof Error ? causa.message : "No se pudo aceptar la propuesta.")
    } finally {
      establecerCargando(false)
    }
  }

  async function rechazarCambio() {
    if (!trabajo || cargando) return
    establecerCargando(true)
    establecerErrorLocal(null)
    try {
      await rechazarPropuesta(
        idProyecto,
        trabajo.job_id,
        {
          decision_key: generarUuid(),
          reason: motivoRechazo.trim() || "Rechazado por criterio del tesista.",
        },
        tokenCsrf,
      )
      establecerTrabajo((prev) => (prev ? { ...prev, acceptance_status: "REJECTED" } : prev))
      establecerAvisoLocal("Propuesta rechazada y registrada en auditoría sin modificar el manuscrito.")
    } catch (causa) {
      establecerErrorLocal(causa instanceof Error ? causa.message : "No se pudo rechazar la propuesta.")
    } finally {
      establecerCargando(false)
    }
  }

  const fuentesVerificadas = fuentes.filter((f) => f.verification_status === "TEXT_CHECKED").length
  const promptModificado = promptBaseEditable.trim() !== promptBaseOriginal.trim()
  const tareaSeleccionadaInactiva = tareasCapitulo.find((t) => t.task_id === idTarea)?.is_active === false
  const etiquetaEstadoTrabajo = (estado: string) =>
    ({
      QUEUED: "En cola",
      RUNNING: "Generando",
      SUCCEEDED: "Listo para revisar",
      FAILED: "No completado",
      CANCELLED: "Cancelado",
    })[estado] ?? estado
  const etiquetaAceptacionTrabajo = (aceptacion: string) =>
    ({
      PENDING_ACCEPTANCE: "Pendiente de aprobación",
      ACCEPTED: "Aplicado",
      REJECTED: "Rechazado",
    })[aceptacion] ?? aceptacion

  return (
    <div className="panel-borrador-asistido ia-panel">
      <div className="ia-cabecera">
        <div className="ia-cabecera-fila">
          <strong className="ia-cabecera-titulo">✦ Asistente IA</strong>
          <span className="ed-badge accent">
            {fuentes.length > 0
              ? `${fuentesVerificadas}/${fuentes.length} fuentes`
              : "Sin fuentes"}
            {tareasCapitulo.length > 0 ? ` · ${tareasCapitulo.length} pasos` : ""}
          </span>
        </div>
        <p className="ia-subtitulo-gobernanza">
          Revisión humana obligatoria antes de aplicar cambios.
        </p>
      </div>

      {errorLocal && <div className="aviso aviso-error" role="alert">{errorLocal}</div>}
      {avisoLocal && <div className="aviso" role="status">{avisoLocal}</div>}

      {insumoExterno && (
        <div className="ia-insumo-tarjeta" data-testid="insumo-externo-activo">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "6px" }}>
            <strong>
              {insumoExterno.origen === "OBSERVACION_ASESOR"
                ? "Atendiendo observación del asesor"
                : "Usando aporte de ayudante"}
            </strong>
            {alLimpiarInsumoExterno && (
              <button
                type="button"
                className="texto-enlace"
                style={{ fontSize: "11px" }}
                onClick={alLimpiarInsumoExterno}
              >
                Quitar
              </button>
            )}
          </div>
          <span>{insumoExterno.titulo}</span>
        </div>
      )}

      <div style={{ display: "grid", gap: "6px" }}>
        <select
          className="ia-select-editorial"
          value={idTarea}
          onChange={(e) => establecerIdTarea(e.target.value)}
          disabled={cargando}
        >
          {tareasCapitulo.length === 0 ? (
            <option value="P01">P01 · Delimitación inicial</option>
          ) : (
            tareasCapitulo.map((t) => (
              <option key={t.task_id} value={t.task_id}>
                {t.task_id} · {t.title}{t.is_active ? "" : " (Inactiva)"}
              </option>
            ))
          )}
        </select>

        {tareaSeleccionadaInactiva && (
          <div className="aviso" role="status" style={{ fontSize: "11px", padding: "6px 8px" }}>
            Esta tarea está desactivada en el recorrido; actívala en Recorrido para generarla.
          </div>
        )}

        {PASOS_REDACCION_EXTENSA.has(idTarea) && !usarByoa && (
          <select
            className="ia-select-editorial"
            aria-label="Profundidad de redacción"
            value={profundidad}
            onChange={(e) => establecerProfundidad(e.target.value as ProfundidadGeneracion)}
            disabled={cargando}
          >
            <option value="EXTENDED">Redacción multi-pasada con RAG (recomendado)</option>
            <option value="STANDARD">Estándar (1 llamada rápida)</option>
          </select>
        )}

        <div style={{ display: "grid", gap: "8px" }}>
          <label style={{ display: "grid", gap: "3px", fontSize: "11px", fontWeight: 600, color: "var(--ed-muted)" }}>
            Tono académico
            <select
              className="ia-select-editorial"
              value={tonoPrompt}
              onChange={(e) => establecerTonoPrompt(e.target.value as TonoPromptMaster)}
              disabled={cargando || mejorandoPrompt}
            >
              <option value="ACADEMICO_FORMAL">Académico formal</option>
              <option value="ANALITICO_CRITICO">Analítico-crítico</option>
              <option value="TECNICO_APLICADO">Técnico-aplicado</option>
            </select>
          </label>
          <label style={{ display: "grid", gap: "3px", fontSize: "11px", fontWeight: 600, color: "var(--ed-muted)" }}>
            Foco opcional
            <input
              type="text"
              className="ia-select-editorial"
              value={focoPrompt}
              onChange={(e) => establecerFocoPrompt(e.target.value)}
              placeholder="Ej. normativa UTP, pymes de servicios…"
              disabled={cargando || mejorandoPrompt}
            />
          </label>
        </div>
      </div>

      <details className="ia-config-acordeon">
        <summary>
          <span>⚙ Plantilla maestra y configuración</span>
          <span style={{ fontSize: "10.5px", color: "var(--ed-muted)", fontWeight: 500 }}>
            {conexiones.length > 0 && usarByoa ? `BYOA (${conexiones[0].name})` : "Cola servidor"}
            {promptModificado ? " · Editada" : ""}
          </span>
        </summary>
        <div className="ia-config-cuerpo">
          <CajaApiKeyIA tokenCsrf={tokenCsrf} compacto />
          <div style={{ fontSize: "11px", color: "var(--ed-muted)" }}>
            Conector: <b>{conexiones.length > 0 ? `BYOA (${conexiones[0].name})` : "Cola servidor / BYOA"}</b>
          </div>
          {conexiones.length > 0 && (
            <label style={{ display: "flex", alignItems: "center", gap: "6px", fontSize: "11.5px", color: "var(--ed-text)" }}>
              <input type="checkbox" checked={usarByoa} onChange={(e) => establecerUsarByoa(e.target.checked)} />
              <span>Usar agente BYOA ({conexiones[0].name})</span>
            </label>
          )}
          <div style={{ display: "grid", gap: "6px" }}>
            <label style={{ fontSize: "11px", fontWeight: 600, color: "var(--ed-text)" }}>
              Plantilla maestra del paso {idTarea} {promptModificado ? "(sin guardar)" : ""}
            </label>
            <textarea
              aria-label="Prompt base del paso"
              value={promptBaseEditable}
              onChange={(e) => establecerPromptBaseEditable(e.target.value)}
              rows={5}
              disabled={cargando || guardandoPlantilla}
              className="ia-select-editorial"
              style={{ fontSize: "11px", resize: "vertical" }}
            />
            {puedeEscribir && (
              <div style={{ display: "flex", gap: "6px", flexWrap: "wrap" }}>
                <button
                  type="button"
                  className="ed-btn ed-btn-primary"
                  style={{ height: "26px", fontSize: "11px", padding: "0 10px" }}
                  disabled={cargando || guardandoPlantilla || !promptModificado || promptBaseEditable.trim().length < 10}
                  onClick={async () => {
                    establecerGuardandoPlantilla(true)
                    establecerErrorLocal(null)
                    try {
                      const actualizado = await actualizarPromptVigente(
                        idProyecto,
                        idTarea,
                        { prompt_text: promptBaseEditable.trim() },
                        tokenCsrf,
                      )
                      establecerPromptBaseEditable(actualizado.prompt_text)
                      const wfNuevo = await obtenerEstadoRecorrido(idProyecto)
                      establecerRecorrido(wfNuevo)
                      establecerAvisoLocal(`Plantilla personalizada de ${idTarea} guardada.`)
                    } catch (err) {
                      establecerErrorLocal(err instanceof Error ? err.message : "No se pudo guardar la plantilla.")
                    } finally {
                      establecerGuardandoPlantilla(false)
                    }
                  }}
                >
                  {guardandoPlantilla ? <IndicadorCarga>Guardando…</IndicadorCarga> : "Guardar plantilla del paso"}
                </button>
                <button
                  type="button"
                  className="ed-btn ed-btn-ghost"
                  style={{ height: "26px", fontSize: "11px", padding: "0 10px" }}
                  disabled={cargando || guardandoPlantilla}
                  onClick={async () => {
                    establecerGuardandoPlantilla(true)
                    establecerErrorLocal(null)
                    try {
                      const restaurado = await actualizarPromptVigente(
                        idProyecto,
                        idTarea,
                        { reset_to_default: true },
                        tokenCsrf,
                      )
                      establecerPromptBaseEditable(restaurado.prompt_text)
                      const wfNuevo = await obtenerEstadoRecorrido(idProyecto)
                      establecerRecorrido(wfNuevo)
                      establecerAvisoLocal(`Plantilla maestra UTP de ${idTarea} restablecida.`)
                    } catch (err) {
                      establecerErrorLocal(err instanceof Error ? err.message : "No se pudo restablecer la plantilla.")
                    } finally {
                      establecerGuardandoPlantilla(false)
                    }
                  }}
                >
                  Restablecer UTP
                </button>
              </div>
            )}
          </div>
        </div>
      </details>

      <div className="ia-chips-fila" aria-label="Acciones rápidas de redacción">
        {[
          { etiqueta: "Redactar con fuentes", texto: "Redactar párrafo con fuentes verificadas" },
          { etiqueta: "Resumir antecedentes", texto: "Resumir antecedentes del proyecto" },
          { etiqueta: "Alinear con P04", texto: "Alinear con delimitación P04" },
        ].map((chip) => (
          <button
            key={chip.etiqueta}
            type="button"
            className="ia-chip-accion"
            onClick={() => establecerInstruccionChat(chip.texto)}
            disabled={cargando}
            title={chip.texto}
          >
            {chip.etiqueta}
          </button>
        ))}
      </div>

      <div className="ia-compositor">
        <textarea
          value={instruccionChat}
          onChange={(e) => establecerInstruccionChat(e.target.value)}
          placeholder="La estructura base del paso se respeta automáticamente. Indica aquí tu enfoque, contexto o énfasis (o usa Mejorar instrucción)…"
          rows={3}
          disabled={cargando || mejorandoPrompt}
        />
        <div className="ia-compositor-pie" style={{ flexWrap: "wrap", gap: "6px" }}>
          <span style={{ fontSize: "11px", color: "var(--ed-muted)", marginRight: "auto" }}>Paso {idTarea}</span>
          <button
            type="button"
            className="ed-btn"
            style={{ fontSize: "11px", padding: "5px 9px" }}
            title="Prompt Master: convierte una idea breve en una instrucción académica completa usando el contexto del proyecto"
            disabled={!puedeEscribir || cargando || mejorandoPrompt || instruccionChat.trim().length < 2}
            onClick={async () => {
              establecerErrorLocal(null)
              establecerAvisoLocal(null)
              establecerMejorandoPrompt(true)
              try {
                const res = await mejorarInstruccionPrompt(
                  idProyecto,
                  {
                    raw_instruction: instruccionChat.trim(),
                    chapter_no: numeroCapitulo,
                    task_id: idTarea,
                    tone: tonoPrompt,
                    depth: profundidad,
                    focus: focoPrompt.trim(),
                  },
                  tokenCsrf,
                )
                if (res.improved_instruction?.trim()) {
                  establecerInstruccionChat(res.improved_instruction.trim())
                  establecerAvisoLocal("Instrucción mejorada con Prompt Master. Revísala o ajusta lo que necesites antes de generar.")
                }
              } catch (err) {
                establecerErrorLocal(
                  err instanceof Error ? err.message : "No se pudo mejorar la instrucción con IA.",
                )
              } finally {
                establecerMejorandoPrompt(false)
              }
            }}
          >
            {mejorandoPrompt ? <IndicadorCarga>Mejorando…</IndicadorCarga> : "Mejorar instrucción"}
          </button>
          <button
            type="button"
            className="ed-btn ed-btn-primary"
            disabled={!puedeEscribir || cargando || mejorandoPrompt || tareaSeleccionadaInactiva}
            onClick={() => void solicitarBorrador()}
          >
            {cargando ? <IndicadorCarga>Generando…</IndicadorCarga> : "Solicitar al Asistente IA"}
          </button>
        </div>
      </div>

      {trabajo && (
        <article className="ia-estado-tarjeta">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "6px", fontSize: "11px" }}>
            <strong>{trabajo.task_id} · {etiquetaEstadoTrabajo(trabajo.status)}</strong>
            <span className={`ed-badge ${trabajo.acceptance_status === "ACCEPTED" ? "ok" : trabajo.status === "FAILED" ? "warn" : ""}`}>
              {etiquetaAceptacionTrabajo(trabajo.acceptance_status)}
            </span>
          </div>

          {(trabajo.status === "RUNNING" || trabajo.status === "QUEUED") && (() => {
            const progreso = (trabajo.usage as { progreso?: ProgresoGeneracionIA } | undefined)?.progreso
            const totalPasos = progreso?.total_pasos ?? 0
            const pasoActual = progreso?.paso_actual ?? 0
            const pct = totalPasos > 0 ? Math.min(100, Math.round((pasoActual / totalPasos) * 100)) : 0
            return (
              <div className="ia-progreso-caja">
                <span><IndicadorCarga>{progreso?.etapa || "Procesando propuesta asistida..."}</IndicadorCarga></span>
                {totalPasos > 0 && (
                  <>
                    <div className="barra-progreso-ia" role="progressbar" aria-valuenow={pct} aria-valuemin={0} aria-valuemax={100}>
                      <div className="barra-progreso-ia-relleno" style={{ width: `${Math.max(8, pct)}%` }} />
                    </div>
                    <div className="progreso-meta-ia">
                      <span>{pasoActual}/{totalPasos}</span>
                      <span>{progreso?.palabras_acumuladas ?? 0} pal.</span>
                    </div>
                  </>
                )}
                {trabajo.input_data?.generation_depth === "EXTENDED" && puedeEscribir && (
                  <button
                    type="button"
                    className="ed-btn ed-btn-ghost"
                    style={{ height: "24px", fontSize: "10.5px", padding: "0 8px", justifySelf: "start" }}
                    onClick={() => void cancelarEnCurso()}
                  >
                    Cancelar
                  </button>
                )}
              </div>
            )
          })()}

          {trabajo.status === "SUCCEEDED" && trabajo.output_data && (
            <>
              <IndicadorCumplimientoPrompt informe={trabajo.prompt_compliance_report} idProyecto={idProyecto} compacto />
              <VisorPropuestaAcademica taskId={trabajo.task_id} outputData={trabajo.output_data} compacto />
            </>
          )}

          {diferencia && (
            <div style={{ display: "grid", gap: "6px", fontSize: "11.5px" }}>
              <div className="ia-diff-antes">
                <strong>Antes (manuscrito actual):</strong>
                <div className="ia-diff-texto">
                  <TextoInlineEnriquecido
                    texto={(diferencia.before_tree?.blocks ?? []).map((b) => ("text" in b ? b.text : "")).filter(Boolean).join("\n\n") || "(Sin cambios previos en bloque)"}
                  />
                </div>
              </div>
              <div className="ia-diff-despues">
                <strong>Después (candidato propuesto):</strong>
                <div className="ia-diff-texto">
                  <TextoInlineEnriquecido
                    texto={(diferencia.after_tree?.blocks ?? []).map((b) => ("text" in b ? b.text : "")).filter(Boolean).join("\n\n") || "(Sin contenido propuesto)"}
                  />
                </div>
              </div>
            </div>
          )}

          {trabajo.acceptance_status === "PENDING_ACCEPTANCE" && trabajo.status === "SUCCEEDED" && puedeEscribir && (
            <div style={{ display: "grid", gap: "6px" }}>
              <button type="button" className="ed-btn ed-btn-primary" disabled={cargando} onClick={() => void aceptarCambio()}>
                Aceptar e incorporar cambio
              </button>
              <input
                type="text"
                className="ia-select-editorial"
                value={motivoRechazo}
                onChange={(e) => establecerMotivoRechazo(e.target.value)}
                placeholder="Motivo de rechazo…"
                aria-label="Motivo de rechazo"
              />
              <button type="button" className="ed-btn ed-btn-ghost" disabled={cargando} onClick={() => void rechazarCambio()}>
                Rechazar con motivo
              </button>
            </div>
          )}
        </article>
      )}
    </div>
  )
}
