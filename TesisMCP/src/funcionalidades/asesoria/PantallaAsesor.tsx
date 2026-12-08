import { useCallback, useEffect, useRef, useState } from "react"
import { useNavigate } from "react-router"
import { IndicadorCarga } from "../../aplicacion/base"
import { ErrorAPI } from "../../api/cliente"
import { obtenerDocumentoCapitulo, obtenerEstadoCapitulo } from "../../api/capitulos"
import { validarCapituloPreEnvio, type ResultadoValidacionPreEnvio } from "../../aplicacion/editor/validadorPreEnvio"
import { limpiarSintaxisMarkdown } from "../../aplicacion/editor/textoEnriquecido"
import {
  agregarComentario,
  crearInvitacionApoyo,
  enviarDecisionCapitulo,
  obtenerPanelAsesor,
  obtenerInstantaneaCapituloAPI,
  listarInstantaneasCapituloAPI,
  listarComentarios,
  listarContribucionesApoyo,
  listarInvitacionesApoyo,
  resolverComentario,
  revocarInvitacionApoyo,
  enviarCapitulo,
  obtenerNotaAsesorCapitulo,
  guardarNotaAsesorCapitulo,
} from "../../api/revisiones"
import {
  listarFuentes,
  listarVinculosEvidencia,
  revisarVinculoEvidencia,
  urlPdfOriginal,
} from "../../api/fuentes"
import { obtenerEstadoRecorrido } from "../../api/recorridos"
import { RenderProsaMarkdown } from "../ia/VisorPropuestaAcademica"
import {
  asociarSeleccionABloque,
  extraerBloquesInstantanea,
  mapearAnclajeBloqueAMarkdown,
} from "./anclajeBloque"
import { VisorBloquesInstantanea } from "./VisorBloquesInstantanea"
import { InformeCalidad } from "../../aplicacion/editor/InformeCalidad"
import { construirReferenciasDesdeInstantanea } from "../../aplicacion/editor/fuentesCita"
import { useIndicadorPestanas } from "../../aplicacion/useIndicadorPestanas"
import type {
  ProyectoPanelAsesor,
  DocumentoCapitulo,
  DetalleInstantaneaCapituloAPI,
  ResumenInstantaneaCapituloAPI,
  EstadoCapitulo,
  EstadoProyecto,
  ResumenProyecto,
  ComentarioRevision,
  UsuarioSesion,
  ContribucionApoyo,
  InvitacionApoyo,
  DocumentoFuente,
  TareaRecorrido,
  VinculoEvidencia,
  RubricaAsesor,
} from "../../api/tipos"

interface PropiedadesPantallaAsesor {
  proyecto: ResumenProyecto
  detalles: EstadoProyecto
  usuario: UsuarioSesion
  tokenCsrf: string
  alVolver: () => void
  alNoAutorizado: () => void
  alPerderAcceso: () => void
  alCerrarSesion: () => Promise<void>
}

type PestanaAsesor = "revision" | "evidencias" | "resumen_asesor" | "apoyos"
type AnclajeComentario = {
  idInstantanea: string; start_cp: number; end_cp: number; selected_text: string
  block?: { block_id: string; segment_index: number; start_cp: number; end_cp: number }
}

