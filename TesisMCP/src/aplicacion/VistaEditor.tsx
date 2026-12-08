import {
  useEffect,
  useRef,
  useState,
  type CSSProperties,
  type PointerEvent as ReactPointerEvent,
} from "react"
import { useNavigate } from "react-router"
import type {
  BloqueCapitulo,
  ComentarioRevision,
  ContribucionApoyoProyecto,
  ResumenProyecto,
  UsuarioSesion,
} from "../api/tipos"
import { rutaProyecto } from "./rutas"
import { obtenerProyecto } from "../api/proyectos"
import {
  limpiarPuntoCeroCapitulo1,
  mejorarParrafoCapitulo,
  sintetizarCapituloProsa,
  type RespuestaSintesisCapitulo,
} from "../api/capitulos"
import { enviarCapitulo } from "../api/revisiones"
import {
  descargarCapituloAprobadoDOCX,
  descargarBorradorCapituloDOCX,
  type EstiloExportacion,
} from "../api/exportaciones"
import SelectorArtefactos, {
  type EleccionArtefacto,
} from "../funcionalidades/editor/SelectorArtefactos"
import { BarraSuperior, type TipoEstiloBloque } from "./editor/BarraSuperior"
import { citasEfectivas, reemplazarTextoConCitas } from "./editor/citas"
import { ModalCita } from "./editor/ModalCita"
import { PanelAsistencia } from "./editor/PanelAsistencia"
import type { InsumoExternoBorrador } from "./editor/PanelBorradorAsistido"
import { TarjetaConcordanciaEvidencia } from "../funcionalidades/ia/TarjetaConcordanciaEvidencia"
import { PanelDocumento } from "./editor/PanelDocumento"
import {
  consultarFamiliasLocales,
  guardarFuenteReciente,
  leerFuentesRecientes,
} from "./editor/fuentesLocales"
import type { ControlFormatoTexto } from "./editor/formatoTexto"
import { PanelComparacion } from "./editor/PanelComparacion"
import { PanelEstructura } from "./editor/PanelEstructura"
import { useEstadoEditor } from "./editor/useEstadoEditor"
import { operacionesBloque } from "./editor/operaciones"
import { validarCapituloPreEnvio } from "./editor/validadorPreEnvio"
import { useTemaEditorial } from "./useTemaEditorial"
import { useIndicadorPestanas } from "./useIndicadorPestanas"

/** re-export para compatibilidad con VistaFuentes, que las consume desde este
 * módulo desde antes de la división R7. */
export { etiquetaVerificacion } from "./editor/etiquetas"

/**
 * Editor del capítulo con la disposición de tres paneles del demo de Figma
 * (documento · versiones · observaciones) y datos reales de src/api.
 *
 * Este archivo es la vista: consume el estado y las acciones de
 * editor/useEstadoEditor y compone la maqueta con BarraSuperior y los
 * paneles; no concentra lógica de datos.
 */