export default function PantallaAsesor({
  proyecto,
  tokenCsrf,
  alNoAutorizado,
  alPerderAcceso,
}: PropiedadesPantallaAsesor) {
  const esAsesor = proyecto.role === "ADVISOR"
  const esPropietarioLocal = proyecto.role === "OWNER"
  const [pestana, establecerPestana] = useState<PestanaAsesor>("revision")
  const refTabs = useIndicadorPestanas<HTMLDivElement>(pestana)
  const [numeroCapitulo, establecerNumeroCapitulo] = useState(1)

  const [cargando, establecerCargando] = useState(true)
  const [errorLocal, establecerError] = useState<string | null>(null)
  const [aviso, establecerAviso] = useState<string | null>(null)

  // Datos del capítulo y de la instantánea.
  const [estadoCapitulo, establecerEstadoCapitulo] = useState<EstadoCapitulo | null>(null)
  const [documentoCapitulo, establecerDocumentoCapitulo] = useState<DocumentoCapitulo | null>(null)
  const [instantaneas, establecerInstantaneas] = useState<ResumenInstantaneaCapituloAPI[]>([])
  const [idInstantaneaSeleccionada, establecerIdInstantaneaSeleccionada] = useState<string | null>(null)
  const [detalleInstantaneaActiva, establecerDetalleInstantaneaActiva] = useState<DetalleInstantaneaCapituloAPI | null>(null)

// Observaciones.
  const [comentariosLocales, establecerComentarios] = useState<ComentarioRevision[]>([])
  const [textoNuevoComentario, establecerTextoNuevoComentario] = useState("")
  const [anclajeComentario, establecerAnclajeComentario] = useState<AnclajeComentario | null>(null)
  const refTextoDocumento = useRef<HTMLDivElement | null>(null)
  const [enviandoComentario, establecerEnviandoComentario] = useState(false)

// Decisiones del asesor.
  const [motivoDecision, establecerMotivoDecision] = useState("")
  const [procesandoDecision, establecerProcesandoDecision] = useState(false)
  const [enviandoCapitulo, establecerEnviandoCapitulo] = useState(false)
  const [advertenciasPreEnvio, establecerAdvertenciasPreEnvio] = useState<ResultadoValidacionPreEnvio | null>(null)
  const [tareasPendientesEnvio, establecerTareasPendientesEnvio] = useState<Array<{ task_id: string; title: string }>>([])

// Panel del asesor con varios proyectos.
  const [proyectosAsesor, establecerProyectosAsesor] = useState<ProyectoPanelAsesor[]>([])
  const [cargandoPanelPrincipal, establecerCargandoPanelPrincipal] = useState(false)

  // Vínculos de evidencia para revisión del asesor.
  const [vinculosEvidencia, establecerVinculosEvidencia] = useState<VinculoEvidencia[]>([])
  const [cargandoVinculos, establecerCargandoVinculos] = useState(false)
  const [notasRevisionEvidencia, establecerNotasRevisionEvidencia] = useState<Record<number, string>>({})
  const [revisandoEvidenciaId, establecerRevisandoEvidenciaId] = useState<number | null>(null)

  // Support Invitations
  const [invitacionesApoyo, establecerInvitacionesApoyo] = useState<InvitacionApoyo[]>([])
  const [cargandoApoyo, establecerCargandoApoyo] = useState(false)
  const [contribucionesInvitacionSeleccionada, establecerContribucionesInvitacionSeleccionada] = useState<{ id: string; items: ContribucionApoyo[] } | null>(null)

  // New Support Invitation Form
  const [nuevoCorreoApoyo, establecerNuevoCorreoApoyo] = useState("")
  const [nuevoIdTareaApoyo, establecerNuevoIdTareaApoyo] = useState("")
  const [nuevasInstruccionesApoyo, establecerNuevasInstruccionesApoyo] = useState("")
  const [creandoApoyo, establecerCreandoApoyo] = useState(false)
  const [nuevoEnlaceApoyo, establecerNuevoEnlaceApoyo] = useState<string | null>(null)
  const [fuentesApoyo, establecerFuentesApoyo] = useState<DocumentoFuente[]>([])
  const [idsFuentesApoyoSeleccionadas, establecerIdsFuentesApoyoSeleccionadas] = useState<string[]>([])
  const [cargandoFuentesApoyo, establecerCargandoFuentesApoyo] = useState(false)
  const [tareasApoyo, establecerTareasApoyo] = useState<TareaRecorrido[]>([])
  const [cargandoTareasApoyo, establecerCargandoTareasApoyo] = useState(false)

  const secuenciaCarga = useRef(0)
  const navegar = useNavigate()
  const [modoLectura, establecerModoLectura] = useState<"comentada" | "comparar">("comentada")
  const [idSnapBase, establecerIdSnapBase] = useState("")
  const [idSnapDestino, establecerIdSnapDestino] = useState("")
  const [detalleSnapBase, establecerDetalleSnapBase] = useState<DetalleInstantaneaCapituloAPI | null>(null)
  const [detalleSnapDestino, establecerDetalleSnapDestino] = useState<DetalleInstantaneaCapituloAPI | null>(null)
  const [cargandoComparacion, establecerCargandoComparacion] = useState(false)

  const [rubrica, establecerRubrica] = useState<RubricaAsesor>({
    rigor: false,
    citas: false,
    redaccion: false,
    sin_placeholders: false,
  })
  const [notaPrivada, establecerNotaPrivada] = useState("")
  const [cargandoNotaAsesor, establecerCargandoNotaAsesor] = useState(false)
  const [guardandoNotaAsesor, establecerGuardandoNotaAsesor] = useState(false)
  const [notaAsesorEstado, establecerNotaAsesorEstado] = useState<string | null>(null)
  const [invitandoAyudante, establecerInvitandoAyudante] = useState(false)

  useEffect(() => {
    if (instantaneas.length < 2) {
      establecerModoLectura("comentada")
      establecerIdSnapBase("")
      establecerIdSnapDestino("")
      return
    }
    establecerIdSnapDestino((prev) => (prev && instantaneas.some((s) => s.id === prev) ? prev : instantaneas[0].id))
    establecerIdSnapBase((prev) => (prev && instantaneas.some((s) => s.id === prev) ? prev : instantaneas[1].id))
  }, [instantaneas])

  useEffect(() => {
    if (modoLectura !== "comparar" || !idSnapBase || !idSnapDestino) return
    let activo = true
    establecerCargandoComparacion(true)
    Promise.all([
      obtenerInstantaneaCapituloAPI(proyecto.project_id, numeroCapitulo, idSnapBase),
      obtenerInstantaneaCapituloAPI(proyecto.project_id, numeroCapitulo, idSnapDestino),
    ])
      .then(([base, destino]) => {
        if (!activo) return
        establecerDetalleSnapBase(base)
        establecerDetalleSnapDestino(destino)
      })
      .catch(() => {
        if (!activo) return
        establecerDetalleSnapBase(null)
        establecerDetalleSnapDestino(null)
      })
      .finally(() => {
        if (activo) establecerCargandoComparacion(false)
      })
    return () => {
      activo = false
    }
  }, [modoLectura, idSnapBase, idSnapDestino, proyecto.project_id, numeroCapitulo])

  useEffect(() => {
    if (!esAsesor) return
    let activo = true
    establecerCargandoNotaAsesor(true)
    establecerNotaAsesorEstado(null)
    obtenerNotaAsesorCapitulo(proyecto.project_id, numeroCapitulo)
      .then((res) => {
        if (!activo) return
        establecerRubrica(res.rubric)
        establecerNotaPrivada(res.private_note)
      })
      .catch(() => {})
      .finally(() => {
        if (activo) establecerCargandoNotaAsesor(false)
      })
    return () => {
      activo = false
    }
  }, [esAsesor, proyecto.project_id, numeroCapitulo])

  async function manejarGuardarNotaAsesor() {
    if (!esAsesor || guardandoNotaAsesor) return
    establecerGuardandoNotaAsesor(true)
    establecerNotaAsesorEstado(null)
    try {
      const res = await guardarNotaAsesorCapitulo(
        proyecto.project_id,
        numeroCapitulo,
        rubrica,
        notaPrivada,
        tokenCsrf,
      )
      establecerRubrica(res.rubric)
      establecerNotaPrivada(res.private_note)
      establecerNotaAsesorEstado("Guardado en el proyecto")
    } catch (causa) {
      establecerError(causa instanceof Error ? causa.message : "No se pudo guardar la rúbrica ni la nota privada.")
    } finally {
      establecerGuardandoNotaAsesor(false)
    }
  }

  function resolverObservacionEnEditor(c: ComentarioRevision) {
    try {
      window.sessionStorage.setItem(
        "tesismcp_editor_ai_handoff",
        JSON.stringify({
          projectId: proyecto.project_id,
          chapterNo: numeroCapitulo,
          insumo: {
            id: `obs-${c.comment_id}`,
            origen: "OBSERVACION_ASESOR",
            titulo: `${c.author} (${new Date(c.created_at).toLocaleDateString()})`,
            texto: c.body,
            citaBloque: c.selected_text || undefined,
          },
        }),
      )
    } catch {
      // Ignorar si sessionStorage no está disponible
    }
    navegar(`/proyectos/${encodeURIComponent(proyecto.project_id)}/editor`)
  }

  const puedeComentarInstantanea = esAsesor && estadoCapitulo?.status === "READY"
    && !!idInstantaneaSeleccionada && idInstantaneaSeleccionada === estadoCapitulo.submitted_snapshot_id
    && detalleInstantaneaActiva?.id === idInstantaneaSeleccionada

  function capturarAnclajeComentario() {
    if (!puedeComentarInstantanea || !detalleInstantaneaActiva || !refTextoDocumento.current) return
    const seleccionLocal = window.getSelection()
    if (!seleccionLocal || seleccionLocal.isCollapsed || seleccionLocal.rangeCount === 0) return
    const rangoLocal = seleccionLocal.getRangeAt(0)
    const contenedor = refTextoDocumento.current
    if (!contenedor.contains(rangoLocal.startContainer) || !contenedor.contains(rangoLocal.endContainer)) return

    const resolverSpanBloque = (nodo: Node): HTMLElement | null => {
      const el = nodo.nodeType === Node.ELEMENT_NODE ? (nodo as Element) : nodo.parentElement
      return el ? (el.closest("[data-anchor-block-id]") as HTMLElement | null) : null
    }
    const spanInicio = resolverSpanBloque(rangoLocal.startContainer)
    const spanFin = resolverSpanBloque(rangoLocal.endContainer)
    if (contenedor.querySelector("[data-anchor-block-id]")) {
      if (!spanInicio || !spanFin || spanInicio !== spanFin) {
        establecerError("Selecciona texto dentro de un solo párrafo, encabezado, elemento de lista o leyenda.")
        return
      }
      const blockId = spanInicio.getAttribute("data-anchor-block-id") || ""
      const segmentIndex = Number(spanInicio.getAttribute("data-anchor-segment") ?? "0")
      const anterior = rangoLocal.cloneRange()
      anterior.selectNodeContents(spanInicio)
      anterior.setEnd(rangoLocal.startContainer, rangoLocal.startOffset)
      const hastaLocal = rangoLocal.cloneRange()
      hastaLocal.selectNodeContents(spanInicio)
      hastaLocal.setEnd(rangoLocal.endContainer, rangoLocal.endOffset)
      const textoSpan = spanInicio.textContent ?? ""
      const inicioUtf16 = anterior.toString().length
      const finUtf16 = hastaLocal.toString().length
      const textoSeleccionado = textoSpan.slice(inicioUtf16, finUtf16)
      if (!textoSeleccionado || textoSeleccionado !== rangoLocal.toString()) {
        establecerError("La selección no coincide con el texto del bloque. Vuelve a seleccionar el fragmento.")
        return
      }
      const startCpBloque = Array.from(textoSpan.slice(0, inicioUtf16)).length
      const endCpBloque = Array.from(textoSpan.slice(0, finUtf16)).length
      const mapeado = mapearAnclajeBloqueAMarkdown(
        detalleInstantaneaActiva,
        blockId,
        segmentIndex,
        startCpBloque,
        endCpBloque,
        textoSeleccionado,
      )
      if (!mapeado) {
        establecerError("No se pudo mapear el fragmento seleccionado al bloque de la instantánea.")
        return
      }
      establecerAnclajeComentario({
        idInstantanea: detalleInstantaneaActiva.id,
        start_cp: mapeado.start_cp,
        end_cp: mapeado.end_cp,
        selected_text: textoSeleccionado,
        block: mapeado.block,
      })
      establecerError(null)
      return
    }

    const anterior = rangoLocal.cloneRange()
    anterior.selectNodeContents(contenedor)
    anterior.setEnd(rangoLocal.startContainer, rangoLocal.startOffset)
    const hastaLocal = rangoLocal.cloneRange()
    hastaLocal.selectNodeContents(contenedor)
    hastaLocal.setEnd(rangoLocal.endContainer, rangoLocal.endOffset)

    const fuente = detalleInstantaneaActiva.content_md
    const inicioUtf16Local = anterior.toString().length
    const finUtf16Local = hastaLocal.toString().length
    const textoSeleccionado = fuente.slice(inicioUtf16Local, finUtf16Local)
    if (!textoSeleccionado || textoSeleccionado !== rangoLocal.toString()) {
      establecerError("La selección no coincide con el texto de la instantánea. Vuelve a seleccionar el fragmento.")
      return
    }
    const bloque = asociarSeleccionABloque(detalleInstantaneaActiva, inicioUtf16Local, finUtf16Local, textoSeleccionado)
    if (detalleInstantaneaActiva.document_revision_id && !bloque) {
      establecerError("Selecciona texto dentro de un solo párrafo, encabezado, elemento de lista o leyenda. No incluyas la sintaxis Markdown.")
      return
    }
    establecerAnclajeComentario({
      idInstantanea: detalleInstantaneaActiva.id,
      start_cp: Array.from(fuente.slice(0, inicioUtf16Local)).length,
      end_cp: Array.from(fuente.slice(0, finUtf16Local)).length,
      selected_text: textoSeleccionado,
      block: bloque ?? undefined,
    })
    establecerError(null)
  }

  // Carga los datos de revisión del capítulo.
  const cargarDatosRevision = useCallback(async (chNo: number) => {
    const secuenciaLocal = ++secuenciaCarga.current
    establecerCargando(true)
    establecerError(null)
    establecerIdInstantaneaSeleccionada(null)
    establecerDetalleInstantaneaActiva(null)
    establecerAnclajeComentario(null)
    try {
      const [st, documentoTemporal, snaps, comunicaciones] = await Promise.all([
        obtenerEstadoCapitulo(proyecto.project_id, chNo),
        obtenerDocumentoCapitulo(proyecto.project_id, chNo),
        listarInstantaneasCapituloAPI(proyecto.project_id, chNo),
        listarComentarios(proyecto.project_id, chNo),
      ])
      if (secuenciaLocal !== secuenciaCarga.current) return
      establecerEstadoCapitulo(st)
      establecerDocumentoCapitulo(documentoTemporal)
      establecerInstantaneas(Array.isArray(snaps) ? snaps : [])
      establecerComentarios(Array.isArray(comunicaciones) ? comunicaciones : [])

      // En borrador o corrección el texto editable es la vista inicial; las
      // instantáneas previas permanecen disponibles en el selector.
      const instantaneaInicial = st.status === "READY" ? st.submitted_snapshot_id
        : st.status === "APPROVED" ? st.approved_snapshot_id : null
      if (instantaneaInicial) {
        establecerIdInstantaneaSeleccionada(instantaneaInicial)
        obtenerInstantaneaCapituloAPI(proyecto.project_id, chNo, instantaneaInicial)
          .then((detalle) => {
            if (secuenciaLocal === secuenciaCarga.current) establecerDetalleInstantaneaActiva(detalle)
          })
          .catch((causa) => {
            if (secuenciaLocal === secuenciaCarga.current) establecerError(causa instanceof Error ? causa.message : "No se pudo cargar la instantánea enviada.")
          })
      }
    } catch (causa) {
      if (secuenciaLocal !== secuenciaCarga.current) return
      if (causa instanceof ErrorAPI && causa.status === 401) alNoAutorizado()
      else if (causa instanceof ErrorAPI && causa.status === 404) alPerderAcceso()
      else establecerError(causa instanceof Error ? causa.message : "Error al cargar datos del capítulo")
    } finally {
      if (secuenciaLocal === secuenciaCarga.current) establecerCargando(false)
    }
  }, [proyecto.project_id, alNoAutorizado, alPerderAcceso])

  useEffect(() => {
    establecerAdvertenciasPreEnvio(null)
    establecerTareasPendientesEnvio([])
    void cargarDatosRevision(numeroCapitulo)
  }, [numeroCapitulo, cargarDatosRevision])

  // Carga los detalles de la instantánea seleccionada.
  async function manejarSeleccionInstantanea(idInstantanea: string) {
    establecerAnclajeComentario(null)
    establecerDetalleInstantaneaActiva(null)
    if (!idInstantanea) {
      establecerIdInstantaneaSeleccionada(null)
      establecerDetalleInstantaneaActiva(null)
      try {
        const comunicaciones = await listarComentarios(proyecto.project_id, numeroCapitulo)
        establecerComentarios(comunicaciones)
      } catch (causa) {
        establecerError(causa instanceof Error ? causa.message : "No se pudieron cargar las observaciones históricas.")
      }
      return
    }
    establecerIdInstantaneaSeleccionada(idInstantanea)
    establecerCargando(true)
    try {
      const [detalleLocal, comunicaciones] = await Promise.all([
        obtenerInstantaneaCapituloAPI(proyecto.project_id, numeroCapitulo, idInstantanea),
        listarComentarios(proyecto.project_id, numeroCapitulo),
      ])
      establecerDetalleInstantaneaActiva(detalleLocal)
      establecerComentarios(comunicaciones)
    } catch (causa) {
      if (causa instanceof ErrorAPI && causa.status === 401) alNoAutorizado()
      else if (causa instanceof ErrorAPI && causa.status === 404) alPerderAcceso()
      establecerError(causa instanceof Error ? causa.message : "Error al cargar la instantánea")
    } finally {
      establecerCargando(false)
    }
  }

// Cargar vínculos de evidencia desde el montaje para mostrar métricas de integridad en vivo.
  useEffect(() => {
    let activo = true
    establecerCargandoVinculos(true)
    listarVinculosEvidencia(proyecto.project_id)
      .then((lista) => { if (activo) establecerVinculosEvidencia(Array.isArray(lista) ? lista : []) })
      .catch((causa) => {
        if (!activo) return
        if (causa instanceof ErrorAPI && causa.status === 401) alNoAutorizado()
        else if (causa instanceof ErrorAPI && causa.status === 404) alPerderAcceso()
        else establecerError(causa instanceof Error ? causa.message : "No se pudieron cargar los vínculos de evidencia.")
      })
      .finally(() => { if (activo) establecerCargandoVinculos(false) })
    return () => { activo = false }
  }, [proyecto.project_id, alNoAutorizado, alPerderAcceso])

  async function manejarRevisionVinculoEvidencia(vinculo: VinculoEvidencia, decision: "CONFIRMED" | "REJECTED") {
    if (!esAsesor || revisandoEvidenciaId !== null) return
    establecerRevisandoEvidenciaId(vinculo.evidence_link_id)
    establecerError(null)
    establecerAviso(null)
    try {
      const nota = notasRevisionEvidencia[vinculo.evidence_link_id] ?? ""
      const actualizado = await revisarVinculoEvidencia(
        proyecto.project_id, vinculo.evidence_link_id, decision, nota, tokenCsrf,
      )
      establecerVinculosEvidencia((actuales) => actuales.map((item) => (
        item.evidence_link_id === actualizado.evidence_link_id ? actualizado : item
      )))
      establecerNotasRevisionEvidencia((actuales) => {
        const copia = { ...actuales }
        delete copia[vinculo.evidence_link_id]
        return copia
      })
      establecerAviso(`Vínculo #${vinculo.evidence_link_id} marcado como ${decision === "CONFIRMED" ? "CONFIRMADO" : "RECHAZADO"}.`)
    } catch (causa) {
      if (causa instanceof ErrorAPI && causa.status === 401) alNoAutorizado()
      else establecerError(causa instanceof Error ? causa.message : "No se pudo registrar la revisión del vínculo.")
    } finally {
      establecerRevisandoEvidenciaId(null)
    }
  }

// Cargar el panel del asesor con todos los proyectos asignados.
  useEffect(() => {
    if (pestana !== "resumen_asesor" || !esAsesor) return
    establecerCargandoPanelPrincipal(true)
    obtenerPanelAsesor()
      .then((datos) => establecerProyectosAsesor(datos))
      .catch((causa) => establecerError(causa instanceof Error ? causa.message : "Error al cargar dashboard"))
      .finally(() => establecerCargandoPanelPrincipal(false))
  }, [pestana, esAsesor])

// Cargar las invitaciones de apoyo.
  const cargarDatosApoyo = useCallback(async () => {
    establecerCargandoApoyo(true)
    try {
      const respuestaAuxiliar = await listarInvitacionesApoyo(proyecto.project_id)
      establecerInvitacionesApoyo(Array.isArray(respuestaAuxiliar?.items) ? respuestaAuxiliar.items : [])
    } catch (causa) {
      establecerError(causa instanceof Error ? causa.message : "Error al cargar invitaciones de apoyo")
    } finally {
      establecerCargandoApoyo(false)
    }
  }, [proyecto.project_id])

  useEffect(() => {
    if (pestana === "apoyos") {
      void cargarDatosApoyo()
    }
  }, [pestana, cargarDatosApoyo])

  useEffect(() => {
    if (pestana !== "apoyos" || !esPropietarioLocal) return
    let activo = true
    establecerCargandoFuentesApoyo(true)
    listarFuentes(proyecto.project_id)
      .then((elementosLocales) => { if (activo) establecerFuentesApoyo(elementosLocales) })
      .catch((causa) => { if (activo) establecerError(causa instanceof Error ? causa.message : "No se pudieron cargar las fuentes compartibles.") })
      .finally(() => { if (activo) establecerCargandoFuentesApoyo(false) })
    return () => { activo = false }
  }, [pestana, esPropietarioLocal, proyecto.project_id])

  useEffect(() => {
    if (pestana !== "apoyos" || !esPropietarioLocal) return
    let activo = true
    establecerCargandoTareasApoyo(true)
    obtenerEstadoRecorrido(proyecto.project_id)
      .then((estadoLocal) => {
        if (!activo) return
        const tareasLocales = (estadoLocal.published?.tasks ?? []).filter((tarea) => tarea.is_active).sort((a, b) => a.order_index - b.order_index)
        establecerTareasApoyo(tareasLocales)
        establecerNuevoIdTareaApoyo((actual) => tareasLocales.some((tarea) => tarea.task_id === actual) ? actual : tareasLocales[0]?.task_id ?? "")
      })
      .catch((causa) => { if (activo) establecerError(causa instanceof Error ? causa.message : "No se pudieron cargar las tareas activas del recorrido.") })
      .finally(() => { if (activo) establecerCargandoTareasApoyo(false) })
    return () => { activo = false }
  }, [pestana, esPropietarioLocal, proyecto.project_id])

// Enviar el capítulo a revisión del asesor (acción del titular del proyecto).
  async function manejarEnvioCapitulo(forzar = false) {
    if (enviandoCapitulo) return
    establecerEnviandoCapitulo(true)
    establecerError(null)
    establecerAviso(null)
    try {
      // Consultar de nuevo en cada intento: el recorrido puede cambiar en otra sesión.
      const estadoActual = await obtenerEstadoCapitulo(proyecto.project_id, numeroCapitulo)
      if (!Array.isArray(estadoActual.pending_submission_tasks)) {
        throw new Error("No se pudieron comprobar las tareas requeridas del capítulo. Actualiza la página e inténtalo de nuevo.")
      }
      const resultado = validarCapituloPreEnvio(
        documentoCapitulo?.content_tree?.blocks ?? [],
        comentariosLocales,
      )
      establecerTareasPendientesEnvio(estadoActual.pending_submission_tasks)
      if (estadoActual.pending_submission_tasks.length > 0 || (!forzar && resultado.advertencias.length > 0)) {
        establecerAdvertenciasPreEnvio(resultado)
        return
      }
      establecerAdvertenciasPreEnvio(null)
      await enviarCapitulo(proyecto.project_id, numeroCapitulo, tokenCsrf)
      establecerAviso(`Capítulo ${numeroCapitulo} enviado a revisión del asesor. Se ha congelado una instantánea (snapshot).`)
      void cargarDatosRevision(numeroCapitulo)
    } catch (causa) {
      establecerError(causa instanceof Error ? causa.message : "Error al enviar el capítulo a revisión.")
    } finally {
      establecerEnviandoCapitulo(false)
    }
  }

// Agregar una observación (acción del asesor).
  async function manejarAgregarComentario(evento: React.FormEvent) {
    evento.preventDefault()
    if (!textoNuevoComentario.trim()) return
    if (!puedeComentarInstantanea || !detalleInstantaneaActiva || !anclajeComentario
        || anclajeComentario.idInstantanea !== detalleInstantaneaActiva.id
        || Array.from(detalleInstantaneaActiva.content_md).slice(anclajeComentario.start_cp, anclajeComentario.end_cp).join("") !== anclajeComentario.selected_text) {
      establecerError("Selecciona un fragmento de la instantánea vigente antes de registrar la observación.")
      return
    }
    establecerEnviandoComentario(true)
    establecerError(null)
    try {
      await agregarComentario(
        proyecto.project_id,
        numeroCapitulo,
        {
          start_cp: anclajeComentario.start_cp,
          end_cp: anclajeComentario.end_cp,
          selected_text: anclajeComentario.selected_text,
          body: textoNuevoComentario.trim(),
          snapshot_id: anclajeComentario.idInstantanea,
          ...(anclajeComentario.block ? {
            anchor_block_id: anclajeComentario.block.block_id,
            anchor_segment_index: anclajeComentario.block.segment_index,
            anchor_start_cp: anclajeComentario.block.start_cp,
            anchor_end_cp: anclajeComentario.block.end_cp,
          } : {}),
        },
        tokenCsrf,
      )
      establecerTextoNuevoComentario("")
      establecerAnclajeComentario(null)
      establecerAviso("Observación registrada con éxito.")
      const comunicaciones = await listarComentarios(proyecto.project_id, numeroCapitulo)
      establecerComentarios(comunicaciones)
    } catch (causa) {
      establecerError(causa instanceof Error ? causa.message : "Error al registrar la observación.")
    } finally {
      establecerEnviandoComentario(false)
    }
  }

  // Resolve Comment
  async function manejarResolucionComentario(idComentario: number) {
    establecerError(null)
    try {
      await resolverComentario(proyecto.project_id, idComentario, tokenCsrf)
      establecerAviso(`Observación #${idComentario} resuelta.`)
      const comunicaciones = await listarComentarios(proyecto.project_id, numeroCapitulo)
      establecerComentarios(comunicaciones)
    } catch (causa) {
      establecerError(causa instanceof Error ? causa.message : "Error al resolver la observación.")
    }
  }

// Registrar una decisión académica (acción del asesor).
  async function manejarDecision(accion: "REQUEST_CHANGES" | "APPROVE" | "REOPEN") {
    establecerProcesandoDecision(true)
    establecerError(null)
    establecerAviso(null)
    try {
      const actualizado = await enviarDecisionCapitulo(proyecto.project_id, numeroCapitulo, accion, motivoDecision.trim(), tokenCsrf)
      establecerEstadoCapitulo(actualizado)
      establecerMotivoDecision("")
      if (accion === "REQUEST_CHANGES") {
        establecerAviso(`Se han solicitado cambios para el Capítulo ${numeroCapitulo}.`)
      } else if (accion === "APPROVE") {
        establecerAviso(`Capítulo ${numeroCapitulo} APROBADO formalmente por el asesor.`)
      } else {
        establecerAviso(`Capítulo ${numeroCapitulo} reabierto a borrador.`)
      }
      void cargarDatosRevision(numeroCapitulo)
    } catch (causa) {
      if (causa instanceof ErrorAPI && causa.detail.includes("ADVISOR_UNRESOLVED_COMMENTS")) {
        establecerError("No puedes aprobar el capítulo mientras existan observaciones abiertas (OPEN). Resuélvelas primero.")
      } else {
        establecerError(causa instanceof Error ? causa.message : "Error al procesar la decisión.")
      }
    } finally {
      establecerProcesandoDecision(false)
    }
  }

// Crear una invitación de apoyo.
  async function manejarCreacionApoyo(evento: React.FormEvent) {
    evento.preventDefault()
    if (!nuevoCorreoApoyo.trim() || !nuevasInstruccionesApoyo.trim()) return
    establecerCreandoApoyo(true)
    establecerError(null)
    try {
      const invitacionLocal = await crearInvitacionApoyo(
        proyecto.project_id,
        {
          invited_email: nuevoCorreoApoyo.trim(),
          task_id: nuevoIdTareaApoyo.trim(),
          task_instructions: nuevasInstruccionesApoyo.trim(),
          source_ids: idsFuentesApoyoSeleccionadas,
          ttl_hours: 168,
        },
        tokenCsrf,
      )
      if (!invitacionLocal.invite_token_once) throw new Error("El servidor no devolvió el enlace de invitación de un solo uso. No se compartió ningún enlace.")
      const urlInvitacion = new URL(`/apoyos/invitaciones/${encodeURIComponent(invitacionLocal.invitation_id)}`, window.location.origin)
      urlInvitacion.hash = new URLSearchParams({ token: invitacionLocal.invite_token_once }).toString()
      establecerNuevoEnlaceApoyo(urlInvitacion.toString())
      establecerAviso(`Invitación creada para ${invitacionLocal.invited_email}. Copia y comparte este enlace manualmente; el token solo se muestra ahora.`)
      establecerNuevoCorreoApoyo("")
      establecerNuevasInstruccionesApoyo("")
      establecerIdsFuentesApoyoSeleccionadas([])
      void cargarDatosApoyo()
    } catch (causa) {
      establecerError(causa instanceof Error ? causa.message : "Error al crear la invitación de apoyo.")
    } finally {
      establecerCreandoApoyo(false)
    }
  }

  async function copiarEnlaceInvitacionApoyo() {
    if (!nuevoEnlaceApoyo) return
    try {
      if (!navigator.clipboard?.writeText) throw new Error("Portapapeles no disponible")
      await navigator.clipboard.writeText(nuevoEnlaceApoyo)
      establecerAviso("Enlace copiado al portapapeles.")
    } catch {
      establecerError("No se pudo copiar automáticamente. Selecciona y copia el enlace visible.")
    }
  }

  // Revoke Support Invitation
  async function manejarRevocacionApoyo(idInvitacion: string) {
    establecerError(null)
    try {
      await revocarInvitacionApoyo(proyecto.project_id, idInvitacion, tokenCsrf)
      establecerNuevoEnlaceApoyo(null)
      establecerAviso("Invitación revocada.")
      void cargarDatosApoyo()
    } catch (causa) {
      establecerError(causa instanceof Error ? causa.message : "Error al revocar invitación.")
    }
  }

// Consultar las contribuciones de una invitación.
  async function manejarVistaContribuciones(idInvitacion: string) {
    try {
      const respuestaAuxiliar = await listarContribucionesApoyo(proyecto.project_id, idInvitacion)
      establecerContribucionesInvitacionSeleccionada({ id: idInvitacion, items: respuestaAuxiliar.items })
    } catch (causa) {
      establecerError(causa instanceof Error ? causa.message : "Error al cargar contribuciones.")
    }
  }

  const cantidadComentariosAbiertos = comentariosLocales.filter((c) => c.status === "OPEN").length
  const cantidadAbiertosVigentes = comentariosLocales.filter((c) => c.status === "OPEN" && c.snapshot_id === (estadoCapitulo?.submitted_snapshot_id ?? null)).length

  return (
    <main className="asesor-pagina">
          <div className="editorial-page-header" style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: "16px", flexWrap: "wrap" }}>
            <div>
              <h1 className="editorial-page-title">Supervisión, Revisión y Apoyos</h1>
              <p className="editorial-page-sub">
                Revisión anclada de borradores e instantáneas, verificación de vínculos de evidencia, decisiones formales y gestión de ayudantes externos.
              </p>
            </div>
            <span className="ed-badge ok">
              {proyecto.role === "OWNER" ? "Rol: Tesista Titular" : "Rol: Asesor Asignado"}
            </span>
          </div>

          {errorLocal && <div className="capitulo-alerta" role="alert">{errorLocal}</div>}
          {aviso && <div className="capitulo-aviso" role="status">{aviso}</div>}

          <div ref={refTabs} className="editorial-tabs" role="tablist" aria-label="Secciones del panel de asesor">
            <button
              className={`editorial-tab-btn ${pestana === "revision" ? "activo" : ""}`}
              onClick={() => establecerPestana("revision")}
              type="button"
            >
              <span className="material-symbols-outlined" style={{ fontSize: 16 }}>
                rate_review
              </span>
              Revisión activa
            </button>
            <button
              className={`editorial-tab-btn ${pestana === "evidencias" ? "activo" : ""}`}
              onClick={() => establecerPestana("evidencias")}
              type="button"
            >
              <span className="material-symbols-outlined" style={{ fontSize: 16 }}>
                fact_check
              </span>
              Vínculos de evidencia ({vinculosEvidencia.length})
            </button>
            {esAsesor && (
              <button
                className={`editorial-tab-btn ${pestana === "resumen_asesor" ? "activo" : ""}`}
                onClick={() => establecerPestana("resumen_asesor")}
                type="button"
              >
                <span className="material-symbols-outlined" style={{ fontSize: 16 }}>
                  supervisor_account
                </span>
                Cola de tesistas ({proyectosAsesor.length})
              </button>
            )}
            <button
              className={`editorial-tab-btn ${pestana === "apoyos" ? "activo" : ""}`}
              onClick={() => establecerPestana("apoyos")}
              type="button"
            >
              <span className="material-symbols-outlined" style={{ fontSize: 16 }}>
                group_add
              </span>
              Ayudantes externos ({invitacionesApoyo.length})
            </button>
          </div>

{/* PESTAÑA 1: REVISIÓN Y DECISIONES DEL CAPÍTULO */}
          {pestana === "revision" && (
            <div style={{ display: "grid", gap: "18px" }}>
              {/* Barra compacta estilo editorial */}
              <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", rowGap: "20px", columnGap: "24px", flexWrap: "wrap", marginTop: "8px" }}>
                <div style={{ display: "flex", alignItems: "center", gap: "12px", flexWrap: "wrap" }}>
                  <select
                    id="chapter-select"
                    aria-label="Capítulo"
                    className="ed-input ed-review-control-select"
                    value={numeroCapitulo}
                    disabled={enviandoCapitulo}
                    onChange={(evento) => establecerNumeroCapitulo(Number(evento.target.value))}
                    style={{ width: "auto", height: "32px", padding: "0 10px", fontSize: "12.5px" }}
                  >
                    {[1, 2, 3, 4, 5, 6, 7].map((numeroLocal) => (
                      <option key={numeroLocal} value={numeroLocal}>Capítulo {numeroLocal}</option>
                    ))}
                  </select>

                  {estadoCapitulo && (
                    <span className={`ed-badge ${estadoCapitulo.status === "APPROVED" ? "ok" : estadoCapitulo.status === "READY" ? "accent" : estadoCapitulo.status === "CHANGES_REQUESTED" ? "warn" : ""}`}>
                      {({
                        DRAFT: "Borrador",
                        READY: "En revisión",
                        CHANGES_REQUESTED: "Con observaciones",
                        APPROVED: "Aprobado",
                      }[estadoCapitulo.status] ?? estadoCapitulo.status)}
                    </span>
                  )}

                  <select
                    id="snapshot-select"
                    aria-label="Versión de lectura"
                    className="ed-input ed-review-control-select"
                    value={idInstantaneaSeleccionada ?? ""}
                    onChange={(evento) => void manejarSeleccionInstantanea(evento.target.value)}
                    style={{ width: "auto", height: "32px", padding: "0 10px", fontSize: "12.5px" }}
                  >
                    <option value="">Borrador actual en edición</option>
                    {instantaneas.map((s) => (
                      <option key={s.id} value={s.id}>
                        Instantánea #{s.snapshot_no} · v{s.document_revision_no ?? s.format_version} — {new Date(s.created_at).toLocaleDateString()}
                      </option>
                    ))}
                  </select>
                </div>

                <div style={{ display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
                  {instantaneas.length >= 2 && (
                    <div className="ed-segmented" role="group" aria-label="Modo de lectura de instantáneas">
                      <button
                        type="button"
                        className={modoLectura === "comentada" ? "activo" : ""}
                        onClick={() => establecerModoLectura("comentada")}
                      >
                        Lectura comentada
                      </button>
                      <button
                        type="button"
                        className={modoLectura === "comparar" ? "activo" : ""}
                        onClick={() => establecerModoLectura("comparar")}
                      >
                        Comparar v1 vs v2
                      </button>
                    </div>
                  )}

                  {esPropietarioLocal && (estadoCapitulo?.status === "DRAFT" || estadoCapitulo?.status === "CHANGES_REQUESTED") && (
                    <button
                      className="ed-btn ed-btn-primary"
                      type="button"
                      onClick={() => void manejarEnvioCapitulo(false)}
                      disabled={enviandoCapitulo}
                    >
                      {enviandoCapitulo ? <IndicadorCarga>Enviando…</IndicadorCarga> : "Enviar a revisión"}
                    </button>
                  )}
                </div>
              </div>

              {advertenciasPreEnvio && (
                <div
                  data-testid="pre-submit-warnings"
                  role="alert"
                  style={{
                    marginTop: "10px",
                    marginBottom: "10px",
                    padding: "12px 14px",
                    borderRadius: "8px",
                    background: "var(--ed-warn-soft, #fffbeb)",
                    border: "1px solid var(--ed-warn, #fde68a)",
                    color: "var(--ed-text)",
                    fontSize: "12.5px",
                    display: "grid",
                    gap: "8px",
                  }}
                >
                  <strong>Revisión previa antes de enviar el Capítulo {numeroCapitulo}:</strong>
                  {tareasPendientesEnvio.length > 0 && (
                    <>
                      <strong>Completa estas tareas obligatorias antes de enviar:</strong>
                      <ul style={{ margin: 0, paddingLeft: "18px", display: "grid", gap: "3px" }}>
                        {tareasPendientesEnvio.map((tarea) => (
                          <li key={tarea.task_id}>{tarea.task_id} · {tarea.title}</li>
                        ))}
                      </ul>
                    </>
                  )}
                  <ul style={{ margin: 0, paddingLeft: "18px", display: "grid", gap: "3px" }}>
                    {advertenciasPreEnvio.advertencias.map((adv, idx) => (
                      <li key={idx}>{adv}</li>
                    ))}
                  </ul>
                  <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
                    <button
                      type="button"
                      className="boton boton-secundario"
                      onClick={() => establecerAdvertenciasPreEnvio(null)}
                    >
                      Corregir antes de enviar
                    </button>
                    {tareasPendientesEnvio.length === 0 && <button
                      type="button"
                      className="boton boton-principal"
                      disabled={enviandoCapitulo}
                      onClick={() => void manejarEnvioCapitulo(true)}
                    >
                      Confirmar envío de todas formas
                    </button>}
                  </div>
                </div>
              )}

              {cargando ? (
                <div className="capitulo-vacio"><IndicadorCarga>Cargando revisión del capítulo…</IndicadorCarga></div>
              ) : (
                <div className="ed-review-split">
{/* Columna izquierda: documento o contenido de la instantánea */}
                  <section className="ed-chart-surface" style={{ minWidth: 0 }}>
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "10px", flexWrap: "wrap", borderBottom: "1px solid var(--ed-border)", paddingBottom: "10px" }}>
                      <div style={{ minWidth: 0, flex: "1 1 280px" }}>
                        <h2 style={{ margin: 0, fontSize: "15.5px", color: "var(--ed-text)" }}>
                          {detalleInstantaneaActiva
                            ? `Instantánea congelada #${detalleInstantaneaActiva.snapshot_no} (Solo lectura)`
                            : `Borrador del Capítulo ${numeroCapitulo} (Vista de lectura)`}
                        </h2>
                        {detalleInstantaneaActiva && (
                          <details style={{ fontSize: "11px", color: "var(--ed-muted)", marginTop: "4px" }}>
                            <summary style={{ cursor: "pointer" }}>Ver huella criptográfica SHA-256</summary>
                            <div style={{ marginTop: "4px", overflowWrap: "anywhere" }}>
                              <code>{detalleInstantaneaActiva.payload_sha256}</code>
                            </div>
                          </details>
                        )}
                      </div>
                    </div>

                    {modoLectura === "comparar" && instantaneas.length >= 2 ? (
                      <div style={{ display: "grid", gap: "12px", marginTop: "12px" }}>
                        <div style={{ display: "flex", gap: "12px", flexWrap: "wrap", alignItems: "center" }}>
                          <label style={{ fontSize: "12px", display: "flex", alignItems: "center", gap: "6px" }}>
                            Base:
                            <select
                              value={idSnapBase}
                              onChange={(e) => establecerIdSnapBase(e.target.value)}
                              style={{ height: "32px", padding: "0 8px", borderRadius: "6px", border: "1px solid var(--ed-border)" }}
                            >
                              {instantaneas.map((s) => (
                                <option key={s.id} value={s.id}>
                                  Instantánea #{s.snapshot_no} (v{s.document_revision_no ?? s.format_version})
                                </option>
                              ))}
                            </select>
                          </label>
                          <label style={{ fontSize: "12px", display: "flex", alignItems: "center", gap: "6px" }}>
                            Destino:
                            <select
                              value={idSnapDestino}
                              onChange={(e) => establecerIdSnapDestino(e.target.value)}
                              style={{ height: "32px", padding: "0 8px", borderRadius: "6px", border: "1px solid var(--ed-border)" }}
                            >
                              {instantaneas.map((s) => (
                                <option key={s.id} value={s.id}>
                                  Instantánea #{s.snapshot_no} (v{s.document_revision_no ?? s.format_version})
                                </option>
                              ))}
                            </select>
                          </label>
                        </div>

                        {cargandoComparacion ? (
                          <div className="capitulo-vacio"><IndicadorCarga>Cargando comparación de instantáneas…</IndicadorCarga></div>
                        ) : detalleSnapBase && detalleSnapDestino ? (
                          (() => {
                            const parrafosBase = (detalleSnapBase.content_md || "")
                              .split(/\n{2,}/)
                              .map((p) => p.trim())
                              .filter(Boolean)
                            const parrafosDestino = (detalleSnapDestino.content_md || "")
                              .split(/\n{2,}/)
                              .map((p) => p.trim())
                              .filter(Boolean)
                            const setBase = new Set(parrafosBase)
                            const setDestino = new Set(parrafosDestino)
                            const eliminados = parrafosBase.filter((p) => !setDestino.has(p))
                            const agregados = parrafosDestino.filter((p) => !setBase.has(p))
                            if (eliminados.length === 0 && agregados.length === 0) {
                              return <div className="capitulo-vacio">Sin diferencias textuales entre estas dos instantáneas.</div>
                            }
                            return (
                              <div className="ed-diff-box">
                                {eliminados.map((p, i) => (
                                  <div key={`del-${i}`} className="ed-diff-del">
                                    <strong>− v#{detalleSnapBase.snapshot_no}:</strong> {p}
                                  </div>
                                ))}
                                {agregados.map((p, i) => (
                                  <div key={`add-${i}`} className="ed-diff-add">
                                    <strong>+ v#{detalleSnapDestino.snapshot_no}:</strong> {p}
                                  </div>
                                ))}
                              </div>
                            )
                          })()
                        ) : (
                          <div className="capitulo-vacio">Selecciona dos instantáneas válidas para comparar.</div>
                        )}
                      </div>
                    ) : (
                    <>
                    <InformeCalidad
                      idProyecto={proyecto.project_id}
                      numeroCapitulo={numeroCapitulo}
                      revisionId={documentoCapitulo?.revision_id}
                      tokenCsrf={esPropietarioLocal && !detalleInstantaneaActiva ? tokenCsrf : undefined}
                      congelado={detalleInstantaneaActiva?.quality_report}
                    />

                    {(() => {
                      const bloquesInstantanea = extraerBloquesInstantanea(detalleInstantaneaActiva)
                      if (detalleInstantaneaActiva && bloquesInstantanea) {
                        return (
                          <VisorBloquesInstantanea
                            detalle={detalleInstantaneaActiva}
                            bloques={bloquesInstantanea}
                            seleccionable={puedeComentarInstantanea}
                            refContenedor={refTextoDocumento}
                            onMouseUp={capturarAnclajeComentario}
                            onKeyUp={capturarAnclajeComentario}
                          />
                        )
                      }
                      if (puedeComentarInstantanea) {
                        return (
                          <div ref={refTextoDocumento} onMouseUp={capturarAnclajeComentario} onKeyUp={capturarAnclajeComentario} style={{ font: "14px/1.8 'Source Serif 4', Georgia, serif", color: "var(--tinta)", whiteSpace: "pre-wrap" }}>
                            {detalleInstantaneaActiva?.content_md || "Esta instantánea no contiene texto plano."}
                          </div>
                        )
                      }
                      return (
                        <div style={{ font: "14px/1.8 'Source Serif 4', Georgia, serif", color: "var(--tinta)" }}>
                          <RenderProsaMarkdown
                            texto={(detalleInstantaneaActiva ? detalleInstantaneaActiva.content_md : documentoCapitulo?.content_md) || "No hay texto redactado en este capítulo todavía."}
                          />
                        </div>
                      )
                    })()}
                    {(() => {
                      const refsInstantanea = detalleInstantaneaActiva
                        ? construirReferenciasDesdeInstantanea(detalleInstantaneaActiva, [], "APA_7")
                        : []
                      if (refsInstantanea.length === 0) return null
                      return (
                        <footer className="hoja-referencias-pie" style={{ marginTop: "24px", borderTop: "1px solid var(--linea)", paddingTop: "14px" }}>
                          <h4 style={{ margin: "0 0 8px", fontSize: "13px", color: "var(--azul-marino)" }}>
                            Referencias ({refsInstantanea.length})
                          </h4>
                          {refsInstantanea.map((ref) => (
                            <p key={ref.sid} className="referencia-apa-sangria" style={{ fontSize: "12.5px", lineHeight: 1.5, margin: "0 0 6px" }}>
                              {ref.apa}
                            </p>
                          ))}
                        </footer>
                      )
                    })()}
                    </>
                    )}
                  </section>

{/* Columna derecha: observaciones y decisiones académicas */}
                  <aside style={{ display: "grid", gap: "16px", alignContent: "start", minWidth: 0 }}>
                    <div className="ed-comment-card">
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                        <strong style={{ fontSize: "13px" }}>
                          Observaciones del capítulo ({comentariosLocales.length})
                        </strong>
                        {cantidadComentariosAbiertos > 0 && (
                          <span className="ed-badge warn">
                            {cantidadComentariosAbiertos} {cantidadComentariosAbiertos === 1 ? "abierta" : "abiertas"}
                          </span>
                        )}
                      </div>
                      <p style={{ fontSize: "11px", color: "var(--atenuado)" }}>Se muestran todas las versiones. Las observaciones abiertas anteriores también impiden aprobar; consulta su instantánea y la versión vigente antes de resolverlas.</p>

{/* Formulario para agregar una observación (acción del asesor) */}
                    {puedeComentarInstantanea && (
                      <form onSubmit={(evento) => void manejarAgregarComentario(evento)} style={{ marginBottom: "18px", padding: "12px", background: "var(--ed-surface-alt)", borderRadius: "7px", border: "1px solid var(--ed-border)" }}>
                        <strong style={{ fontSize: "12px", display: "block", marginBottom: "6px" }}>Registrar observación como Asesor:</strong>
                        <p style={{ fontSize: "11px", color: "var(--atenuado)" }}>Selecciona con el cursor el fragmento exacto en la instantánea de la izquierda.</p>
                        <div className="revision-comentario-anclaje" style={{ whiteSpace: "pre-wrap" }}>
                          {anclajeComentario?.selected_text ? limpiarSintaxisMarkdown(anclajeComentario.selected_text) : "Aún no has seleccionado un fragmento."}
                        </div>
                        <textarea
                          placeholder="Escribe la observación metodológica o temática…"
                          value={textoNuevoComentario}
                          onChange={(evento) => establecerTextoNuevoComentario(evento.target.value)}
                          style={{ width: "100%", minHeight: "70px", padding: "8px", border: "1px solid var(--linea)", borderRadius: "5px", fontSize: "12px", marginBottom: "8px" }}
                        />
                        <div style={{ display: "flex", justifyContent: "flex-end" }}>
                          <button className="boton boton-principal" type="submit" disabled={enviandoComentario || !textoNuevoComentario.trim() || !anclajeComentario}>
                            {enviandoComentario ? <IndicadorCarga>Guardando…</IndicadorCarga> : "Agregar observación"}
                          </button>
                        </div>
                      </form>
                    )}

                    {esAsesor && !puedeComentarInstantanea && (
                      <p className="vacio-indicacion">Las observaciones se registran sobre la instantánea vigente cuando el capítulo está en revisión.</p>
                    )}

{/* Lista de observaciones */}
                    <div style={{ maxHeight: "360px", overflowY: "auto" }}>
                      {comentariosLocales.length === 0 ? (
                        <div style={{ textAlign: "center", padding: "20px 0", color: "var(--atenuado)", fontSize: "12px" }}>
                          No hay observaciones registradas en este capítulo.
                        </div>
                      ) : (
                        comentariosLocales.map((comentarioLocal) => (
                          <div
                            key={comentarioLocal.comment_id}
                            className={`revision-comentario-tarjeta ${comentarioLocal.status === "RESOLVED" ? "resuelto" : ""}`}
                          >
                            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", fontSize: "11px", color: "var(--atenuado)" }}>
                              <span><b>{comentarioLocal.author}</b></span>
                              <span className={`estado ${comentarioLocal.status === "RESOLVED" ? "estado-exito" : "estado-advertencia"}`}>
                                {comentarioLocal.status === "RESOLVED" ? "Resuelta" : "Abierta"}
                              </span>
                            </div>

                            {comentarioLocal.selected_text && (
                              <div className="revision-comentario-anclaje">
                                «{limpiarSintaxisMarkdown(comentarioLocal.selected_text)}»
                              </div>
                            )}
                            {comentarioLocal.snapshot_id && (
                              <button type="button" className="ed-btn ed-btn-ghost" onClick={() => void manejarSeleccionInstantanea(comentarioLocal.snapshot_id!)}>
                                Ver instantánea #{comentarioLocal.snapshot_no ?? "original"}
                              </button>
                            )}
                            {comentarioLocal.anchor_block_id && (
                              <small className="revision-anclaje-ubicacion">
                                Anclada al bloque {comentarioLocal.anchor_block_id.slice(0, 8)}
                                {comentarioLocal.anchor_segment_index !== null && comentarioLocal.anchor_segment_index !== undefined
                                  ? ` · segmento ${comentarioLocal.anchor_segment_index + 1}` : ""}
                              </small>
                            )}

                            <p style={{ margin: "6px 0 8px", fontSize: "12px", color: "var(--tinta)", lineHeight: "1.5" }}>
                              {comentarioLocal.body}
                            </p>

                            <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
                              <span style={{ fontSize: "10px", color: "var(--atenuado)" }}>
                                {new Date(comentarioLocal.created_at).toLocaleString()}
                              </span>
                              <div style={{ display: "flex", gap: "6px", alignItems: "center" }}>
                                {comentarioLocal.status === "OPEN" && esPropietarioLocal && (
                                  <button
                                    className="ed-btn ed-btn-ghost"
                                    style={{ height: "26px", padding: "0 8px", fontSize: "11px" }}
                                    type="button"
                                    onClick={() => resolverObservacionEnEditor(comentarioLocal)}
                                  >
                                    Resolver en Editor con IA →
                                  </button>
                                )}
                                {comentarioLocal.status === "OPEN" && proyecto.role === "ADVISOR" && (
                                  <button
                                    className="boton boton-secundario"
                                    style={{ minHeight: "26px", padding: "0 8px", fontSize: "10px" }}
                                    type="button"
                                    onClick={() => void manejarResolucionComentario(comentarioLocal.comment_id)}
                                  >
                                    Marcar resuelta ✓
                                  </button>
                                )}
                              </div>
                            </div>
                          </div>
                        ))
                      )}
                    </div>
                    </div>

{/* Acciones de decisión del asesor */}
                    {esAsesor && (
                      <div className="decision-accion-caja">
                        <strong style={{ fontSize: "13px", color: "var(--azul-marino)", display: "block", marginBottom: "8px" }}>
                          Decisión formal del Asesor:
                        </strong>
                        <input
                          type="text"
                          placeholder="Motivo o justificación de la decisión…"
                          value={motivoDecision}
                          onChange={(evento) => establecerMotivoDecision(evento.target.value)}
                          style={{ width: "100%", height: "34px", padding: "0 10px", border: "1px solid var(--linea)", borderRadius: "6px", fontSize: "12px", marginBottom: "10px" }}
                        />

                        <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
                          {estadoCapitulo?.status === "READY" && (
                            <>
                              <button
                                className="boton boton-secundario"
                                type="button"
                                onClick={() => void manejarDecision("REQUEST_CHANGES")}
                                disabled={procesandoDecision || cantidadAbiertosVigentes === 0}
                                title={cantidadAbiertosVigentes === 0 ? "Exige al menos una observación abierta en la instantánea vigente" : ""}
                              >
                                {procesandoDecision ? <IndicadorCarga>Procesando…</IndicadorCarga> : `Solicitar cambios (${cantidadAbiertosVigentes})`}
                              </button>
                              <button
                                className="boton boton-principal"
                                type="button"
                                onClick={() => void manejarDecision("APPROVE")}
                                disabled={procesandoDecision || cantidadComentariosAbiertos > 0}
                                title={cantidadComentariosAbiertos > 0 ? "Resuelve las observaciones antes de aprobar" : ""}
                              >
                                {procesandoDecision ? <IndicadorCarga>Procesando…</IndicadorCarga> : "Aprobar capítulo ✓"}
                              </button>
                            </>
                          )}
                          {estadoCapitulo?.status === "APPROVED" && (
                            <button
                              className="boton boton-secundario"
                              type="button"
                              onClick={() => void manejarDecision("REOPEN")}
                              disabled={procesandoDecision || !motivoDecision.trim()}
                              title="Requiere motivo para reabrir"
                            >
                              {procesandoDecision ? <IndicadorCarga>Procesando…</IndicadorCarga> : "Reabrir capítulo a borrador"}
                            </button>
                          )}
                        </div>
                      </div>
                    )}

                    {esAsesor && (
                      <div className="ed-comment-card" style={{ marginTop: "14px", display: "grid", gap: "10px" }}>
                        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                          <strong style={{ fontSize: "12.5px" }}>Rúbrica rápida (Capítulo {numeroCapitulo})</strong>
                          <span className="ed-badge ok">
                            {Object.values(rubrica).filter(Boolean).length} / 4
                          </span>
                        </div>
                        {(
                          [
                            { k: "rigor", label: "Rigor metodológico y coherencia" },
                            { k: "citas", label: "Citas respaldadas en PDFs físicos" },
                            { k: "redaccion", label: "Redacción académica APA/IEEE" },
                            { k: "sin_placeholders", label: "Sin marcadores pendientes (TODO/TBD)" },
                          ] as const
                        ).map((item) => (
                          <label key={item.k} className="ed-rubric-item">
                            <input
                              type="checkbox"
                              checked={rubrica[item.k]}
                              disabled={cargandoNotaAsesor || guardandoNotaAsesor}
                              onChange={() =>
                                establecerRubrica((prev) => ({ ...prev, [item.k]: !prev[item.k] }))
                              }
                            />
                            <span>{item.label}</span>
                          </label>
                        ))}

                        <div className="ed-private-note" style={{ marginTop: "4px" }}>
                          <strong style={{ fontSize: "12px", display: "inline-flex", alignItems: "center", gap: "5px", marginBottom: "6px" }}>
                            <span className="material-symbols-outlined" style={{ fontSize: 15 }}>
                              lock
                            </span>
                            Notas privadas del asesor (solo visibles para ti)
                          </strong>
                          <textarea
                            value={notaPrivada}
                            onChange={(e) => establecerNotaPrivada(e.target.value)}
                            disabled={cargandoNotaAsesor || guardandoNotaAsesor}
                            placeholder="Registra recordatorios o criterios de seguimiento para la siguiente sesión…"
                            style={{ width: "100%", minHeight: "74px", padding: "8px", borderRadius: "6px", border: "1px solid var(--ed-border)", fontSize: "12px" }}
                          />
                        </div>

                        <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "8px" }}>
                          <span style={{ fontSize: "11px", color: "var(--ed-ok)" }}>
                            {notaAsesorEstado ?? ""}
                          </span>
                          <button
                            type="button"
                            className="ed-btn ed-btn-primary"
                            disabled={cargandoNotaAsesor || guardandoNotaAsesor}
                            onClick={() => void manejarGuardarNotaAsesor()}
                          >
                            {guardandoNotaAsesor ? <IndicadorCarga>Guardando…</IndicadorCarga> : "Guardar rúbrica y nota"}
                          </button>
                        </div>
                      </div>
                    )}
                  </aside>
                </div>
              )}
            </div>
          )}