export function VistaEditor({
  proyecto,
  usuario,
  versionEstado = 1,
  tokenCsrf,
  alNoAutorizado,
  alPerderAcceso,
  alActualizarCsrf,
  alCambiarVersionEstado,
}: {
  proyecto: ResumenProyecto
  usuario?: UsuarioSesion | null
  versionEstado?: number
  tokenCsrf: string
  alNoAutorizado: () => void
  alPerderAcceso: () => void
  alActualizarCsrf: () => Promise<void>
  alCambiarVersionEstado?: (nuevaVersion: number) => void
}) {
  const editorLocal = useEstadoEditor({
    proyecto,
    tokenCsrf,
    alNoAutorizado,
    alPerderAcceso,
    alActualizarCsrf,
  })
  const refFormatoTexto = useRef<ControlFormatoTexto | null>(null)
  const [familiasFuente, establecerFamiliasFuente] = useState<string[]>([])
  const [fuentesRecientes, establecerFuentesRecientes] = useState<string[]>([])
  const [familiaFuente, establecerFamiliaFuente] = useState("Arial")
  const [tamanoFuente, establecerTamanoFuente] = useState(12)
  const [cargandoFuentes, establecerCargandoFuentes] = useState(false)
  useEffect(() => {
    try {
      establecerFuentesRecientes(leerFuentesRecientes())
    } catch (error) {
      editorLocal.establecerAviso(
        error instanceof Error
          ? error.message
          : "No se pudieron leer las fuentes recientes.",
      )
    }
  }, [])
  async function cargarFuentesLocales() {
    establecerCargandoFuentes(true)
    try {
      const familias = await consultarFamiliasLocales()
      establecerFamiliasFuente(familias)
      editorLocal.establecerAviso(
        familias.length > 0
          ? null
          : "No se encontraron fuentes instaladas disponibles en este equipo.",
      )
    } catch (error) {
      editorLocal.establecerAviso(
        error instanceof Error
          ? error.message
          : "No se pudieron consultar las fuentes instaladas.",
      )
    } finally {
      establecerCargandoFuentes(false)
    }
  }
  function cambiarFamiliaFuente(familia: string) {
    establecerFamiliaFuente(familia)
    refFormatoTexto.current?.aplicar("font_family", familia)
    try {
      establecerFuentesRecientes(guardarFuenteReciente(familia))
    } catch (error) {
      editorLocal.establecerAviso(
        error instanceof Error
          ? error.message
          : "No se pudo guardar la fuente reciente.",
      )
    }
  }
  function cambiarTamanoFuente(tamano: number) {
    establecerTamanoFuente(tamano)
    refFormatoTexto.current?.aplicar("font_size_pt", tamano)
  }
  const [insumoExterno, establecerInsumoExterno] =
    useState<InsumoExternoBorrador | null>(null)
  const refCambiarVersion = useRef(alCambiarVersionEstado)
  refCambiarVersion.current = alCambiarVersionEstado
  useEffect(() => {
    try {
      const raw = window.sessionStorage.getItem("tesismcp_editor_ai_handoff")
      if (!raw) return
      const handoff = JSON.parse(raw) as {
        projectId?: string
        chapterNo?: number
        insumo?: InsumoExternoBorrador
      }
      if (handoff.projectId !== proyecto.project_id) return
      window.sessionStorage.removeItem("tesismcp_editor_ai_handoff")
      if (handoff.insumo) {
        establecerInsumoExterno(handoff.insumo)
      }
      editorLocal.establecerPanelDerechoAbierto(true)
      editorLocal.establecerPestanaDerecha("asistente")
      if (
        typeof handoff.chapterNo === "number" &&
        handoff.chapterNo !== editorLocal.numeroCapitulo
      ) {
        void editorLocal.cambiar(handoff.chapterNo)
      }
    } catch {
      // Ignorar payload inválido en sessionStorage
    }
  }, [proyecto.project_id])
  const docKeyActual = editorLocal.cargado?.documento.revision_id
    ? `${editorLocal.cargado.documento.revision_id}:${editorLocal.cargado.documento.document_version}`
    : null
  const refDocKeyPrevio = useRef<string | null>(null)
  useEffect(() => {
    if (!docKeyActual) return
    const previo = refDocKeyPrevio.current
    refDocKeyPrevio.current = docKeyActual
    if (
      previo === null ||
      previo === docKeyActual ||
      !refCambiarVersion.current
    )
      return
    let activo = true
    obtenerProyecto(proyecto.project_id)
      .then((actualizado) => {
        if (activo) refCambiarVersion.current?.(actualizado.state_version)
      })
      .catch(() => {})
    return () => {
      activo = false
    }
  }, [docKeyActual, proyecto.project_id])
  const [zoom, establecerZoom] = useState(100)
  const [paginasRealesDom, establecerPaginasRealesDom] =
    useState<number | null>(null)
  const [limpiandoPuntoCero, establecerLimpiandoPuntoCero] = useState(false)
  const [sintetizandoProsa, establecerSintetizandoProsa] = useState(false)
  const [propuestaSintesis, establecerPropuestaSintesis] =
    useState<RespuestaSintesisCapitulo | null>(null)
  const [bloqueMejorandoId, establecerBloqueMejorandoId] =
    useState<string | null>(null)
  const [deshacerMejoraIA, establecerDeshacerMejoraIA] = useState<{
    idBloque: string
    textoPrevio: string
  } | null>(null)
  const [enviandoRevision, establecerEnviandoRevision] = useState(false)
  const navegar = useNavigate()
  const { tema } = useTemaEditorial()
  const [anchoPanelDerecho, establecerAnchoPanelDerecho] = useState<number>(
    () => {
      try {
        const guardado = Number(
          localStorage.getItem("tesismcp:right-panel-width"),
        )
        return Number.isFinite(guardado) && guardado >= 260 && guardado <= 640
          ? guardado
          : 320
      } catch {
        return 320
      }
    },
  )
  const [redimensionandoDerecha, establecerRedimensionandoDerecha] =
    useState(false)

  useEffect(() => {
    try {
      localStorage.setItem(
        "tesismcp:right-panel-width",
        String(anchoPanelDerecho),
      )
    } catch {
      /* Ignora si el almacenamiento está bloqueado. */
    }
  }, [anchoPanelDerecho])

  function iniciarRedimensionDerecha(
    evento: ReactPointerEvent<HTMLDivElement>,
  ) {
    evento.preventDefault()
    const inicioX = evento.clientX
    const inicioAncho = anchoPanelDerecho
    const maxPermitido = Math.min(640, Math.max(260, window.innerWidth - 520))
    establecerRedimensionandoDerecha(true)
    const selectPrevio = document.body.style.userSelect
    document.body.style.userSelect = "none"

    function alMover(e: PointerEvent) {
      const delta = inicioX - e.clientX
      const siguiente = Math.round(
        Math.min(maxPermitido, Math.max(260, inicioAncho + delta)),
      )
      establecerAnchoPanelDerecho(siguiente)
    }

    function alSoltar() {
      establecerRedimensionandoDerecha(false)
      document.body.style.userSelect = selectPrevio
      window.removeEventListener("pointermove", alMover)
      window.removeEventListener("pointerup", alSoltar)
      window.removeEventListener("pointercancel", alSoltar)
    }

    window.addEventListener("pointermove", alMover)
    window.addEventListener("pointerup", alSoltar)
    window.addEventListener("pointercancel", alSoltar)
  }
  const [hojaBlancaEnOscuro, establecerHojaBlancaEnOscuro] = useState(false)
  const [bloqueActivoId, establecerBloqueActivoId] = useState<string | null>(
    null,
  )
  const [panelMovilActivo, establecerPanelMovilActivo] =
    useState<"estructura" | "documento" | "ia">("documento")
  const refPestanasMoviles = useIndicadorPestanas<HTMLDivElement>(panelMovilActivo)
  const [cursorActivo, establecerCursorActivo] = useState<{
    idBloque: string
    offsetUtf16: number
  } | null>(null)
  const [selectorArtefactos, establecerSelectorArtefactos] =
    useState<"data_table" | "figure" | null>(null)
  const [mostrarBuscar, establecerMostrarBuscar] = useState(false)
  const [textoBuscar, establecerTextoBuscar] = useState("")
  const [textoReemplazo, establecerTextoReemplazo] = useState("")
  const [versionDom, establecerVersionDom] = useState(0)
  const [margenPx, establecerMargenPx] = useState<number>(() => {
    try {
      const guardado = Number(
        localStorage.getItem(`tesismcp:margins:${proyecto.project_id}`),
      )
      return guardado >= 36 && guardado <= 96 ? guardado : 64
    } catch {
      return 64
    }
  })
  const tituloBaseApa = (proyecto.title || proyecto.name || "TesIA")
    .trim()
    .toUpperCase()
  const defaultTituloApa =
    tituloBaseApa.length <= 48
      ? tituloBaseApa
      : tituloBaseApa
          .slice(0, 48)
          .replace(/\s+\S*$/, "")
          .trim() || tituloBaseApa.slice(0, 48)
  const defaultSubtituloIeee =
    usuario?.display_name?.trim() || usuario?.email || "Tesista"
  const [tituloCortoApa, establecerTituloCortoApa] = useState<string>(() => {
    try {
      const guardado = localStorage.getItem(
        `tesismcp:header-apa:${proyecto.project_id}`,
      )
      if (!guardado || guardado === "TÍTULO CORTO: TESISMCP")
        return defaultTituloApa
      return guardado
    } catch {
      return defaultTituloApa
    }
  })
  const [subtituloIeee, establecerSubtituloIeee] = useState<string>(() => {
    try {
      const guardado = localStorage.getItem(
        `tesismcp:header-ieee:${proyecto.project_id}`,
      )
      if (
        !guardado ||
        guardado === "Tesista Demo · Facultad de Ingeniería · Universidad"
      )
        return defaultSubtituloIeee
      return guardado
    } catch {
      return defaultSubtituloIeee
    }
  })
  const [estiloExportacion, establecerEstiloExportacion] =
    useState<EstiloExportacion>(() => {
      try {
        return localStorage.getItem(
          `tesismcp:export-style:${proyecto.project_id}`,
        ) === "IEEE"
          ? "IEEE"
          : "APA_7"
      } catch {
        return "APA_7"
      }
    })
  const estaAprobado = editorLocal.cargado?.estado.status === "APPROVED"
  const puedeExportar =
    !!editorLocal.cargado?.documento.revision_id &&
    !editorLocal.tieneTrabajoLocal &&
    editorLocal.modoDocumento === "borrador"
  async function exportarDocx() {
    if (!puedeExportar || editorLocal.numeroCapitulo === null) return
    editorLocal.establecerError(null)
    editorLocal.establecerAviso(
      `Preparando DOCX con perfil ${
        estiloExportacion === "IEEE" ? "IEEE" : "APA 7"
      }…`,
    )
    try {
      const aprobado = estaAprobado
      const nombre = aprobado
        ? await descargarCapituloAprobadoDOCX(
            proyecto.project_id,
            editorLocal.numeroCapitulo,
            estiloExportacion,
          )
        : await descargarBorradorCapituloDOCX(
            proyecto.project_id,
            editorLocal.numeroCapitulo,
            estiloExportacion,
          )
      editorLocal.establecerAviso(`Documento descargado: ${nombre}`)
    } catch (causa) {
      editorLocal.establecerError(
        causa instanceof Error
          ? causa.message
          : "No se pudo exportar el capítulo.",
      )
      editorLocal.establecerAviso(null)
    }
  }
  function cambiarEstilo(estilo: EstiloExportacion) {
    establecerEstiloExportacion(estilo)
    try {
      localStorage.setItem(
        `tesismcp:export-style:${proyecto.project_id}`,
        estilo,
      )
    } catch {
      /* La preferencia se conserva en memoria si el almacenamiento está bloqueado. */
    }
  }
  const bloques = operacionesBloque({
    borrador: editorLocal.borrador,
    establecerBorrador: editorLocal.establecerBorrador,
    establecerPendiente: editorLocal.establecerPendiente,
    establecerAviso: editorLocal.establecerAviso,
  })

  function agregarBloque(tipo: Parameters<typeof bloques.agregarBloque>[0]) {
    bloques.agregarBloque(tipo)
    establecerVersionDom((version) => version + 1)
  }

  const bloqueActivo =
    editorLocal.borrador?.blocks.find((b) => b.id === bloqueActivoId) ?? null
  const tipoBloqueActivo: TipoEstiloBloque = !bloqueActivo
    ? "paragraph"
    : bloqueActivo.type === "heading"
      ? bloqueActivo.level === 1
        ? "heading_1"
        : bloqueActivo.level === 3
          ? "heading_3"
          : "heading_2"
      : bloqueActivo.type === "bullet_list" ||
          bloqueActivo.type === "ordered_list"
        ? bloqueActivo.type
        : bloqueActivo.type === "blockquote" ||
            bloqueActivo.type === "code_block"
          ? bloqueActivo.type
          : "paragraph"

  function cambiarTipoBloqueActivo(tipo: TipoEstiloBloque) {
    if (!editorLocal.borrador || !bloqueActivo) {
      if (tipo.startsWith("heading_")) agregarBloque("heading")
      else if (
        tipo === "bullet_list" ||
        tipo === "ordered_list" ||
        tipo === "blockquote" ||
        tipo === "code_block"
      ) {
        agregarBloque(tipo)
      } else {
        agregarBloque("paragraph")
      }
      return
    }
    if ((editorLocal.citasPorBloque.get(bloqueActivo.id) ?? []).length > 0) {
      editorLocal.establecerAviso(
        "Quita las citas ancladas antes de cambiar el tipo de este bloque.",
      )
      return
    }
    const textoActual =
      "text" in bloqueActivo
        ? bloqueActivo.text
        : "items" in bloqueActivo
          ? bloqueActivo.items.join("\n")
          : ""
    bloques.establecerBloque(bloqueActivo.id, () => {
      if (
        tipo === "heading_1" ||
        tipo === "heading_2" ||
        tipo === "heading_3"
      ) {
        return {
          id: bloqueActivo.id,
          type: "heading",
          level: Number(tipo.split("_")[1]),
          text: textoActual,
        }
      }
      if (tipo === "bullet_list" || tipo === "ordered_list") {
        const items =
          "items" in bloqueActivo ? bloqueActivo.items : textoActual.split("\n")
        return {
          id: bloqueActivo.id,
          type: tipo,
          items: items.length > 0 ? items : [""],
        }
      }
      if (tipo === "blockquote" || tipo === "code_block") {
        return { id: bloqueActivo.id, type: tipo, text: textoActual }
      }
      return { id: bloqueActivo.id, type: "paragraph", text: textoActual }
    })
    establecerVersionDom((version) => version + 1)
  }

  function aplicarFormatoInline(marcador: "**" | "*" | "`" | "==") {
    const lienzo = document.querySelector<HTMLElement>(".lienzo-gdocs")
    const seleccion = window.getSelection()
    if (!lienzo || !seleccion || seleccion.rangeCount === 0) return

    const rango = seleccion.getRangeAt(0)
    if (!lienzo.contains(rango.commonAncestorContainer)) return

    lienzo.focus()
    seleccion.removeAllRanges()
    seleccion.addRange(rango)

    if (marcador === "==" || marcador === "`") {
      if (marcador === "==" && rango.collapsed) return
      const etiqueta = marcador === "==" ? "mark" : "code"
      const nodo = rango.commonAncestorContainer
      const padre = nodo instanceof HTMLElement ? nodo : nodo.parentElement
      const existente = padre?.closest(etiqueta)

      if (rango.collapsed && existente) {
        const rangoSalida = document.createRange()
        rangoSalida.setStartAfter(existente)
        rangoSalida.collapse(true)
        seleccion.removeAllRanges()
        seleccion.addRange(rangoSalida)
        return
      }

      if (rango.collapsed) {
        const codigo = document.createElement("code")
        rango.insertNode(codigo)
        rango.selectNodeContents(codigo)
        rango.collapse(false)
        seleccion.removeAllRanges()
        seleccion.addRange(rango)
      } else {
        const fragmento = document.createElement("div")
        fragmento.appendChild(rango.cloneContents())
        const contenido = fragmento.innerHTML
        const contenidoSinFormato =
          etiqueta === "mark"
            ? contenido.replace(/<\/?mark>/g, "")
            : contenido.replace(/<\/?code>/g, "")
        const html = existente
          ? contenidoSinFormato
          : `<${etiqueta}>${contenido}</${etiqueta}>`
        document.execCommand("insertHTML", false, html)
      }
    } else {
      document.execCommand(marcador === "**" ? "bold" : "italic")
    }

    lienzo.dispatchEvent(new Event("input", { bubbles: true }))
  }

  function aplicarComandoEditor(comando: "undo" | "redo") {
    const lienzo = document.querySelector<HTMLElement>(".lienzo-gdocs")
    if (!lienzo) return
    lienzo.focus()
    document.execCommand(comando)
    lienzo.dispatchEvent(new Event("input", { bubbles: true }))
  }

  function insertarCitaActiva() {
    if (cursorActivo) {
      const bloqueCursor = editorLocal.borrador?.blocks.find(
        (b) => b.id === cursorActivo.idBloque,
      )
      if (bloqueCursor?.type === "paragraph") {
        editorLocal.insertarCita(
          cursorActivo.idBloque,
          cursorActivo.offsetUtf16,
        )
        return
      }
    }
    const objetivo =
      bloqueActivo?.type === "paragraph"
        ? bloqueActivo
        : [...(editorLocal.borrador?.blocks ?? [])]
            .reverse()
            .find((b) => b.type === "paragraph")
    if (!objetivo) return
    editorLocal.insertarCita(objetivo.id, null)
  }

  const cantidadPalabras = (editorLocal.borrador?.blocks ?? [])
    .map((b) => ("text" in b ? b.text : "items" in b ? b.items.join(" ") : ""))
    .join(" ")
    .trim()
    .split(/\s+/)
    .filter(Boolean).length
  const palabrasPorPagina = estiloExportacion === "IEEE" ? 500 : 250
  const paginasEstimadas = Math.max(
    1,
    Math.ceil(cantidadPalabras / palabrasPorPagina),
  )

  function cambiarMargenPx(px: number) {
    establecerMargenPx(px)
    try {
      localStorage.setItem(
        `tesismcp:margins:${proyecto.project_id}`,
        String(px),
      )
    } catch {
      /* noop */
    }
  }

  function cambiarTituloCortoApa(texto: string) {
    establecerTituloCortoApa(texto)
    try {
      localStorage.setItem(`tesismcp:header-apa:${proyecto.project_id}`, texto)
    } catch {
      /* noop */
    }
  }

  function cambiarSubtituloIeee(texto: string) {
    establecerSubtituloIeee(texto)
    try {
      localStorage.setItem(`tesismcp:header-ieee:${proyecto.project_id}`, texto)
    } catch {
      /* noop */
    }
  }

  function insertarArtefactoSeleccionado(eleccion: EleccionArtefacto) {
    if (!editorLocal.borrador) return
    const nuevoBloque =
      eleccion.type === "data_table"
        ? {
            type: "data_table" as const,
            id: crypto.randomUUID(),
            table_version_id: eleccion.version.version_id,
            result_sha256: eleccion.version.result_sha256,
            caption: eleccion.caption,
          }
        : {
            type: "figure" as const,
            id: crypto.randomUUID(),
            figure_version_id: eleccion.version.version_id,
            output_sha256: eleccion.version.output_sha256,
            caption: eleccion.caption,
          }
    editorLocal.establecerBorrador({
      ...editorLocal.borrador,
      schema_version: editorLocal.borrador.schema_version,
      blocks: [...editorLocal.borrador.blocks, nuevoBloque],
    })
    editorLocal.establecerPendiente(null)
    editorLocal.establecerAviso(
      `Artefacto vinculado (${eleccion.caption}). Guarda la versión para confirmarlo.`,
    )
    establecerSelectorArtefactos(null)
  }

  function reemplazarEnCapitulo() {
    const buscar = textoBuscar.trim()
    if (!buscar || !editorLocal.borrador) return
    let reemplazos = 0
    const citasBase = citasEfectivas(
      editorLocal.cargado,
      editorLocal.citasLocales,
    )
    const nuevasCitasPorBloque = new Map<string, typeof citasBase>()
    for (const c of citasBase) {
      nuevasCitasPorBloque.set(c.block_id, [
        ...(nuevasCitasPorBloque.get(c.block_id) ?? []),
        c,
      ])
    }
    let huboCambioCitas = false
    const nuevosBloques = editorLocal.borrador.blocks.map((b) => {
      const citasBloque = nuevasCitasPorBloque.get(b.id) ?? []
      if ("text" in b && b.text.includes(buscar)) {
        if (b.type === "paragraph" && citasBloque.length > 0) {
          const res = reemplazarTextoConCitas(
            b.text,
            buscar,
            textoReemplazo,
            citasBloque,
          )
          reemplazos += res.reemplazos
          nuevasCitasPorBloque.set(b.id, res.citas)
          huboCambioCitas = true
          return { ...b, text: res.texto }
        }
        if (citasBloque.length === 0) {
          reemplazos += b.text.split(buscar).length - 1
          return { ...b, text: b.text.split(buscar).join(textoReemplazo) }
        }
      }
      if ("items" in b) {
        const items = b.items.map((it) => {
          if (it.includes(buscar)) {
            reemplazos += it.split(buscar).length - 1
            return it.split(buscar).join(textoReemplazo)
          }
          return it
        })
        return { ...b, items }
      }
      return b
    })
    if (reemplazos > 0) {
      editorLocal.establecerBorrador({
        ...editorLocal.borrador,
        blocks: nuevosBloques,
      })
      if (huboCambioCitas) {
        const todas = nuevosBloques.flatMap(
          (b) => nuevasCitasPorBloque.get(b.id) ?? [],
        )
        editorLocal.establecerCitasLocales(todas)
      }
      editorLocal.establecerPendiente(null)
      establecerVersionDom((v) => v + 1)
      editorLocal.establecerAviso(
        `Se reemplazaron ${reemplazos} coincidencia(s) de «${buscar}».`,
      )
    } else {
      editorLocal.establecerAviso(
        `No se encontraron coincidencias editables de «${buscar}».`,
      )
    }
  }

  async function manejarSintetizarProsa() {
    if (sintetizandoProsa || editorLocal.numeroCapitulo === null) return
    establecerSintetizandoProsa(true)
    editorLocal.establecerAviso(null)
    try {
      const res = await sintetizarCapituloProsa(
        proyecto.project_id,
        editorLocal.numeroCapitulo,
        "",
        tokenCsrf,
      )
      establecerPropuestaSintesis(res)
    } catch (err) {
      const msg =
        err instanceof Error
          ? err.message
          : "No se pudo sintetizar el capítulo con IA."
      editorLocal.establecerAviso(msg)
    } finally {
      establecerSintetizandoProsa(false)
    }
  }

  function aplicarPropuestaSintesis() {
    if (!propuestaSintesis || !editorLocal.borrador) return
    editorLocal.establecerBorrador(propuestaSintesis.after_tree)
    editorLocal.establecerPendiente(null)
    establecerVersionDom((v) => v + 1)
    editorLocal.establecerAviso(
      `Prosa consolidada aplicada (${propuestaSintesis.word_count_before} → ${propuestaSintesis.word_count_after} palabras). Guarda versión para persistirla.`,
    )
    establecerPropuestaSintesis(null)
  }

  async function manejarMejorarParrafoIA(
    idBloque: string,
    texto: string,
    modo: "expand" | "polish",
  ) {
    if (
      bloqueMejorandoId ||
      editorLocal.numeroCapitulo === null ||
      !editorLocal.borrador
    )
      return
    establecerBloqueMejorandoId(idBloque)
    try {
      const res = await mejorarParrafoCapitulo(
        proyecto.project_id,
        editorLocal.numeroCapitulo,
        { block_id: idBloque, text: texto, mode: modo },
        tokenCsrf,
      )
      const nuevosBloques = editorLocal.borrador.blocks.map((b) =>
        b.id === idBloque && b.type === "paragraph"
          ? { ...b, text: res.enhanced_text }
          : b,
      )
      editorLocal.establecerBorrador({
        ...editorLocal.borrador,
        blocks: nuevosBloques,
      })
      editorLocal.establecerPendiente(null)
      establecerVersionDom((v) => v + 1)
      establecerDeshacerMejoraIA({ idBloque, textoPrevio: texto })
      editorLocal.establecerAviso(
        `Párrafo ${
          modo === "expand" ? "expandido" : "pulido"
        } con IA (${res.word_count_before} → ${res.word_count_after} palabras). Guarda versión para conservarlo.`,
      )
    } catch (err) {
      const msg =
        err instanceof Error
          ? err.message
          : "No se pudo mejorar el párrafo con IA."
      editorLocal.establecerAviso(msg)
    } finally {
      establecerBloqueMejorandoId(null)
    }
  }

  function revertirUltimaMejoraIA() {
    if (!deshacerMejoraIA || !editorLocal.borrador) return
    const nuevosBloques = editorLocal.borrador.blocks.map((b) =>
      b.id === deshacerMejoraIA.idBloque && b.type === "paragraph"
        ? { ...b, text: deshacerMejoraIA.textoPrevio }
        : b,
    )
    editorLocal.establecerBorrador({
      ...editorLocal.borrador,
      blocks: nuevosBloques,
    })
    editorLocal.establecerPendiente(null)
    establecerVersionDom((v) => v + 1)
    establecerDeshacerMejoraIA(null)
    editorLocal.establecerAviso("Se restauró el texto original del párrafo.")
  }

  async function manejarEnviarRevision() {
    if (
      enviandoRevision ||
      editorLocal.numeroCapitulo === null ||
      !editorLocal.borrador
    )
      return
    const validacion = validarCapituloPreEnvio(
      editorLocal.borrador.blocks,
      editorLocal.comentarios,
    )
    if (validacion.advertencias.length > 0) {
      const confirmar = window.confirm(
        `Antes de enviar el Capítulo ${editorLocal.numeroCapitulo} a revisión se detectaron avisos:\n\n• ${validacion.advertencias.join("\n• ")}\n\n¿Deseas enviarlo de todas formas?`,
      )
      if (!confirmar) return
    } else {
      const confirmar = window.confirm(
        `¿Enviar el Capítulo ${editorLocal.numeroCapitulo} (${validacion.palabras} palabras) al asesor para revisión?`,
      )
      if (!confirmar) return
    }
    establecerEnviandoRevision(true)
    try {
      await enviarCapitulo(
        proyecto.project_id,
        editorLocal.numeroCapitulo,
        tokenCsrf,
      )
      editorLocal.recargarBorrador()
      editorLocal.establecerAviso(
        `Capítulo ${editorLocal.numeroCapitulo} enviado al asesor para revisión.`,
      )
    } catch (err) {
      const msg =
        err instanceof Error
          ? err.message
          : "No se pudo enviar el capítulo a revisión."
      editorLocal.establecerAviso(msg)
    } finally {
      establecerEnviandoRevision(false)
    }
  }

  const puedeEnviarRevisionDirecto =
    proyecto.role === "OWNER" &&
    Boolean(editorLocal.cargado) &&
    (editorLocal.cargado?.estado.status === "DRAFT" ||
      editorLocal.cargado?.estado.status === "CHANGES_REQUESTED")

  if (editorLocal.numeroCapitulo === null && !editorLocal.cargando) {
    return (
      <main className="pagina">
        <p className="aviso">
          El recorrido publicado del proyecto no asigna capítulos con número,
          por lo que el editor no tiene documentos que abrir.
        </p>
        {selectorArtefactos && (
          <SelectorArtefactos
            idProyecto={proyecto.project_id}
            type={selectorArtefactos}
            alSeleccionar={insertarArtefactoSeleccionado}
            alCancelar={() => establecerSelectorArtefactos(null)}
          />
        )}
      </main>
    )
  }

  return (
    <main className="editor-pagina">
      <BarraSuperior
        numeroCapitulo={editorLocal.numeroCapitulo}
        cargado={editorLocal.cargado}
        modoDocumento={editorLocal.modoDocumento}
        onAbrirModo={editorLocal.abrirVersion}
        estadoGuardadoTexto={editorLocal.estadoGuardadoTexto}
        panelIzquierdoAbierto={editorLocal.panelIzquierdoAbierto}
        onAlternarIzquierdo={() => {
          const abrir = !editorLocal.panelIzquierdoAbierto
          editorLocal.establecerPanelIzquierdoAbierto(abrir)
          if (abrir && window.innerWidth < 1440) {
            editorLocal.establecerPanelDerechoAbierto(false)
          }
        }}
        panelDerechoAbierto={editorLocal.panelDerechoAbierto}
        onAlternarDerecho={() => {
          const abrir = !editorLocal.panelDerechoAbierto
          editorLocal.establecerPanelDerechoAbierto(abrir)
          if (abrir && window.innerWidth < 1440) {
            editorLocal.establecerPanelIzquierdoAbierto(false)
          }
        }}
        puedeEditar={editorLocal.editable}
        ocupado={editorLocal.ocupado}
        borrador={editorLocal.borrador}
        guardando={editorLocal.guardando}
        pendiente={editorLocal.pendiente}
        necesitaGuardado={editorLocal.necesitaGuardado}
        onAgregarBloque={agregarBloque}
        onGuardar={editorLocal.ejecutarGuardado}
        estiloExportacion={estiloExportacion}
        alCambiarEstiloExportacion={cambiarEstilo}
        zoom={zoom}
        alCambiarZoom={establecerZoom}
        alExportarDocx={() => void exportarDocx()}
        puedeExportar={puedeExportar}
        alAbrirAsistente={
          proyecto.role === "OWNER"
            ? () => {
                editorLocal.establecerPanelDerechoAbierto(true)
                editorLocal.establecerPestanaDerecha("asistente")
              }
            : undefined
        }
        tipoBloqueActivo={tipoBloqueActivo}
        alCambiarTipoBloqueActivo={cambiarTipoBloqueActivo}
        alAplicarFormatoInline={aplicarFormatoInline}
        familiaFuente={familiaFuente}
        familiasFuente={familiasFuente}
        fuentesRecientes={fuentesRecientes}
        tamanoFuente={tamanoFuente}
        cargandoFuentes={cargandoFuentes}
        alCambiarFamiliaFuente={cambiarFamiliaFuente}
        alCambiarTamanoFuente={cambiarTamanoFuente}
        alCargarFuentesLocales={() => void cargarFuentesLocales()}
        alAplicarComando={aplicarComandoEditor}
        alInsertarCitaActiva={insertarCitaActiva}
        alAbrirSelectorArtefactos={(tipo) => establecerSelectorArtefactos(tipo)}
        alAlternarBuscar={() => establecerMostrarBuscar((actual) => !actual)}
        alSintetizarProsa={
          proyecto.role === "OWNER"
            ? () => void manejarSintetizarProsa()
            : undefined
        }
        sintetizandoProsa={sintetizandoProsa}
        alEnviarRevision={
          proyecto.role === "OWNER"
            ? () => void manejarEnviarRevision()
            : undefined
        }
        enviandoRevision={enviandoRevision}
        puedeEnviarRevision={puedeEnviarRevisionDirecto}
        cantidadPalabras={cantidadPalabras}
        paginasEstimadas={paginasEstimadas}
      />
      {propuestaSintesis && (
        <div
          className="editor-buscar-barra"
          role="region"
          aria-label="Vista previa de síntesis de capítulo"
          style={{ flexDirection: "column", alignItems: "stretch", gap: "8px" }}
        >
          <div
            style={{
              display: "flex",
              alignItems: "center",
              gap: "10px",
              flexWrap: "wrap",
            }}
          >
            <div style={{ flex: 1, fontSize: "0.88rem" }}>
              <strong>
                Prosa continua lista ({propuestaSintesis.word_count_before} →{" "}
                {propuestaSintesis.word_count_after} palabras):
              </strong>{" "}
              {propuestaSintesis.summary}
            </div>
            <button
              type="button"
              className="boton boton-principal"
              onClick={aplicarPropuestaSintesis}
            >
              Aplicar prosa al capítulo
            </button>
            <button
              type="button"
              className="boton boton-secundario"
              onClick={() => establecerPropuestaSintesis(null)}
            >
              Descartar
            </button>
          </div>
          <TarjetaConcordanciaEvidencia
            concordancia={propuestaSintesis.evidence_concordance}
            idProyecto={proyecto.project_id}
            compacto
          />
        </div>
      )}
      {deshacerMejoraIA && (
        <div
          className="editor-buscar-barra"
          role="status"
          aria-label="Deshacer mejora de párrafo con IA"
        >
          <span style={{ flex: 1, fontSize: "0.86rem" }}>
            Se actualizó el párrafo con IA. Puedes deshacer el cambio si
            prefieres tu redacción previa.
          </span>
          <button
            type="button"
            className="boton boton-secundario"
            onClick={revertirUltimaMejoraIA}
          >
            Deshacer mejora IA
          </button>
          <button
            type="button"
            className="texto-enlace"
            onClick={() => establecerDeshacerMejoraIA(null)}
          >
            Cerrar
          </button>
        </div>
      )}
      {mostrarBuscar && (
        <div
          className="editor-buscar-barra"
          role="region"
          aria-label="Buscar y reemplazar"
        >
          <input
            type="text"
            placeholder="Buscar texto…"
            value={textoBuscar}
            onChange={(e) => establecerTextoBuscar(e.target.value)}
          />
          <input
            type="text"
            placeholder="Reemplazar por…"
            value={textoReemplazo}
            onChange={(e) => establecerTextoReemplazo(e.target.value)}
          />
          <button
            type="button"
            className="boton boton-secundario"
            disabled={!textoBuscar.trim()}
            onClick={reemplazarEnCapitulo}
          >
            Reemplazar todo
          </button>
          <button
            type="button"
            className="texto-enlace"
            onClick={() => establecerMostrarBuscar(false)}
          >
            Cerrar
          </button>
        </div>
      )}
      <div
        ref={refPestanasMoviles}
        className="editor-tabs-movil"
        role="tablist"
        aria-label="Paneles del editor en móvil"
      >
        <button
          type="button"
          role="tab"
          aria-selected={panelMovilActivo === "estructura"}
          className={panelMovilActivo === "estructura" ? "activo" : ""}
          onClick={() => {
            editorLocal.establecerPanelIzquierdoAbierto(true)
            establecerPanelMovilActivo("estructura")
          }}
        >
          Estructura
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={panelMovilActivo === "documento"}
          className={panelMovilActivo === "documento" ? "activo" : ""}
          onClick={() => establecerPanelMovilActivo("documento")}
        >
          Documento
        </button>
        <button
          type="button"
          role="tab"
          aria-selected={panelMovilActivo === "ia"}
          className={panelMovilActivo === "ia" ? "activo" : ""}
          onClick={() => {
            editorLocal.establecerPanelDerechoAbierto(true)
            establecerPanelMovilActivo("ia")
          }}
        >
          Asistente TesIA
        </button>
      </div>
      <div
        data-panel-movil={panelMovilActivo}
        className={`editor-espacio-trabajo ${
          !editorLocal.panelIzquierdoAbierto ? "izquierda-contraida" : ""
        } ${!editorLocal.panelDerechoAbierto ? "derecha-contraida" : ""}`}
        style={
          editorLocal.panelDerechoAbierto
            ? {
                "--ed-panel-derecho-ancho": `${anchoPanelDerecho}px`,
              } as CSSProperties
            : undefined
        }
      >
        {(editorLocal.panelIzquierdoAbierto ||
          panelMovilActivo === "estructura") && (
          <PanelEstructura
            numerosCapitulo={editorLocal.numerosCapitulo}
            numeroCapitulo={editorLocal.numeroCapitulo}
            tareasRecorrido={editorLocal.tareasRecorrido}
            onCambiarCapitulo={(num) => {
              editorLocal.cambiar(num)
              establecerPanelMovilActivo("documento")
            }}
            cargado={editorLocal.cargado}
            borrador={editorLocal.borrador}
            fuentes={editorLocal.fuentes}
            pestana={editorLocal.pestanaIzquierda}
            alCambiarPestana={editorLocal.establecerPestanaIzquierda}
          />
        )}
        <PanelDocumento
          errorLocal={editorLocal.errorLocal}
          aviso={editorLocal.aviso}
          documentoDesactualizado={!!editorLocal.cargado?.documento.is_stale}
          documentoServidor={editorLocal.documentoServidor}
          cargado={editorLocal.cargado}
          borrador={editorLocal.borrador}
          modoSoloLectura={editorLocal.modoSoloLectura}
          modoDocumento={editorLocal.modoDocumento}
          rol={proyecto.role}
          proyecto={proyecto}
          usuario={usuario}
          paginasEstimadas={paginasEstimadas}
          versionDom={versionDom}
          refFormatoTexto={refFormatoTexto}
          detalleInstantanea={editorLocal.detalleInstantanea}
          citasPorBloque={editorLocal.citasPorBloque}
          editable={
            editorLocal.editable &&
            !editorLocal.ocupado &&
            editorLocal.modoDocumento === "borrador"
          }
          ocupado={editorLocal.ocupado}
          alEstablecerBloque={bloques.establecerBloque}
          alReemplazarBloques={(nuevos) => {
            if (!editorLocal.borrador) return
            editorLocal.establecerBorrador({
              ...editorLocal.borrador,
              schema_version: nuevos.some(
                (bloque) =>
                  "text_styles" in bloque &&
                  (bloque.text_styles?.length ?? 0) > 0,
              )
                ? 3
                : editorLocal.borrador.schema_version,
              blocks: nuevos,
            })
            editorLocal.establecerPendiente(null)
          }}
          onAgregarParrafo={() => agregarBloque("paragraph")}
          onMoverBloque={bloques.moverBloque}
          onQuitarBloque={bloques.quitarBloque}
          onInsertarCita={editorLocal.insertarCita}
          onInsertarCitaDirecta={editorLocal.insertarCitaDirecta}
          onActualizarLocalizadorCita={editorLocal.actualizarLocalizadorCita}
          onRetirarCita={editorLocal.retirarCita}
          onConsultarVigente={editorLocal.ejecutarConsulta}
          onRecargar={editorLocal.recargarBorrador}
          estiloExportacion={estiloExportacion}
          zoom={zoom}
          bloqueActivoId={bloqueActivoId}
          alEnfocarBloque={establecerBloqueActivoId}
          alCambiarCursor={(idBloque, offsetUtf16) =>
            establecerCursorActivo({ idBloque, offsetUtf16 })
          }
          fuentes={editorLocal.fuentes}
          margenPx={margenPx}
          alCambiarMargenPx={cambiarMargenPx}
          tituloCortoApa={tituloCortoApa}
          alCambiarTituloCortoApa={cambiarTituloCortoApa}
          subtituloIeee={subtituloIeee}
          alCambiarSubtituloIeee={cambiarSubtituloIeee}
          hojaBlancaEnOscuro={tema === "oscuro" && hojaBlancaEnOscuro}
          alCambiarTotalPaginas={establecerPaginasRealesDom}
          limpiandoPuntoCero={limpiandoPuntoCero}
          onLimpiarPuntoCero={async () => {
            if (limpiandoPuntoCero) return
            establecerLimpiandoPuntoCero(true)
            try {
              await limpiarPuntoCeroCapitulo1(proyecto.project_id, tokenCsrf)
              editorLocal.recargarBorrador()
            } finally {
              establecerLimpiandoPuntoCero(false)
            }
          }}
          alAbrirAsistenteIA={() => {
            editorLocal.establecerPanelDerechoAbierto(true)
            editorLocal.establecerPestanaDerecha("asistente")
          }}
          bloqueMejorandoId={bloqueMejorandoId}
          onMejorarParrafoIA={
            proyecto.role === "OWNER"
              ? (idBloque, texto, modo) =>
                  void manejarMejorarParrafoIA(idBloque, texto, modo)
              : undefined
          }
        />
        {(editorLocal.panelDerechoAbierto || panelMovilActivo === "ia") && (
          <PanelAsistencia
            fuentes={editorLocal.fuentes}
            pestana={editorLocal.pestanaDerecha}
            alCambiarPestana={editorLocal.establecerPestanaDerecha}
            idProyecto={proyecto.project_id}
            numeroCapitulo={editorLocal.numeroCapitulo}
            borrador={editorLocal.borrador}
            tokenCsrf={tokenCsrf}
            esPropietario={proyecto.role === "OWNER"}
            esAsesor={proyecto.role === "ADVISOR"}
            instantaneas={editorLocal.instantaneas}
            cargandoVersion={editorLocal.cargandoVersion}
            alAbrirVersion={(identificador) =>
              editorLocal.abrirVersion("instantanea", identificador)
            }
            comentarios={editorLocal.comentarios}
            abiertas={editorLocal.abiertas}
            resolviendoId={editorLocal.resolviendoId}
            puedeResolver={proyecto.permissions.can_review_chapters}
            alResolver={editorLocal.resolver}
            alNoAutorizado={alNoAutorizado}
            versionEstado={versionEstado}
            alRecargarDocumento={editorLocal.recargarBorrador}
            alCambiarVersionEstado={alCambiarVersionEstado}
            tieneRevisionCanonica={Boolean(
              editorLocal.cargado?.documento.revision_id,
            )}
            revisionId={editorLocal.cargado?.documento.revision_id ?? null}
            congeladoCalidad={
              editorLocal.modoDocumento !== "borrador"
                ? editorLocal.detalleInstantanea?.quality_report
                : null
            }
            insumoExterno={insumoExterno}
            alLimpiarInsumoExterno={() => establecerInsumoExterno(null)}
            alAtenderObservacionConIA={(c: ComentarioRevision) => {
              establecerInsumoExterno({
                id: `obs-${c.comment_id}`,
                origen: "OBSERVACION_ASESOR",
                titulo: `${c.author} (${new Date(c.created_at).toLocaleDateString()})`,
                texto: c.body,
                citaBloque: c.selected_text || undefined,
              })
              editorLocal.establecerPanelDerechoAbierto(true)
              editorLocal.establecerPestanaDerecha("asistente")
            }}
            alInsertarAporteEnCapitulo={(aporte: ContribucionApoyoProyecto) => {
              if (!editorLocal.borrador) return
              const idBloque =
                typeof crypto !== "undefined" &&
                typeof crypto.randomUUID === "function"
                  ? crypto.randomUUID()
                  : `apoyo-${Date.now()}`
              const nuevoBloque = {
                id: idBloque,
                type: "paragraph" as const,
                text: aporte.response_text,
              }
              editorLocal.establecerBorrador({
                ...editorLocal.borrador,
                blocks: [...editorLocal.borrador.blocks, nuevoBloque],
              })
            }}
            alInsertarBloque={(bloque: BloqueCapitulo) => {
              if (!editorLocal.borrador) return
              editorLocal.establecerBorrador({
                ...editorLocal.borrador,
                blocks: [...editorLocal.borrador.blocks, bloque],
              })
            }}
            alAbrirEstudioCompleto={() =>
              navegar(rutaProyecto(proyecto.project_id, "artefactos"))
            }
            redimensionando={redimensionandoDerecha}
            alIniciarRedimension={iniciarRedimensionDerecha}
            alRestaurarAncho={() => establecerAnchoPanelDerecho(320)}
            alUsarAporteComoInsumoIA={(aporte: ContribucionApoyoProyecto) => {
              const resumenExtractos = aporte.source_excerpts
                .map(
                  (ex) => `${ex.source_title} (p. ${ex.page_no}): "${ex.text}"`,
                )
                .join("\n")
              establecerInsumoExterno({
                id: aporte.contribution_id,
                origen: "APORTE_AYUDANTE",
                titulo: `${aporte.author_name} (${aporte.task_id})`,
                texto: resumenExtractos
                  ? `${aporte.response_text}\n\nExtractos:\n${resumenExtractos}`
                  : aporte.response_text,
              })
              editorLocal.establecerPanelDerechoAbierto(true)
              editorLocal.establecerPestanaDerecha("asistente")
            }}
          />
        )}
      </div>
      {editorLocal.modalCita &&
        editorLocal.borrador &&
        (() => {
          const bloque = editorLocal.borrador.blocks.find(
            (b) => b.id === editorLocal.modalCita!.idBloque,
          )
          if (!bloque) return null
          return (
            <ModalCita
              bloque={bloque}
              indiceUtf16={editorLocal.modalCita.indiceUtf16}
              fuentes={editorLocal.fuentes}
              onCancelar={editorLocal.cerrarModalCita}
              onConfirmar={editorLocal.confirmarCita}
            />
          )
        })()}
      {selectorArtefactos && (
        <SelectorArtefactos
          idProyecto={proyecto.project_id}
          type={selectorArtefactos}
          alSeleccionar={insertarArtefactoSeleccionado}
          alCancelar={() => establecerSelectorArtefactos(null)}
        />
      )}
      <footer className="editor-barra-estado" aria-label="Estado del documento">
        <div className="editor-barra-estado-izquierda">
          <span>Página 1 de {paginasRealesDom ?? paginasEstimadas}</span>
          <span className="editor-barra-estado-sep">·</span>
          <span>
            {cantidadPalabras} {cantidadPalabras === 1 ? "palabra" : "palabras"}
          </span>
          <span className="editor-barra-estado-sep">·</span>
          <span>
            {estiloExportacion === "IEEE" ? "IEEE (2 col.)" : "APA 7 (1 col.)"}
          </span>
          <span className="editor-barra-estado-sep">·</span>
          <span>{editorLocal.estadoGuardadoTexto}</span>
        </div>
        <div className="editor-barra-estado-derecha">
          {tema === "oscuro" && (
            <button
              type="button"
              className={`editor-estado-btn ${
                hojaBlancaEnOscuro ? "activo" : ""
              }`}
              onClick={() => establecerHojaBlancaEnOscuro((actual) => !actual)}
              title={
                hojaBlancaEnOscuro
                  ? "Cambiar a hoja oscura"
                  : "Cambiar a hoja blanca"
              }
            >
              {hojaBlancaEnOscuro ? "Hoja oscura" : "Hoja blanca"}
            </button>
          )}
          <label className="editor-estado-zoom">
            <span>Zoom</span>
            <select
              aria-label="Zoom de hoja"
              value={zoom}
              onChange={(evento) => establecerZoom(Number(evento.target.value))}
            >
              <option value={75}>75%</option>
              <option value={90}>90%</option>
              <option value={100}>100%</option>
              <option value={115}>115%</option>
              <option value={125}>125%</option>
            </select>
          </label>
        </div>
      </footer>
    </main>
  )
}