{/* PESTAÑA: REVISIÓN DE VÍNCULOS DE EVIDENCIA */}
          {pestana === "evidencias" && (
            <div>
              <div className="capitulo-informacion">
                <strong>Revisión humana de vínculos de evidencia</strong>
                <p style={{ margin: "4px 0 0", fontSize: "11px" }}>
                  Valida si el fragmento literal en su página física respalda la afirmación del tesista.
                </p>
              </div>
              {cargandoVinculos ? (
                <div className="capitulo-vacio"><IndicadorCarga>Cargando vínculos de evidencia…</IndicadorCarga></div>
              ) : vinculosEvidencia.length === 0 ? (
                <div className="capitulo-vacio">Aún no existen vínculos de evidencia registrados en este proyecto.</div>
              ) : (
                <div style={{ display: "grid", gap: "12px", marginTop: "14px" }}>
                  {vinculosEvidencia.map((v) => (
                    <article
                      key={v.evidence_link_id}
                      style={{
                        background: "var(--ed-surface)",
                        padding: "16px",
                        borderRadius: "8px",
                        border: "1px solid var(--ed-border)",
                        boxShadow: "var(--sombra-pequena)",
                      }}
                    >
                      <div style={{ display: "flex", justifyContent: "space-between", gap: "8px", flexWrap: "wrap" }}>
                        <strong>
                          {v.source_title} · página física {v.physical_page}
                        </strong>
                        <div style={{ display: "flex", gap: "6px" }}>
                          <span className="recorrido-insignia-capitulo">
                            {v.status === "CONFIRMED" ? "Confirmado: respalda" : v.status === "REJECTED" ? "Rechazado: no respalda" : "Candidato pendiente"}
                          </span>
                          <span className="recorrido-insignia-opcional">
                            {v.creation_channel === "MCP" ? "Canal MCP" : "Canal WEB"}
                          </span>
                        </div>
                      </div>
                      <p style={{ margin: "8px 0 4px" }}>Afirmación: «{v.claim_text}»</p>
                      <blockquote className="anclado-cita" style={{ margin: "6px 0" }}>«{v.matched_text}»</blockquote>
                      <p style={{ margin: "4px 0", fontSize: "12px" }}>
                        <a
                          href={`${urlPdfOriginal(proyecto.project_id, v.source_id)}#page=${v.physical_page}`}
                          target="_blank"
                          rel="noreferrer"
                        >
                          Abrir PDF original en página {v.physical_page}
                        </a>
                      </p>
                      {v.review_note && (
                        <p style={{ margin: "4px 0", fontSize: "12px", color: "var(--atenuado)" }}>
                          Nota registrada: {v.review_note}
                        </p>
                      )}
                      {esAsesor && v.status === "CANDIDATE" && (
                        <div style={{ display: "grid", gap: "8px", marginTop: "10px" }}>
                          <label style={{ fontSize: "12px" }}>
                            Nota de revisión del asesor
                            <input
                              value={notasRevisionEvidencia[v.evidence_link_id] ?? ""}
                              maxLength={2000}
                              onChange={(evento) => establecerNotasRevisionEvidencia((actuales) => ({
                                ...actuales,
                                [v.evidence_link_id]: evento.target.value,
                              }))}
                              placeholder="Observación breve de respaldo o rechazo…"
                            />
                          </label>
                          <div style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
                            <button
                              type="button"
                              className="boton boton-principal"
                              disabled={revisandoEvidenciaId === v.evidence_link_id}
                              onClick={() => void manejarRevisionVinculoEvidencia(v, "CONFIRMED")}
                            >
                              {revisandoEvidenciaId === v.evidence_link_id ? <IndicadorCarga>Guardando…</IndicadorCarga> : "Asesor: respalda"}
                            </button>
                            <button
                              type="button"
                              className="boton boton-secundario"
                              disabled={revisandoEvidenciaId === v.evidence_link_id}
                              onClick={() => void manejarRevisionVinculoEvidencia(v, "REJECTED")}
                            >
                              Asesor: no respalda
                            </button>
                          </div>
                        </div>
                      )}
                    </article>
                  ))}
                </div>
              )}
            </div>
          )}

{/* PESTAÑA 2: VISTA GENERAL DE LOS PROYECTOS DEL ASESOR */}
          {pestana === "resumen_asesor" && esAsesor && (
            <div>
              <div className="capitulo-informacion">
                <strong>Proyectos bajo tu asesoría:</strong>
                <p style={{ margin: "4px 0 0", fontSize: "11px" }}>
                  Datos entregados exactamente por el servidor según membresías vigentes.
                </p>
              </div>

              {cargandoPanelPrincipal ? (
                <div className="capitulo-vacio"><IndicadorCarga>Cargando proyectos…</IndicadorCarga></div>
              ) : proyectosAsesor.length === 0 ? (
                <div className="capitulo-vacio">No tienes proyectos asignados como asesor activo.</div>
              ) : (
                <div className="linear-group" style={{ marginTop: "14px" }}>
                  <div className="linear-group-header">
                    <span>Tesis supervisadas por ti (rol Asesor)</span>
                    <span>{proyectosAsesor.length} proyectos</span>
                  </div>
                  {proyectosAsesor.map((p) => {
                    const pendientes = p.chapters.filter((c) => c.status === "READY").length
                    return (
                      <div key={p.project_id} className="linear-row">
                        <div className="linear-row-left">
                          <span className={`linear-dot ${pendientes > 0 ? "progress" : "done"}`} />
                          <div>
                            <div className="elicit-paper-title">{p.project_name}</div>
                            <div className="elicit-paper-meta">
                              {p.chapters.map((c) => `Cap. ${c.chapter_no}: ${c.status}`).join(" · ")}
                            </div>
                          </div>
                        </div>
                        <div style={{ display: "flex", gap: "8px", alignItems: "center" }}>
                          <span className={`ed-badge ${pendientes > 0 ? "warn" : "ok"}`}>
                            {pendientes > 0 ? `${pendientes} por revisar` : "Al día"}
                          </span>
                        </div>
                      </div>
                    )
                  })}
                </div>
              )}
            </div>
          )}

          {/* TAB 3: SUPPORT INVITATIONS */}
          {pestana === "apoyos" && (
            <div style={{ display: "grid", gap: "14px" }}>
              {esPropietarioLocal && (
                <div className="ed-support-invite-toolbar">
                  <span style={{ fontSize: "12.5px", color: "var(--ed-text-secondary)" }}>
                    Invita a expertos con enlace temporal de un solo uso y alcance limitado (sin permiso de aprobación).
                  </span>
                  <button
                    type="button"
                    className="ed-btn ed-btn-primary ed-support-invite-button"
                    onClick={() => establecerInvitandoAyudante((v) => !v)}
                  >
                    <span className="material-symbols-outlined" style={{ fontSize: 16 }}>
                      person_add
                    </span>
                    {invitandoAyudante ? "Cerrar formulario" : "Invitar ayudante externo"}
                  </button>
                </div>
              )}

              {esPropietarioLocal && invitandoAyudante && (
                <form onSubmit={(evento) => void manejarCreacionApoyo(evento)} className="ed-config-inline" style={{ maxWidth: "620px" }}>
                  <strong style={{ fontSize: "13px" }}>Nueva invitación de apoyo (sin acceso de aprobación)</strong>
                  <div style={{ display: "grid", gap: "10px" }}>
                    <div>
                      <label style={{ fontSize: "12px", fontWeight: 600, display: "block", marginBottom: "4px" }}>Correo del experto / apoyo:</label>
                      <input
                        className="ed-input"
                        type="email"
                        placeholder="ejemplo@utp.edu.pe"
                        value={nuevoCorreoApoyo}
                        onChange={(evento) => establecerNuevoCorreoApoyo(evento.target.value)}
                        required
                      />
                    </div>
                    <div>
                      <label htmlFor="support-task-select" style={{ fontSize: "12px", fontWeight: 600, display: "block", marginBottom: "4px" }}>Tarea activa asociada: {cargandoTareasApoyo && <IndicadorCarga />}</label>
                      <select id="support-task-select" className="ed-input" value={nuevoIdTareaApoyo} onChange={(evento) => establecerNuevoIdTareaApoyo(evento.target.value)} disabled={cargandoTareasApoyo || tareasApoyo.length === 0} required>
                        <option value="">{cargandoTareasApoyo ? "Cargando tareas…" : "Selecciona una tarea publicada"}</option>
                        {tareasApoyo.map((tarea) => <option key={tarea.task_id} value={tarea.task_id}>{tarea.task_id} · {tarea.title}</option>)}
                      </select>
                      {tareasApoyo.length === 0 && !cargandoTareasApoyo && <small>No hay tareas activas publicadas. Publica un recorrido para crear invitaciones de apoyo.</small>}
                    </div>
                    <div>
                      <label style={{ fontSize: "12px", fontWeight: 600, display: "block", marginBottom: "4px" }}>Instrucciones específicas:</label>
                      <textarea
                        className="ed-input"
                        placeholder="Indica con claridad la consulta técnica o metodológica…"
                        value={nuevasInstruccionesApoyo}
                        onChange={(evento) => establecerNuevasInstruccionesApoyo(evento.target.value)}
                        style={{ minHeight: "74px", padding: "8px" }}
                        required
                      />
                    </div>
                    <fieldset className="apoyo-fuente-selector" disabled={cargandoFuentesApoyo || creandoApoyo}>
                      <legend>Fuentes autorizadas (máximo 25)</legend>
                      {cargandoFuentesApoyo ? <p><IndicadorCarga>Cargando biblioteca…</IndicadorCarga></p> : fuentesApoyo.length === 0 ? <p>No hay fuentes registradas para compartir.</p> : <div className="apoyo-fuente-opciones">
                        {fuentesApoyo.map((fuente) => {
                          const marcado = idsFuentesApoyoSeleccionadas.includes(fuente.source_id)
                          return <label key={fuente.source_id}>
                            <input type="checkbox" checked={marcado} disabled={!marcado && idsFuentesApoyoSeleccionadas.length >= 25} onChange={() => establecerIdsFuentesApoyoSeleccionadas((actual) => marcado ? actual.filter((identificador) => identificador !== fuente.source_id) : actual.length < 25 ? [...actual, fuente.source_id] : actual)} />
                            <span><b>{fuente.title || fuente.display_label}</b><small>{fuente.verification_status} · {fuente.excerpt_count} extractos</small></span>
                          </label>
                        })}
                      </div>}
                      <small>{idsFuentesApoyoSeleccionadas.length}/25 fuentes elegidas.</small>
                    </fieldset>
                    <div style={{ display: "flex", gap: "8px" }}>
                      <button className="ed-btn ed-btn-primary" type="submit" disabled={creandoApoyo || cargandoFuentesApoyo || cargandoTareasApoyo || tareasApoyo.length === 0}>
                        {creandoApoyo ? <IndicadorCarga>Creando invitación…</IndicadorCarga> : "Enviar invitación"}
                      </button>
                      <button className="ed-btn ed-btn-ghost" type="button" onClick={() => establecerInvitandoAyudante(false)}>
                        Cancelar
                      </button>
                    </div>
                  </div>
                </form>
              )}
              {nuevoEnlaceApoyo && esPropietarioLocal && (
                <section className="apoyo-invitar-enlace" aria-live="polite">
                  <div><strong>Enlace de acceso de un solo uso</strong><p>Compártelo directamente con la persona invitada.</p></div>
                  <code>{nuevoEnlaceApoyo}</code>
                  <button className="ed-btn ed-btn-ghost" type="button" onClick={() => void copiarEnlaceInvitacionApoyo()}>Copiar enlace</button>
                </section>
              )}

              {/* Lista estilo Linear de colaboradores externos */}
              {cargandoApoyo ? (
                <div className="capitulo-vacio"><IndicadorCarga>Cargando personas de apoyo…</IndicadorCarga></div>
              ) : invitacionesApoyo.length === 0 ? (
                <div className="capitulo-vacio">No hay invitaciones de apoyo activas en este proyecto.</div>
              ) : (
                <div className="linear-group">
                  <div className="linear-group-header">
                    <span>Colaboradores externos</span>
                    <span>{invitacionesApoyo.length} registros</span>
                  </div>
                  {invitacionesApoyo.map((invitacionLocal) => (
                    <div key={invitacionLocal.invitation_id} className="linear-row">
                      <div className="linear-row-left">
                        <span className={`linear-dot ${invitacionLocal.status === "ACCEPTED" ? "done" : "progress"}`} />
                        <span className="linear-code">{invitacionLocal.task_id}</span>
                        <div>
                          <div className="elicit-paper-title">{invitacionLocal.invited_email}</div>
                          <div className="elicit-paper-meta">
                            «{invitacionLocal.task_instructions}» · {invitacionLocal.resource_count} recursos
                          </div>
                        </div>
                      </div>
                      <div style={{ display: "flex", gap: "8px", alignItems: "center" }}>
                        <span className={`ed-badge ${invitacionLocal.status === "ACCEPTED" ? "ok" : invitacionLocal.status === "PENDING" ? "accent" : "warn"}`}>
                          {invitacionLocal.status}
                        </span>
                        <button
                          className="ed-btn ed-btn-ghost"
                          type="button"
                          onClick={() => void manejarVistaContribuciones(invitacionLocal.invitation_id)}
                        >
                          Ver aportes
                        </button>
                        {esPropietarioLocal && invitacionLocal.status !== "REVOKED" && invitacionLocal.status !== "EXPIRED" && (
                          <button
                            className="ed-btn ed-btn-ghost"
                            type="button"
                            onClick={() => void manejarRevocacionApoyo(invitacionLocal.invitation_id)}
                          >
                            Revocar
                          </button>
                        )}
                      </div>
                    </div>
                  ))}
                </div>
              )}

              {/* Contributions view modal */}
              {contribucionesInvitacionSeleccionada && (
                <div className="recorrido-modal-fondo" onClick={() => establecerContribucionesInvitacionSeleccionada(null)}>
                  <div className="recorrido-modal-tarjeta" onClick={(evento) => evento.stopPropagation()}>
                    <span className="sobretitulo azul">APORTES DE LA PERSONA DE APOYO</span>
                    <h2>Contribuciones registradas</h2>
                    {contribucionesInvitacionSeleccionada.items.length === 0 ? (
                      <div className="capitulo-vacio">Aún no se han recibido aportes de esta persona de apoyo.</div>
                    ) : (
                      contribucionesInvitacionSeleccionada.items.map((c) => (
                        <div key={c.contribution_id} style={{ padding: "12px", background: "var(--ed-surface-alt)", border: "1px solid var(--ed-border)", borderRadius: "6px", marginBottom: "10px" }}>
                          <div style={{ fontSize: "11px", color: "var(--atenuado)", marginBottom: "6px" }}>
                            Registrado: {new Date(c.created_at).toLocaleString()}
                          </div>
                          <p style={{ margin: 0, font: "13px/1.6 'Source Serif 4', Georgia, serif" }}>
                            {c.response_text}
                          </p>
                        </div>
                      ))
                    )}
                    <div style={{ display: "flex", justifyContent: "flex-end", marginTop: "16px" }}>
                      <button className="boton boton-principal" type="button" onClick={() => establecerContribucionesInvitacionSeleccionada(null)}>
                        Cerrar
                      </button>
                    </div>
                  </div>
                </div>
              )}
            </div>
          )}
    </main>
  )
}
