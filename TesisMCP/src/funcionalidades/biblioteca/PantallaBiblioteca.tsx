import { useCallback, useEffect, useMemo, useRef, useState } from "react"
import { ErrorAPI } from "../../api/cliente"
import { IndicadorCarga } from "../../aplicacion/base"
import { LectorReferenciasFuente } from "./LectorReferenciasFuente"
import { BuscadorFuentesUnificado } from "./BuscadorFuentesUnificado"
import { VisorEvidenciaEstructurada, TablaEstructuradaHtml, construirPlanBloquesEvidencia } from "./VisorEvidenciaEstructurada"
import { traducirEtiquetaEstado } from "../../aplicacion/etiquetasComunes"
import { useIndicadorPestanas } from "../../aplicacion/useIndicadorPestanas"
import { PanelPasajes } from "../../aplicacion/fuentes/PanelPasajes"
import {
  conectarZoteroApiKey,
  desconectarZotero,
  obtenerTrabajoDocumento,
  ejecutarTrabajoPdfBajoDemanda,
  ejecutarTrabajoBibliografiaBajoDemanda,
  urlPdfOriginal,
  encolarTrabajoFuente,
  obtenerVerificacionDOIFuente,
  obtenerAnalisisGrobidFuente,
  obtenerAnalisisBibliograficoFuente,
  cargarManuscrito,
  listarManuscritos,
  obtenerManuscrito,
  indexarPasajesFuente,
  decidirDuplicadoFuente,
  obtenerEstadoZotero,
  importarArchivoBibliografico,
  importarElementoZotero,
  listarEstrategiasBusqueda,
  crearEstrategiaBusqueda,
  registrarEjecucionBusquedaManual,
  listarEjecucionesBusquedaManual,
  revisarEstrategiaBusqueda,
  listarExtractosFuente,
  listarSegmentosFuente,
  listarFuentes,
  listarElementosZotero,
  buscarDescubrimientoPeru,
  buscarEnSemanticScholar,
  seleccionarCandidatoDescubrimiento,
  cargarFuente,
  reintentarExtraccionFuente,
} from "../../api/fuentes"
import type {
  CandidatoDescubrimiento,
  TrabajoDocumento,
  EstadoProyecto,
  ResumenProyecto,
  EstrategiaBusqueda,
  EjecucionBusqueda,
  AnalisisGrobid,
  AnalisisBibliografico,
  DocumentoManuscrito,
  UsuarioSesion,
  DocumentoFuente,
  ExtractoFuente,
  SegmentoFuente,
  EstadoConexionZotero,
} from "../../api/tipos"

interface PropiedadesPantallaBiblioteca {
  proyecto: ResumenProyecto
  detalles: EstadoProyecto
  usuario: UsuarioSesion
  tokenCsrf: string
  alVolver: () => void
  alNoAutorizado: () => void
  alPerderAcceso: () => void
  alCerrarSesion: () => Promise<void>
}

type PestanaBiblioteca = "fuentes" | "subir" | "pasajes" | "descubrimiento" | "estrategias" | "manuscritos" | "zotero"
type CandidatoDuplicado = { source_id: string; match: string; title: string; provider: string; provider_record_id: string }
type RevisionDuplicados = { idFuente: string; tituloFuente: string; candidatos: CandidatoDuplicado[] }
const valorFechaLocalEntrada = () => new Date(Date.now() - new Date().getTimezoneOffset() * 60_000).toISOString().slice(0, 10)

function interpretarSeleccionPaginasFisicas(valor: string, limiteLocal: number, proposito: string): number[] | undefined {
  if (!valor.trim()) return undefined
  const paginasLocales = new Set<number>()
  for (const tokenLocal of valor.split(",").map((parte) => parte.trim()).filter(Boolean)) {
    const match = tokenLocal.match(/^(\d+)(?:\s*-\s*(\d+))?$/)
    if (!match) throw new Error("Usa páginas como 2-12, 18, 24-30.")
    const inicioLocal = Number(match[1])
    const finLocal = Number(match[2] || match[1])
    if (inicioLocal < 1 || finLocal < inicioLocal || finLocal - inicioLocal >= limiteLocal) throw new Error(`El rango de páginas ${proposito} supera el límite de ${limiteLocal}.`)
    for (let pagina = inicioLocal; pagina <= finLocal; pagina += 1) paginasLocales.add(pagina)
    if (paginasLocales.size > limiteLocal) throw new Error(`Selecciona como máximo ${limiteLocal} páginas físicas ${proposito}.`)
  }
  if (!paginasLocales.size) throw new Error("Indica al menos una página física.")
  return Array.from(paginasLocales).sort((izquierda, derecha) => izquierda - derecha)
}

function etiquetaEtapaProgreso(etapa?: string): string {
  const etiquetas: Record<string, string> = {
    QUEUED: "en cola",
    INITIALIZING_MODELS: "inicializando modelos CPU",
    STRUCTURING_PAGES: "analizando estructura y orden de lectura",
    OCR_ENGINE_RUNNING: "reconociendo texto OCR",
    EXTRACTING_TEXT: "extrayendo texto por página",
    STRUCTURING_LAYOUT: "organizando tablas y columnas",
    SAVING_RESULTS: "guardando resultados",
    COMPLETED: "estructura procesada",
    PARTIAL: "completado parcialmente",
    SKIPPED_NO_DIGITAL_TEXT: "sin capa digital; requiere OCR",
    FAILED: "falló",
  }
  return etapa ? etiquetas[etapa] || etapa : "procesando"
}

function fuenteRequiereRevisionVisual(fuente: DocumentoFuente): boolean {
  const ordenamiento = fuente.extraction_details?.text_ordering
  return Boolean(ordenamiento && typeof ordenamiento === "object"
    && (ordenamiento as Record<string, unknown>).requires_visual_review === true)
}

function listaPaginasEnteras(valor: unknown): number[] {
  if (!Array.isArray(valor)) return []
  return valor.filter((item): item is number => typeof item === "number" && Number.isInteger(item) && item >= 1)
}

function paginasOcrPendientes(fuente: DocumentoFuente): number[] {
  const detalles = fuente.extraction_details || {}
  if (Array.isArray(detalles.ocr_pages_remaining)) {
    return listaPaginasEnteras(detalles.ocr_pages_remaining)
  }
  if (Array.isArray(detalles.pages_requiring_ocr)) {
    return listaPaginasEnteras(detalles.pages_requiring_ocr)
  }
  const enBlanco = new Set(listaPaginasEnteras(detalles.blank_pages))
  if (typeof fuente.physical_page_count === "number" && fuente.physical_page_count > 0) {
    const escaneadasMinimo = new Set(listaPaginasEnteras(detalles.scanned_pages_with_minimal_text))
    const conTexto = new Set([
      ...listaPaginasEnteras(detalles.pages_with_digital_text),
      ...listaPaginasEnteras(detalles.pages_with_text_after_ocr),
      ...listaPaginasEnteras(detalles.ocr_empty_pages),
    ])
    if (conTexto.size > 0 || fuente.verification_status === "OCR_REQUIRED") {
      const pendientes: number[] = []
      for (let p = 1; p <= fuente.physical_page_count; p += 1) {
        if (!enBlanco.has(p) && (!conTexto.has(p) || escaneadasMinimo.has(p))) pendientes.push(p)
      }
      return pendientes
    }
  }
  return []
}

function paginasEnBlanco(fuente: DocumentoFuente): number[] {
  return listaPaginasEnteras(fuente.extraction_details?.blank_pages)
}

function paginasEscaneadasConTextoMinimo(fuente: DocumentoFuente): number[] {
  return listaPaginasEnteras(fuente.extraction_details?.scanned_pages_with_minimal_text)
}

function formatearTextoLecturaLimpia(textoCrudo: string): string {
  const normalizado = textoCrudo
    .replace(/\r\n/g, "\n")
    .replace(/([A-Za-zÁÉÍÓÚáéíóúÑñ])-\n([a-záéíóúñ])/g, "$1$2")
  const bloques = normalizado.split(/\n{2,}/)
  return bloques
    .map((bloque) => {
      const lineas = bloque.split("\n").map((l) => l.trim()).filter(Boolean)
      if (lineas.length <= 1) return lineas[0] ?? ""
      if (lineas.length >= 3) {
        const promedioLongitud = lineas.reduce((acc, linea) => acc + linea.length, 0) / lineas.length
        const proporcionFinPuntuacion = lineas.filter((linea) => /[.!?]$/.test(linea)).length / lineas.length
        if (promedioLongitud < 58 && proporcionFinPuntuacion < 0.35) {
          return lineas.join("\n")
        }
      }
      const salida: string[] = []
      let acumulado = ""
      for (const linea of lineas) {
        const esListaOTituloCorto =
          /^(?:[-•*–—]\s|\d{1,3}[.)]\s)/.test(linea)
          || (linea.length <= 44 && (linea === linea.toUpperCase() || linea.endsWith(":")))
        if (esListaOTituloCorto) {
          if (acumulado) {
            salida.push(acumulado)
            acumulado = ""
          }
          salida.push(linea)
        } else if (!acumulado) {
          acumulado = linea
        } else if (/[.!?:]$/.test(acumulado) && acumulado.length <= 54) {
          salida.push(acumulado)
          acumulado = linea
        } else {
          acumulado = `${acumulado} ${linea}`
        }
      }
      if (acumulado) salida.push(acumulado)
      return salida.join("\n")
    })
    .filter(Boolean)
    .join("\n\n")
}

function paginasOcrSinTexto(fuente: DocumentoFuente): number[] {
  return listaPaginasEnteras(fuente.extraction_details?.ocr_empty_pages)
}

function primeraPaginaConTexto(fuente: DocumentoFuente): number {
  const detalles = fuente.extraction_details || {}
  const paginas = [
    ...listaPaginasEnteras(detalles.pages_with_digital_text),
    ...listaPaginasEnteras(detalles.pages_with_text_after_ocr),
  ].sort((a, b) => a - b)
  return paginas[0] ?? 1
}

export default function PantallaBiblioteca({
  proyecto,
  tokenCsrf,
  alNoAutorizado,
  alPerderAcceso,
}: PropiedadesPantallaBiblioteca) {
  const [pdfModalFuente, establecerPdfModalFuente] = useState<DocumentoFuente | null>(null)
  const [pdfModalUrl, establecerPdfModalUrl] = useState<string | null>(null)
  const [pdfModalCargando, establecerPdfModalCargando] = useState(false)
  const [pdfModalError, establecerPdfModalError] = useState<string | null>(null)

  const cerrarModalPdfOriginal = () => {
    if (pdfModalUrl) {
      URL.revokeObjectURL(pdfModalUrl)
    }
    establecerPdfModalFuente(null)
    establecerPdfModalUrl(null)
    establecerPdfModalCargando(false)
    establecerPdfModalError(null)
  }

  const abrirModalPdfOriginal = async (fuente: DocumentoFuente) => {
    if (pdfModalUrl) {
      URL.revokeObjectURL(pdfModalUrl)
    }
    establecerPdfModalFuente(fuente)
    establecerPdfModalUrl(null)
    establecerPdfModalError(null)
    establecerPdfModalCargando(true)
    try {
      const respuesta = await fetch(urlPdfOriginal(proyecto.project_id, fuente.source_id), {
        credentials: "include",
      })
      if (!respuesta.ok) {
        throw new Error(`No se pudo cargar el PDF (HTTP ${respuesta.status})`)
      }
      const blob = await respuesta.blob()
      establecerPdfModalUrl(URL.createObjectURL(blob))
    } catch (error) {
      establecerPdfModalError(error instanceof Error ? error.message : "No se pudo abrir el PDF en el visor.")
    } finally {
      establecerPdfModalCargando(false)
    }
  }

  const [pestana, establecerPestana] = useState<PestanaBiblioteca>(() => {
    try {
      const tab = new URLSearchParams(window.location.search).get("tab")
      if (tab === "fuentes" || tab === "pasajes" || tab === "descubrimiento" || tab === "estrategias" || tab === "manuscritos" || tab === "zotero") {
        return tab
      }
    } catch { /* fallback a fuentes */ }
    return "fuentes"
  })
  const refPestanas = useIndicadorPestanas<HTMLElement>(pestana)
  const [cargando, establecerCargando] = useState(true)
  const [errorLocal, establecerError] = useState<string | null>(null)
  const [aviso, establecerAviso] = useState<string | null>(null)
  const [fuentes, establecerFuentes] = useState<DocumentoFuente[]>([])
  const [fuenteInspectorId, establecerFuenteInspectorId] = useState<string | null>(null)
  const [inspectorCerrado, establecerInspectorCerrado] = useState<boolean>(() =>
    typeof window !== "undefined" ? window.innerWidth <= 960 : false,
  )
  const limitePaginasDisenoPdf = fuentes[0]?.pdf_layout_page_limit ?? 50

// Selección de fuentes para buscar pasajes.
  const [idsFuentesSeleccionadas, establecerIdsFuentesSeleccionadas] = useState<Set<string>>(new Set())

  // Estado de carga.
  const [etiquetaCarga, establecerEtiquetaCarga] = useState("")
  const [archivoCarga, establecerArchivoCarga] = useState<File | null>(null)
  const [modoTextoPdf, establecerModoTextoPdf] = useState<"READING_ORDER" | "LAYOUT">("READING_ORDER")
  const [paginasDisenoPdf, establecerPaginasDisenoPdf] = useState("")
  const [subiendoArchivo, establecerSubiendoArchivo] = useState(false)
  const [trabajosDocumentales, establecerTrabajosDocumentales] = useState<TrabajoDocumento[]>([])
  const [ejecutandoPdf, establecerEjecucionPdf] = useState<string | null>(null)
  const [reintentandoExtraccionId, establecerReintentandoExtraccionId] = useState<string | null>(null)
  const [ejecutandoBibliografia, establecerEjecucionBibliografia] = useState<string | null>(null)
  const [seleccionesPaginasOcr, establecerSeleccionesPaginasOcr] = useState<Record<string, string>>({})
  const [resultadosGrobid, establecerResultadosGrobid] = useState<Record<string, AnalisisGrobid>>({})
  const [resultadosBibliografia, establecerResultadosBibliografia] = useState<Record<string, AnalisisBibliografico>>({})
  const [resultadosDoi, establecerResultadosDoi] = useState<Record<string, Record<string, unknown>>>({})
  const [manuscritos, establecerManuscritos] = useState<DocumentoManuscrito[]>([])
  const [manuscritoSeleccionado, establecerManuscritoSeleccionado] = useState<DocumentoManuscrito | null>(null)
  const [etiquetaManuscrito, establecerEtiquetaManuscrito] = useState("")
  const [archivoManuscrito, establecerArchivoManuscrito] = useState<File | null>(null)
  const [subiendoManuscrito, establecerSubiendoManuscrito] = useState(false)

  // Ventana dividida (PDF original + extractos y segmentos).
  const [fuenteVisualizada, establecerFuenteVisualizada] = useState<DocumentoFuente | null>(null)
  const [extractosLocales, establecerExtractos] = useState<ExtractoFuente[]>([])
  const [segmentosLocales, establecerSegmentos] = useState<SegmentoFuente[]>([])
  const [totalSegmentos, establecerTotalSegmentos] = useState(0)
  const [entradaPaginaFuente, establecerEntradaPaginaFuente] = useState("1")
  const [paginaFuenteActual, establecerPaginaFuenteActual] = useState(1)
  const [cargandoExtractos, establecerCargandoExtractos] = useState(false)
  const [cargandoMasSegmentos, establecerCargandoMasSegmentos] = useState(false)
  const [visorExtractosPdfUrl, establecerVisorExtractosPdfUrl] = useState<string | null>(null)
  const [visorExtractosPdfCargando, establecerVisorExtractosPdfCargando] = useState(false)
  const [visorExtractosPdfError, establecerVisorExtractosPdfError] = useState<string | null>(null)
  const [copiadoExtractoId, establecerCopiadoExtractoId] = useState<number | string | null>(null)
  const refVisorExtractosPdfUrl = useRef<string | null>(null)
  refVisorExtractosPdfUrl.current = visorExtractosPdfUrl
  const refVisorExtractosFuenteId = useRef<string | null>(null)
  const refSecuenciaVisorPdf = useRef(0)

  const cerrarModalExtractos = useCallback(() => {
    refSecuenciaVisorPdf.current += 1
    refVisorExtractosFuenteId.current = null
    if (refVisorExtractosPdfUrl.current) {
      URL.revokeObjectURL(refVisorExtractosPdfUrl.current)
    }
    establecerVisorExtractosPdfUrl(null)
    establecerVisorExtractosPdfCargando(false)
    establecerVisorExtractosPdfError(null)
    establecerCopiadoExtractoId(null)
    establecerFuenteVisualizada(null)
  }, [])

  useEffect(() => () => {
    if (refVisorExtractosPdfUrl.current) {
      URL.revokeObjectURL(refVisorExtractosPdfUrl.current)
    }
  }, [])

  // Discovery
  const [proveedorDescubrimiento, establecerProveedorDescubrimiento] = useState<"UNIFIED" | "SEMANTIC" | "PERU" | "SCOPUS_WOS">("UNIFIED")
  const [consultaDescubrimiento, establecerConsultaDescubrimiento] = useState("")
  const [resultadosDescubrimiento, establecerResultadosDescubrimiento] = useState<CandidatoDescubrimiento[]>([])
  const [buscandoDescubrimiento, establecerBuscandoDescubrimiento] = useState(false)
  const [idCandidatoImportando, establecerIdCandidatoImportando] = useState<string | null>(null)
  const [revisionDuplicados, establecerRevisionDuplicados] = useState<RevisionDuplicados | null>(null)
  const [colaRevisionDuplicados, establecerColaRevisionDuplicados] = useState<RevisionDuplicados[]>([])
  const [decisionesDuplicadosCompletadas, establecerDecisionesDuplicadosCompletadas] = useState<string[]>([])
  const [estrategiasBusqueda, establecerEstrategiasBusqueda] = useState<EstrategiaBusqueda[]>([])
  const [idEstrategiaSeleccionada, establecerIdEstrategiaSeleccionada] = useState("")
  const [idEjecucionSeleccionada, establecerIdEjecucionSeleccionada] = useState("")
  const [ejecucionesBusqueda, establecerEjecucionesBusqueda] = useState<EjecucionBusqueda[]>([])
  const [editandoEstrategia, establecerEditandoEstrategia] = useState<EstrategiaBusqueda | null>(null)
  const [formularioEstrategia, establecerFormularioEstrategia] = useState({ provider: "OPEN_WEB", title: "", topic: "", query_text: "", search_equation: "", concepts: "", filters: "{}", search_url: "" })
  const [formularioEjecucion, establecerFormularioEjecucion] = useState({ execution_date: valorFechaLocalEntrada(), reported_result_count: "", notes: "" })
  const [guardandoEstrategia, establecerGuardandoEstrategia] = useState(false)
  const [guardandoEjecucion, establecerGuardandoEjecucion] = useState(false)

  // Carga de archivos bibliográficos de Scopus o WoS.
  const [archivoBib, establecerArchivoBib] = useState<File | null>(null)
  const [proveedorBib, establecerProveedorBib] = useState<"SCOPUS" | "WOS" | "OTHER">("SCOPUS")
  const [importandoBib, establecerImportandoBib] = useState(false)

  // Zotero
  const [estadoZotero, establecerEstadoZotero] = useState<EstadoConexionZotero | null>(null)
  const [elementosZotero, establecerElementosZotero] = useState<Array<Record<string, unknown>>>([])
  const [cargandoZotero, establecerCargandoZotero] = useState(false)
  const [errorConfiguracionZotero, establecerErrorConfiguracionZotero] = useState<string | null>(null)
  const [zoteroApiKeyInput, establecerZoteroApiKeyInput] = useState("")
  const [zoteroUserIdInput, establecerZoteroUserIdInput] = useState("")
  const [conectandoZoteroClave, establecerConectandoZoteroClave] = useState(false)

  const secuenciaCarga = useRef(0)
  const refTrabajosDocumentales = useRef(trabajosDocumentales)
  refTrabajosDocumentales.current = trabajosDocumentales
  const tieneTrabajosDocumentalesActivos = trabajosDocumentales.some((trabajo) => trabajo.status === "QUEUED" || trabajo.status === "RUNNING")

  const cargarDatosFuentes = useCallback(async () => {
    const secuenciaLocal = ++secuenciaCarga.current
    establecerCargando(true)
    establecerError(null)
    try {
      const listaLocal = await listarFuentes(proyecto.project_id)
      if (secuenciaLocal !== secuenciaCarga.current) return
      establecerFuentes(listaLocal)
    } catch (causa) {
      if (secuenciaLocal !== secuenciaCarga.current) return
      if (causa instanceof ErrorAPI && causa.status === 401) alNoAutorizado()
      else if (causa instanceof ErrorAPI && causa.status === 404) alPerderAcceso()
      else establecerError(causa instanceof Error ? causa.message : "Error al cargar las fuentes")
    } finally {
      if (secuenciaLocal === secuenciaCarga.current) establecerCargando(false)
    }
  }, [proyecto.project_id, alNoAutorizado, alPerderAcceso])

  const cargarEstrategias = useCallback(async () => {
    try {
      const filas = await listarEstrategiasBusqueda(proyecto.project_id)
      establecerEstrategiasBusqueda(Array.isArray(filas) ? filas : [])
      establecerIdEstrategiaSeleccionada((actual) => filas.some((fila) => fila.strategy_id === actual) ? actual : filas[0]?.strategy_id ?? "")
    } catch (causa) {
      if (causa instanceof ErrorAPI && causa.status === 401) alNoAutorizado()
      else establecerError(causa instanceof Error ? causa.message : "No se pudieron cargar las estrategias de búsqueda.")
    }
  }, [proyecto.project_id, alNoAutorizado])

  useEffect(() => {
    void cargarDatosFuentes()
  }, [cargarDatosFuentes])

  useEffect(() => {
    if (pestana === "estrategias" || pestana === "descubrimiento") void cargarEstrategias()
  }, [pestana, cargarEstrategias])

  useEffect(() => {
    let activo = true
    if (!idEstrategiaSeleccionada) { establecerEjecucionesBusqueda([]); establecerIdEjecucionSeleccionada(""); return }
    listarEjecucionesBusquedaManual(proyecto.project_id, idEstrategiaSeleccionada).then((elementosLocales) => {
      if (!activo) return
      establecerEjecucionesBusqueda(elementosLocales)
      establecerIdEjecucionSeleccionada((actual) => elementosLocales.some((elemento) => elemento.execution_id === actual) ? actual : "")
    }).catch((causa) => {
      if (activo) establecerError(causa instanceof Error ? causa.message : "No se cargaron las ejecuciones manuales.")
    })
    return () => { activo = false }
  }, [proyecto.project_id, idEstrategiaSeleccionada])

// Consultar cada trabajo documental en cola o en ejecución; mantener los trabajos terminados como historial reciente.
  useEffect(() => {
    if (!tieneTrabajosDocumentalesActivos) return
    const temporizador = setInterval(async () => {
      const trabajosActivos = refTrabajosDocumentales.current.filter((trabajo) => trabajo.status === "QUEUED" || trabajo.status === "RUNNING")
      const resueltos = await Promise.all(trabajosActivos.map(async (trabajo) => ({
        idTrabajo: trabajo.job_id,
        result: await obtenerTrabajoDocumento(proyecto.project_id, trabajo.job_id)
          .then((valor) => ({ ok: true as const, value: valor }))
          .catch((causa) => ({ ok: false as const, cause: causa })),
      })))
      const actualizaciones = resueltos.flatMap((elemento) => elemento.result.ok ? [elemento.result.value] : [])
      const completado = actualizaciones.filter((trabajo) => trabajo.status === "SUCCEEDED" || trabajo.status === "FAILED")
      establecerTrabajosDocumentales((actual) => {
        const porId = new Map(actual.map((trabajo) => [trabajo.job_id, trabajo]))
        actualizaciones.forEach((trabajo) => porId.set(trabajo.job_id, trabajo))
        return Array.from(porId.values()).slice(-12)
      })
      const falloConsultaPeriodica = resueltos.find((elemento) => !elemento.result.ok)
      if (falloConsultaPeriodica && !falloConsultaPeriodica.result.ok) {
        if (falloConsultaPeriodica.result.cause instanceof ErrorAPI && falloConsultaPeriodica.result.cause.status === 401) alNoAutorizado()
        else establecerError(`No se pudo actualizar el estado del trabajo ${falloConsultaPeriodica.idTrabajo}: ${falloConsultaPeriodica.result.cause instanceof Error ? falloConsultaPeriodica.result.cause.message : "error de conexión"}`)
      }
      if (completado.some((trabajo) => trabajo.status === "SUCCEEDED")) {
        establecerAviso("Uno o más trabajos documentales terminaron correctamente.")
        void cargarDatosFuentes()
        if (pestana === "manuscritos") void listarManuscritos(proyecto.project_id).then(establecerManuscritos).catch((causa) => establecerError(causa instanceof Error ? causa.message : "No se pudo actualizar la lista de manuscritos."))
        for (const trabajo of completado.filter((elemento) => elemento.status === "SUCCEEDED" && elemento.kind === "GROBID" && elemento.source_id)) {
          void obtenerAnalisisGrobidFuente(proyecto.project_id, trabajo.source_id!).then((resultado) => establecerResultadosGrobid((actual) => ({ ...actual, [trabajo.source_id!]: resultado }))).catch((causa) => establecerError(causa instanceof Error ? causa.message : "El análisis GROBID terminó, pero no se pudo cargar su resultado."))
        }
        for (const trabajo of completado.filter((elemento) => elemento.status === "SUCCEEDED" && elemento.kind === "BIBLIOGRAPHY" && elemento.source_id)) {
          void obtenerAnalisisBibliograficoFuente(proyecto.project_id, trabajo.source_id!).then((resultado) => establecerResultadosBibliografia((actual) => ({ ...actual, [trabajo.source_id!]: resultado }))).catch((causa) => establecerError(causa instanceof Error ? causa.message : "El análisis bibliográfico terminó, pero no se pudo cargar su resultado."))
        }
      }
      const fallido = completado.find((trabajo) => trabajo.status === "FAILED")
      if (fallido) {
        establecerError(`Falló ${fallido.kind}: ${fallido.error_message || fallido.error_code || "error interno"}`)
        if (!completado.some((trabajo) => trabajo.status === "SUCCEEDED")) {
          void cargarDatosFuentes()
        }
      }
    }, 2500)
    return () => clearInterval(temporizador)
  }, [tieneTrabajosDocumentalesActivos, proyecto.project_id, cargarDatosFuentes, alNoAutorizado, pestana])

  useEffect(() => {
    if (pestana !== "manuscritos") return
    let activo = true
    listarManuscritos(proyecto.project_id).then((elementosLocales) => { if (activo) establecerManuscritos(Array.isArray(elementosLocales) ? elementosLocales : []) }).catch((causa) => {
      if (activo) establecerError(causa instanceof Error ? causa.message : "No se pudieron cargar los manuscritos.")
    })
    return () => { activo = false }
  }, [pestana, proyecto.project_id])

  useEffect(() => {
    if (!manuscritoSeleccionado) return
    const ultimo = manuscritos.find((elemento) => elemento.manuscript_id === manuscritoSeleccionado.manuscript_id)
    if (ultimo && ultimo.processing_status !== manuscritoSeleccionado.processing_status) {
      establecerManuscritoSeleccionado((actual) => actual && actual.manuscript_id === ultimo.manuscript_id ? { ...actual, ...ultimo } : actual)
    }
  }, [manuscritos, manuscritoSeleccionado])

  // Carga el estado de Zotero al abrir la pestaña.
  useEffect(() => {
    if (pestana !== "zotero") return
    let activo = true
    establecerCargandoZotero(true)
    establecerErrorConfiguracionZotero(null)
    obtenerEstadoZotero()
      .then((st) => {
        if (!activo) return
        establecerEstadoZotero(st)
        if (st.connected) {
          listarElementosZotero(proyecto.project_id)
            .then((respuestaAuxiliar) => {
              if (activo && Array.isArray(respuestaAuxiliar.items)) {
                establecerElementosZotero(respuestaAuxiliar.items as Array<Record<string, unknown>>)
              }
            })
            .catch((causa) => {
              if (activo) establecerError(causa instanceof Error ? causa.message : "No se pudieron cargar los ítems de Zotero.")
            })
        }
      })
      .catch((causa) => {
        if (!activo) return
        if (causa instanceof ErrorAPI && causa.detail.includes("CONFIG_ERROR")) {
          establecerErrorConfiguracionZotero("El servidor no tiene configuradas las claves OAuth de Zotero (ZOTERO_OAUTH_CLIENT_KEY).")
        } else {
          establecerErrorConfiguracionZotero(causa instanceof Error ? causa.message : "No se pudo consultar el estado de Zotero.")
        }
      })
      .finally(() => {
        if (activo) establecerCargandoZotero(false)
      })
    return () => {
      activo = false
    }
  }, [pestana, proyecto.project_id])

  // Gestiona la carga del archivo de fuente.
  async function manejarCarga(evento: React.FormEvent) {
    evento.preventDefault()
    if (!archivoCarga) return
    const etiquetaLocal = etiquetaCarga.trim() || archivoCarga.name
    establecerSubiendoArchivo(true)
    establecerError(null)
    establecerAviso(null)
    try {
      const paginasDiseno = modoTextoPdf === "LAYOUT"
        ? interpretarSeleccionPaginasFisicas(paginasDisenoPdf, limitePaginasDisenoPdf, "para análisis estructural")
        : undefined
      if (modoTextoPdf === "LAYOUT" && !paginasDiseno?.length) {
        throw new Error("Indica las páginas físicas para el análisis estructural.")
      }
      const respuestaAuxiliar = await cargarFuente(proyecto.project_id, etiquetaLocal, archivoCarga, tokenCsrf, modoTextoPdf, paginasDiseno)
      establecerAviso(`Archivo subido correctamente (${respuestaAuxiliar.verification_status}).`)
      establecerArchivoCarga(null)
      establecerEtiquetaCarga("")
      establecerPaginasDisenoPdf("")
      if (respuestaAuxiliar.job) {
        establecerTrabajosDocumentales((trabajosLocales) => [...trabajosLocales.filter((trabajo) => trabajo.job_id !== respuestaAuxiliar.job!.job_id), respuestaAuxiliar.job!].slice(-12))
        if (
          respuestaAuxiliar.job.kind === "PDF_EXTRACT" &&
          respuestaAuxiliar.job.status === "QUEUED" &&
          modoTextoPdf === "READING_ORDER"
        ) {
          await manejarEjecucionPdfBajoDemanda(respuestaAuxiliar.job)
        }
      }
      void cargarDatosFuentes()
    } catch (causa) {
      establecerError(causa instanceof Error ? causa.message : "Error al subir el documento.")
    } finally {
      establecerSubiendoArchivo(false)
    }
  }

  function agregarTrabajoDocumento(trabajo: TrabajoDocumento) {
    establecerTrabajosDocumentales((actual) => [...actual.filter((elemento) => elemento.job_id !== trabajo.job_id), trabajo].slice(-12))
  }

  async function manejarEjecucionPdfBajoDemanda(trabajo: TrabajoDocumento) {
    if (proyecto.role !== "OWNER" || trabajo.kind !== "PDF_EXTRACT" || trabajo.status !== "QUEUED") return
    establecerEjecucionPdf(trabajo.job_id)
    establecerError(null)
    try {
      const resultado = await ejecutarTrabajoPdfBajoDemanda(proyecto.project_id, trabajo.job_id, tokenCsrf)
      agregarTrabajoDocumento(resultado)
      if (resultado.status === "SUCCEEDED") {
        establecerAviso("El PDF terminó de procesarse en la instancia API.")
        void cargarDatosFuentes()
      } else if (resultado.status === "FAILED") {
        establecerError(resultado.error_message || resultado.error_code || "Falló la extracción PDF.")
      }
    } catch (causa) {
      establecerError(causa instanceof Error ? causa.message : "No se pudo ejecutar la extracción PDF.")
    } finally {
      establecerEjecucionPdf(null)
    }
  }

  function tienePdfDescargado(fuente: DocumentoFuente): boolean {
    return Boolean(fuente.has_original_pdf || (fuente.kind === "UPLOAD" && /\.pdf$/i.test(fuente.original_filename || "")))
  }

  async function manejarReintentoExtraccion(
    fuente: DocumentoFuente,
    modo: "READING_ORDER" | "LAYOUT" = "READING_ORDER",
    paginasLayout?: string,
  ) {
    if (proyecto.role !== "OWNER" || reintentandoExtraccionId) return
    establecerReintentandoExtraccionId(fuente.source_id)
    establecerError(null)
    establecerAviso(null)
    try {
      const respuesta = await reintentarExtraccionFuente(proyecto.project_id, fuente.source_id, tokenCsrf, {
        pdf_text_mode: modo,
        ...(paginasLayout ? { pdf_layout_pages: paginasLayout } : {}),
      })
      establecerFuentes((actual) => actual.map((item) => (item.source_id === fuente.source_id ? { ...item, ...respuesta } : item)))
      if (respuesta.job) {
        agregarTrabajoDocumento(respuesta.job)
        if (respuesta.job.kind === "PDF_EXTRACT" && respuesta.job.status === "QUEUED" && modo === "READING_ORDER") {
          await manejarEjecucionPdfBajoDemanda(respuesta.job)
          return
        }
      }
      establecerAviso(`Extracción reencolada en modo ${modo}.`)
      void cargarDatosFuentes()
    } catch (causa) {
      establecerError(causa instanceof Error ? causa.message : "No se pudo reintentar la extracción de la fuente.")
    } finally {
      establecerReintentandoExtraccionId(null)
    }
  }

  async function manejarTrabajoFuente(fuente: DocumentoFuente, clase: "OCR" | "GROBID" | "BIBLIOGRAPHY" | "DOI_CHECK" | "INDEX") {
    if (proyecto.role !== "OWNER") return
    establecerError(null); establecerAviso(null)
    try {
      const paginasOcr = clase === "OCR"
        ? interpretarSeleccionPaginasFisicas(seleccionesPaginasOcr[fuente.source_id] || "", fuente.ocr_page_limit, "para OCR")
        : undefined
      const trabajo = clase === "INDEX"
        ? await indexarPasajesFuente(proyecto.project_id, fuente.source_id, tokenCsrf)
        : await encolarTrabajoFuente(proyecto.project_id, fuente.source_id, clase, tokenCsrf, paginasOcr)
      agregarTrabajoDocumento(trabajo)
      if (clase === "BIBLIOGRAPHY" && trabajo.status === "QUEUED") {
        establecerEjecucionBibliografia(trabajo.job_id)
        try {
          const resultado = await ejecutarTrabajoBibliografiaBajoDemanda(proyecto.project_id, trabajo.job_id, tokenCsrf)
          agregarTrabajoDocumento(resultado)
          if (resultado.status === "SUCCEEDED") {
            establecerAviso("El análisis bibliográfico local terminó.")
            await manejarVistaBibliografia(fuente.source_id)
          } else if (resultado.status === "FAILED") {
            establecerError(resultado.error_message || resultado.error_code || "Falló el análisis bibliográfico local.")
          }
        } finally {
          establecerEjecucionBibliografia(null)
        }
        return
      }
      establecerAviso(`${clase} agregado a la cola documental.`)
    } catch (causa) {
      establecerError(causa instanceof Error ? causa.message : `No se pudo encolar ${clase}.`)
    }
  }

  async function manejarResultadoDoi(idFuente: string) {
    try {
      const resultado = await obtenerVerificacionDOIFuente(proyecto.project_id, idFuente)
      establecerResultadosDoi((actual) => ({ ...actual, [idFuente]: resultado }))
    } catch (causa) { establecerError(causa instanceof Error ? causa.message : "No se pudo cargar el resultado de DOI.") }
  }

  async function manejarVistaGrobid(idFuente: string) {
    establecerError(null)
    try { const resultado = await obtenerAnalisisGrobidFuente(proyecto.project_id, idFuente); establecerResultadosGrobid((actual) => ({ ...actual, [idFuente]: resultado })) }
    catch (causa) { establecerError(causa instanceof Error ? causa.message : "No se pudo cargar el resultado GROBID.") }
  }

  async function manejarVistaBibliografia(idFuente: string) {
    establecerError(null)
    try { const resultado = await obtenerAnalisisBibliograficoFuente(proyecto.project_id, idFuente); establecerResultadosBibliografia((actual) => ({ ...actual, [idFuente]: resultado })) }
    catch (causa) { establecerError(causa instanceof Error ? causa.message : "No se pudo cargar el análisis bibliográfico.") }
  }

  async function manejarCargaManuscrito(evento: React.FormEvent<HTMLFormElement>) {
    evento.preventDefault()
    if (proyecto.role !== "OWNER" || !archivoManuscrito || subiendoManuscrito) return
    establecerSubiendoManuscrito(true); establecerError(null); establecerAviso(null)
    try {
      const resultado = await cargarManuscrito(proyecto.project_id, etiquetaManuscrito.trim() || archivoManuscrito.name, archivoManuscrito, tokenCsrf)
      establecerArchivoManuscrito(null); establecerEtiquetaManuscrito("")
      if (resultado.job) agregarTrabajoDocumento(resultado.job)
      establecerAviso(`Borrador DOCX recibido; estado de conversión: ${resultado.processing_status}.`)
      establecerManuscritos(await listarManuscritos(proyecto.project_id))
    } catch (causa) { establecerError(causa instanceof Error ? causa.message : "No se pudo cargar el borrador DOCX.") }
    finally { establecerSubiendoManuscrito(false) }
  }

  async function abrirManuscrito(elemento: DocumentoManuscrito) {
    establecerManuscritoSeleccionado(elemento)
    if (elemento.processing_status !== "READY") return
    try { establecerManuscritoSeleccionado(await obtenerManuscrito(proyecto.project_id, elemento.manuscript_id)) }
    catch (causa) { establecerError(causa instanceof Error ? causa.message : "No se pudo abrir el texto convertido.") }
  }

  // Handle view excerpts / segments (split viewer: real PDF + evidence)
  async function manejarVistaExtractos(fuente: DocumentoFuente, numeroPagina?: number) {
    const paginaInicial = numeroPagina ?? primeraPaginaConTexto(fuente)
    const cambioFuente = refVisorExtractosFuenteId.current !== fuente.source_id
    establecerFuenteVisualizada(fuente)
    establecerEntradaPaginaFuente(String(paginaInicial))
    establecerPaginaFuenteActual(paginaInicial)
    establecerCargandoExtractos(true)
    establecerExtractos([])
    establecerSegmentos([])
    establecerTotalSegmentos(0)

    if (cambioFuente) {
      const secuenciaPdf = ++refSecuenciaVisorPdf.current
      refVisorExtractosFuenteId.current = fuente.source_id
      if (refVisorExtractosPdfUrl.current) {
        URL.revokeObjectURL(refVisorExtractosPdfUrl.current)
      }
      establecerVisorExtractosPdfUrl(null)
      establecerVisorExtractosPdfError(null)
      if (tienePdfDescargado(fuente)) {
        establecerVisorExtractosPdfCargando(true)
        void fetch(urlPdfOriginal(proyecto.project_id, fuente.source_id), { credentials: "include" })
          .then(async (respuesta) => {
            if (!respuesta.ok) {
              throw new Error(`No se pudo cargar el PDF (HTTP ${respuesta.status})`)
            }
            const blob = await respuesta.blob()
            const urlLocal = URL.createObjectURL(blob)
            if (secuenciaPdf !== refSecuenciaVisorPdf.current) {
              URL.revokeObjectURL(urlLocal)
              return
            }
            establecerVisorExtractosPdfUrl(urlLocal)
          })
          .catch((errorPdf) => {
            if (secuenciaPdf !== refSecuenciaVisorPdf.current) return
            establecerVisorExtractosPdfError(
              errorPdf instanceof Error ? errorPdf.message : "No se pudo cargar la vista previa del PDF original.",
            )
          })
          .finally(() => {
            if (secuenciaPdf === refSecuenciaVisorPdf.current) {
              establecerVisorExtractosPdfCargando(false)
            }
          })
      } else {
        establecerVisorExtractosPdfCargando(false)
      }
    }

    try {
      const [resultadoExtractos, resultadoSegmentos] = await Promise.allSettled([
        listarExtractosFuente(proyecto.project_id, fuente.source_id, paginaInicial, 50),
        listarSegmentosFuente(proyecto.project_id, fuente.source_id, 0, 50),
      ])
      if (resultadoExtractos.status === "fulfilled") establecerExtractos(resultadoExtractos.value.excerpts)
      if (resultadoSegmentos.status === "fulfilled") {
        establecerSegmentos(resultadoSegmentos.value.segments)
        establecerTotalSegmentos(resultadoSegmentos.value.total)
      }
      if (resultadoExtractos.status === "rejected" || resultadoSegmentos.status === "rejected") {
        const solicitudFallida = resultadoExtractos.status === "rejected" ? resultadoExtractos.reason : resultadoSegmentos.status === "rejected" ? resultadoSegmentos.reason : null
        establecerError(solicitudFallida instanceof Error ? solicitudFallida.message : "No se pudieron cargar todos los extractos y segmentos.")
      }
    } catch (causa) {
      establecerError(causa instanceof Error ? causa.message : "No se pudieron cargar los extractos.")
    } finally {
      establecerCargandoExtractos(false)
    }
  }

  async function manejarCargaMasSegmentos() {
    if (!fuenteVisualizada || segmentosLocales.length >= totalSegmentos || cargandoMasSegmentos) return
    establecerCargandoMasSegmentos(true)
    try {
      const resultado = await listarSegmentosFuente(proyecto.project_id, fuenteVisualizada.source_id, segmentosLocales.length, 50)
      establecerSegmentos((actual) => [...actual, ...resultado.segments])
      establecerTotalSegmentos(resultado.total)
    } catch (causa) {
      establecerError(causa instanceof Error ? causa.message : "No se pudieron cargar más segmentos.")
    } finally {
      establecerCargandoMasSegmentos(false)
    }
  }

// Alternar la selección para buscar pasajes.
  function alternarSeleccionFuente(idFuente: string) {
    establecerIdsFuentesSeleccionadas((anteriorLocal) => {
      const siguiente = new Set(anteriorLocal)
      if (siguiente.has(idFuente)) siguiente.delete(idFuente)
      else siguiente.add(idFuente)
      return siguiente
    })
  }

  // Handle Discovery search
  async function manejarBusquedaDescubrimiento(evento: React.FormEvent) {
    evento.preventDefault()
    if (!consultaDescubrimiento.trim()) return
    establecerBuscandoDescubrimiento(true)
    establecerError(null)
    establecerResultadosDescubrimiento([])
    try {
      if (proveedorDescubrimiento === "SEMANTIC") {
        const respuestaAuxiliar = await buscarEnSemanticScholar(proyecto.project_id, consultaDescubrimiento.trim(), 10)
        establecerResultadosDescubrimiento(Array.isArray(respuestaAuxiliar?.results) ? respuestaAuxiliar.results : [])
      } else if (proveedorDescubrimiento === "PERU") {
        const respuestaAuxiliar = await buscarDescubrimientoPeru(proyecto.project_id, consultaDescubrimiento.trim(), 10)
        establecerResultadosDescubrimiento(Array.isArray(respuestaAuxiliar?.results) ? respuestaAuxiliar.results : [])
      }
    } catch (causa) {
      establecerError(causa instanceof Error ? causa.message : "Error al buscar en el repositorio académico.")
    } finally {
      establecerBuscandoDescubrimiento(false)
    }
  }

  function iniciarRevisionEstrategia(estrategiaLocal: EstrategiaBusqueda) {
    establecerEditandoEstrategia(estrategiaLocal)
    establecerFormularioEstrategia({
      provider: estrategiaLocal.provider, title: estrategiaLocal.title, topic: estrategiaLocal.topic,
      query_text: estrategiaLocal.query_text, search_equation: estrategiaLocal.search_equation,
      concepts: estrategiaLocal.concepts.join(", "), filters: JSON.stringify(estrategiaLocal.filters, null, 2), search_url: estrategiaLocal.search_url,
    })
  }

  function reiniciarFormularioEstrategia() {
    establecerEditandoEstrategia(null)
    establecerFormularioEstrategia({ provider: "OPEN_WEB", title: "", topic: "", query_text: "", search_equation: "", concepts: "", filters: "{}", search_url: "" })
  }

  async function manejarGuardadoEstrategia(evento: React.FormEvent<HTMLFormElement>) {
    evento.preventDefault()
    if (proyecto.role !== "OWNER" || guardandoEstrategia) return
    establecerGuardandoEstrategia(true); establecerError(null); establecerAviso(null)
    try {
      const filtros = JSON.parse(formularioEstrategia.filters) as Record<string, unknown>
      const cargaUtil = {
        provider: formularioEstrategia.provider, title: formularioEstrategia.title.trim(), topic: formularioEstrategia.topic.trim(),
        query_text: formularioEstrategia.query_text.trim(), search_equation: formularioEstrategia.search_equation.trim(),
        concepts: formularioEstrategia.concepts.split(",").map((elemento) => elemento.trim()).filter(Boolean), filters: filtros,
        search_url: formularioEstrategia.search_url.trim(),
      }
      if (editandoEstrategia) {
        await revisarEstrategiaBusqueda(proyecto.project_id, editandoEstrategia.strategy_id, editandoEstrategia.version_no, cargaUtil, tokenCsrf)
        establecerAviso("Nueva versión de la estrategia guardada. Las versiones anteriores se conservan.")
      } else {
        await crearEstrategiaBusqueda(proyecto.project_id, { ...cargaUtil, idempotency_key: crypto.randomUUID() }, tokenCsrf)
        establecerAviso("Estrategia de búsqueda guardada.")
      }
      reiniciarFormularioEstrategia()
      await cargarEstrategias()
    } catch (causa) {
      establecerError(causa instanceof Error ? causa.message : "No se pudo guardar la estrategia. Revisa el JSON de filtros y los campos.")
    } finally { establecerGuardandoEstrategia(false) }
  }

  async function manejarRegistroEjecucion(evento: React.FormEvent<HTMLFormElement>) {
    evento.preventDefault()
    if (!idEstrategiaSeleccionada || proyecto.role !== "OWNER" || guardandoEjecucion) return
    const conteoBruto = formularioEjecucion.reported_result_count.trim()
    const conteo = conteoBruto ? Number(conteoBruto) : null
    if (conteo !== null && (!Number.isInteger(conteo) || conteo < 0 || conteo > 1_000_000)) {
      establecerError("El número de resultados debe ser un entero entre 0 y 1 000 000.")
      return
    }
    establecerGuardandoEjecucion(true); establecerError(null); establecerAviso(null)
    try {
      const fila = await registrarEjecucionBusquedaManual(proyecto.project_id, idEstrategiaSeleccionada, {
        execution_date: formularioEjecucion.execution_date, reported_result_count: conteo, notes: formularioEjecucion.notes.trim(),
      }, tokenCsrf)
      establecerEjecucionesBusqueda((actual) => [fila, ...actual])
      establecerIdEjecucionSeleccionada(fila.execution_id)
      establecerFormularioEjecucion((actual) => ({ ...actual, reported_result_count: "", notes: "" }))
      establecerAviso("Ejecución registrada como declaración manual del usuario; el sistema no verifica que la búsqueda se haya realizado.")
    } catch (causa) {
      establecerError(causa instanceof Error ? causa.message : "No se pudo registrar la ejecución manual.")
    } finally { establecerGuardandoEjecucion(false) }
  }

  // Gestiona la incorporación al proyecto de un candidato encontrado.
  async function manejarSeleccionCandidato(candidatoLocal: CandidatoDescubrimiento) {
    if (proyecto.role !== "OWNER") return
    const estrategiaLocal = estrategiasBusqueda.find((elemento) => elemento.strategy_id === idEstrategiaSeleccionada)
    if (idEjecucionSeleccionada && estrategiaLocal && estrategiaLocal.provider !== candidatoLocal.provider) {
      establecerError(`La ejecución seleccionada corresponde a ${estrategiaLocal.provider}, pero el candidato proviene de ${candidatoLocal.provider}. Elige una estrategia compatible o quita la asociación.`)
      return
    }
    establecerIdCandidatoImportando(candidatoLocal.provider_record_id)
    establecerError(null)
    try {
      const resultado = await seleccionarCandidatoDescubrimiento(proyecto.project_id, { ...candidatoLocal, ...(idEjecucionSeleccionada ? { search_execution_id: idEjecucionSeleccionada } : {}) }, tokenCsrf)
      establecerAviso(`"${candidatoLocal.title}" importada a las fuentes del proyecto.`)
      const resultadoCandidato = resultado as { source_id?: unknown; possible_duplicates?: unknown }
      if (typeof resultadoCandidato.source_id === "string" && Array.isArray(resultadoCandidato.possible_duplicates)) {
        establecerRevisionDuplicados({ idFuente: resultadoCandidato.source_id, tituloFuente: candidatoLocal.title, candidatos: resultadoCandidato.possible_duplicates as CandidatoDuplicado[] })
        establecerColaRevisionDuplicados([])
        establecerDecisionesDuplicadosCompletadas([])
      }
      void cargarDatosFuentes()
    } catch (causa) {
      establecerError(causa instanceof Error ? causa.message : "Error al importar la fuente seleccionada.")
    } finally {
      establecerIdCandidatoImportando(null)
    }
  }

  async function manejarDecisionDuplicado(candidato: CandidatoDuplicado, decisionLocal: "MARK_DUPLICATE" | "KEEP_SEPARATE" | "SET_PRIMARY", primarySourceId?: string) {
    if (!revisionDuplicados || proyecto.role !== "OWNER") return
    establecerError(null)
    try {
      await decidirDuplicadoFuente(proyecto.project_id, {
        source_id: revisionDuplicados.idFuente, other_source_id: candidato.source_id, decision: decisionLocal,
        ...(primarySourceId ? { primary_source_id: primarySourceId } : {}),
        note: "Decisión manual del tesista desde la biblioteca", idempotency_key: crypto.randomUUID(),
      }, tokenCsrf)
      establecerDecisionesDuplicadosCompletadas((actual) => [...actual, candidato.source_id])
      establecerAviso("Decisión de duplicado registrada. No se fusionaron ni eliminaron fuentes.")
    } catch (causa) { establecerError(causa instanceof Error ? causa.message : "No se pudo registrar la decisión sobre duplicados.") }
  }

  // Handle bibliographic file import (Scopus / WoS)
  async function manejarImportacionArchivoBibliografico(evento: React.FormEvent) {
    evento.preventDefault()
    if (proyecto.role !== "OWNER") return
    if (!archivoBib) return
    const estrategiaLocal = estrategiasBusqueda.find((elemento) => elemento.strategy_id === idEstrategiaSeleccionada)
    const proveedorEsperado = proveedorBib === "WOS" ? "WEB_OF_SCIENCE" : proveedorBib
    if (idEjecucionSeleccionada && estrategiaLocal && estrategiaLocal.provider !== proveedorEsperado) {
      establecerError(`La ejecución seleccionada pertenece a ${estrategiaLocal.provider}, no a ${proveedorBib}. Elige una estrategia compatible o quita la asociación.`)
      return
    }
    establecerImportandoBib(true)
    establecerError(null)
    try {
      const respuestaAuxiliar = await importarArchivoBibliografico(proyecto.project_id, proveedorBib, archivoBib, tokenCsrf, idEjecucionSeleccionada)
      const creado = Number(respuestaAuxiliar.records_created ?? 0)
      const yaPresente = Number(respuestaAuxiliar.records_already_imported ?? 0)
      const cantidadPosiblesDuplicados = Number(respuestaAuxiliar.records_with_possible_duplicates ?? 0)
      establecerAviso(`Importación de ${proveedorBib}: ${creado} registros nuevos, ${yaPresente} ya existentes y ${cantidadPosiblesDuplicados} con posibles coincidencias.`)
      const filas = Array.isArray(respuestaAuxiliar.results) ? respuestaAuxiliar.results as Array<{ source_id?: unknown; title?: unknown; possible_duplicates?: unknown }> : []
      const revisiones = filas.flatMap((fila) => typeof fila.source_id === "string" && Array.isArray(fila.possible_duplicates) && fila.possible_duplicates.length > 0
        ? [{ idFuente: fila.source_id, tituloFuente: typeof fila.title === "string" ? fila.title : "Fuente importada", candidatos: fila.possible_duplicates as CandidatoDuplicado[] }]
        : [])
      establecerRevisionDuplicados(revisiones[0] ?? null)
      establecerColaRevisionDuplicados(revisiones.slice(1))
      establecerDecisionesDuplicadosCompletadas([])
      if (revisiones.length > 0) {
        establecerPestana("descubrimiento")
      }
      establecerArchivoBib(null)
      void cargarDatosFuentes()
    } catch (causa) {
      establecerError(causa instanceof Error ? causa.message : "Error al importar el archivo bibliográfico.")
    } finally {
      establecerImportandoBib(false)
    }
  }

  // Disconnect Zotero
  async function manejarDesconexionZotero() {
    establecerCargandoZotero(true)
    establecerError(null)
    try {
      await desconectarZotero(tokenCsrf)
      establecerEstadoZotero(null)
      establecerAviso("Cuenta de Zotero desconectada.")
    } catch (causa) {
      establecerError(causa instanceof Error ? causa.message : "Error al desconectar Zotero.")
    } finally {
      establecerCargandoZotero(false)
    }
  }

  const fuenteInspector = useMemo(() => {
    if (inspectorCerrado) return null
    return fuentes.find((f) => f.source_id === fuenteInspectorId) ?? fuentes[0] ?? null
  }, [fuentes, fuenteInspectorId, inspectorCerrado])

  return (
    <div className="editorial-workspace">
      <main className="editorial-scroll">
        <div className="editorial-container biblioteca-editorial-container">
          <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: "12px", flexWrap: "wrap" }}>
            <div>
              <h1 className="editorial-page-title">Biblioteca científica</h1>
              <p className="editorial-page-sub">
                {proyecto.role === "ADVISOR"
                  ? "Consulta las fuentes científicas del proyecto, sus metadatos de portada y los extractos verificados para sustentar el manuscrito."
                  : "Busca en 9 bases académicas abiertas, sube tus propios PDFs, sincroniza Zotero y verifica extractos antes de citar."}
              </p>
            </div>
            <span className="ed-badge ok">
              {fuentes.length} {fuentes.length === 1 ? "fuente registrada" : "fuentes registradas"}
            </span>
          </div>

          {errorLocal && <div className="capitulo-alerta" role="alert">{errorLocal}</div>}
          {aviso && <div className="capitulo-aviso" role="status">{aviso}</div>}

{/* Indicador del estado del trabajo activo */}
          {trabajosDocumentales.length > 0 && <section className="documento-trabajos-panel">
            <strong>Actividad documental reciente</strong>
            {trabajosDocumentales.slice().reverse().map((trabajo) => <article key={trabajo.job_id} className="documento-trabajo-fila">
              <div><b>{trabajo.kind}</b><small>{trabajo.status} · intento {trabajo.attempts}/3 · {new Date(trabajo.created_at).toLocaleString()}</small>
                {trabajo.progress?.stage && <small>
                  {trabajo.progress.engine || trabajo.kind} · {etiquetaEtapaProgreso(trabajo.progress.stage)}
                  {typeof trabajo.progress.requested_count === "number" && trabajo.progress.requested_count > 0 ? ` · páginas ${trabajo.progress.completed_count || 0}/${trabajo.progress.requested_count}` : ""}
                  {trabajo.progress.current_page ? ` · página física ${trabajo.progress.current_page}` : ""}
                  {typeof trabajo.progress.structure_total_count === "number" ? ` · estructura ${trabajo.progress.structure_completed_count || 0}/${trabajo.progress.structure_total_count}` : ""}
                  {(["COMPLETED", "PARTIAL"].includes(trabajo.progress.stage || "") && typeof trabajo.progress.table_count === "number") ? ` · ${trabajo.progress.table_count} tablas detectadas` : ""}
                  {trabajo.progress.failed_pages?.length ? ` · páginas fallidas: ${trabajo.progress.failed_pages.join(", ")}` : ""}
                </small>}
                {trabajo.progress?.requires_visual_review && <small>Revisa las tablas y el orden contra el PDF original; la extracción estructural no confirma su interpretación.</small>}
                {trabajo.kind === "PDF_EXTRACT" && trabajo.progress?.structure_mode === "TEXT_ONLY" && <small>Este modo conserva texto por página; no reconstruye tablas ni garantiza el orden de columnas.</small>}
                {trabajo.status === "FAILED" && <small className="trabajo-error">{trabajo.error_message || trabajo.error_code || "Error de procesamiento"}</small>}
                {trabajo.status === "SUCCEEDED" && trabajo.kind === "DOI_CHECK" && trabajo.source_id && <button className="texto-enlace" type="button" onClick={() => void manejarResultadoDoi(trabajo.source_id!)}>Ver resultado DOI</button>}
                {proyecto.role === "OWNER" && trabajo.kind === "PDF_EXTRACT" && trabajo.status === "QUEUED" && <button className="boton boton-secundario" type="button" disabled={ejecutandoPdf !== null} onClick={() => void manejarEjecucionPdfBajoDemanda(trabajo)}>                {ejecutandoPdf === trabajo.job_id ? <IndicadorCarga>Procesando PDF…</IndicadorCarga> : "Procesar PDF ahora"}</button>}
              </div>
              <span className={`estado ${trabajo.status === "SUCCEEDED" ? "estado-exito" : trabajo.status === "FAILED" ? "estado-advertencia" : "estado-informacion"}`}>{trabajo.status}</span>
            </article>)}
          </section>}

          {/* 4 pestañas principales limpias en 1 sola fila (estilo Elicit + SciSpace) */}
          <nav ref={refPestanas} className="recorrido-navegacion-pestanas" aria-label="Secciones de la biblioteca">
            {proyecto.role === "OWNER" && (
              <button
                className={`recorrido-navegacion-pestana ${pestana === "descubrimiento" || pestana === "estrategias" ? "activo" : ""}`}
                onClick={() => establecerPestana("descubrimiento")}
                type="button"
              >
                Búsqueda abierta (9 APIs)
              </button>
            )}
            <button
              className={`recorrido-navegacion-pestana ${pestana === "fuentes" || pestana === "pasajes" || pestana === "manuscritos" ? "activo" : ""}`}
              onClick={() => establecerPestana("fuentes")}
              type="button"
            >
              Mi biblioteca ({fuentes.length})
            </button>
            {proyecto.role === "OWNER" && (
              <button
                className={`recorrido-navegacion-pestana ${pestana === "subir" ? "activo" : ""}`}
                onClick={() => establecerPestana("subir")}
                type="button"
              >
                Subir PDF
              </button>
            )}
            {proyecto.role === "OWNER" && (
              <button
                className={`recorrido-navegacion-pestana ${pestana === "zotero" ? "activo" : ""}`}
                onClick={() => establecerPestana("zotero")}
                type="button"
              >
                Zotero
              </button>
            )}
          </nav>

          {/* Sub-barra limpia dentro de Mi biblioteca */}
          {(pestana === "fuentes" || pestana === "pasajes" || pestana === "manuscritos") && (
            <div key={pestana} className="pestana-contenido" style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "8px", flexWrap: "wrap", margin: "12px 0 16px" }}>
              <div style={{ display: "flex", gap: "6px", flexWrap: "wrap" }}>
                <button
                  type="button"
                  className={`ed-badge ${pestana === "fuentes" ? "accent" : ""}`}
                  style={{ cursor: "pointer" }}
                  onClick={() => establecerPestana("fuentes")}
                >
                  Fuentes ({fuentes.length})
                </button>
                <button
                  type="button"
                  className={`ed-badge ${pestana === "pasajes" ? "accent" : ""}`}
                  style={{ cursor: "pointer" }}
                  onClick={() => establecerPestana("pasajes")}
                >
                  Consulta de pasajes {idsFuentesSeleccionadas.size > 0 ? `(${idsFuentesSeleccionadas.size} selec.)` : ""}
                </button>
                <button
                  type="button"
                  className={`ed-badge ${pestana === "manuscritos" ? "accent" : ""}`}
                  style={{ cursor: "pointer" }}
                  onClick={() => establecerPestana("manuscritos")}
                >
                  Manuscritos ({manuscritos.length})
                </button>
              </div>
              {proyecto.role === "OWNER" && (
                <button type="button" className="boton boton-principal" onClick={() => establecerPestana("subir")}>
                  + Subir archivo
                </button>
              )}
            </div>
          )}

          {/* Sub-barra limpia dentro de Búsqueda abierta */}
          {(pestana === "descubrimiento" || pestana === "estrategias") && (
            <div key={pestana} className="pestana-contenido" style={{ display: "flex", gap: "6px", flexWrap: "wrap", margin: "2px 0 4px" }}>
              <button
                type="button"
                className={`ed-badge ${pestana === "descubrimiento" ? "accent" : ""}`}
                style={{ cursor: "pointer" }}
                onClick={() => establecerPestana("descubrimiento")}
              >
                Buscador unificado (9 APIs)
              </button>
              <button
                type="button"
                className={`ed-badge ${pestana === "estrategias" ? "accent" : ""}`}
                style={{ cursor: "pointer" }}
                onClick={() => establecerPestana("estrategias")}
              >
                Estrategias de búsqueda
              </button>
            </div>
          )}

          {/* TAB SUBIR PDF */}
          {pestana === "subir" && proyecto.role === "OWNER" && (
            <form className="biblioteca-carga-caja pestana-contenido" onSubmit={(evento) => void manejarCarga(evento)}>
              <span className="sobretitulo azul">SUBIR DOCUMENTO A LA BIBLIOTECA</span>
              <h3 style={{ margin: "8px 0 4px", fontSize: "15px" }}>
                Cargar archivo de investigación (.PDF, .DOCX, .PPTX, .XLSX)
              </h3>
              <p style={{ margin: "0 0 14px", color: "var(--ed-muted)", fontSize: "12px" }}>
                Hasta 100 MiB y 1,000 páginas por PDF. Los digitales usan texto nativo; el OCR de escaneos se limita por solicitud y permite elegir páginas. Revisa el texto frente al original.
              </p>
              <div style={{ display: "flex", gap: "10px", justifyContent: "center", flexWrap: "wrap", alignItems: "center" }}>
                <input
                  type="text"
                  placeholder="Etiqueta o título descriptivo (opcional)"
                  value={etiquetaCarga}
                  onChange={(evento) => establecerEtiquetaCarga(evento.target.value)}
                  style={{ height: "36px", padding: "0 10px", border: "1px solid var(--linea)", borderRadius: "6px", width: "260px", fontSize: "12px" }}
                />
                <input
                  type="file"
                  accept=".pdf,.docx,.pptx,.xlsx"
                  onChange={(evento) => establecerArchivoCarga(evento.target.files?.[0] ?? null)}
                  style={{ fontSize: "12px" }}
                  disabled={subiendoArchivo}
                />
                {archivoCarga?.name.toLowerCase().endsWith(".pdf") && <fieldset className="pdf-texto-modo">
                  <legend>Extracción del PDF</legend>
                  <label>
                    <input type="radio" name="pdf-text-mode" checked={modoTextoPdf === "READING_ORDER"} onChange={() => establecerModoTextoPdf("READING_ORDER")} disabled={subiendoArchivo} />
                    Rápida: texto corrido del PDF completo
                  </label>
                  <label>
                    <input type="radio" name="pdf-text-mode" checked={modoTextoPdf === "LAYOUT"} onChange={() => establecerModoTextoPdf("LAYOUT")} disabled={subiendoArchivo} />
                    Estructura avanzada: tablas y columnas con Docling CPU
                  </label>
                  <small>La rápida procesa todo el texto digital sin OCR, pero no reconstruye tablas ni garantiza el orden de columnas. La avanzada analiza solo las páginas elegidas, tarda más y requiere cotejar tablas y lectura frente al PDF.</small>
                </fieldset>}
                {archivoCarga?.name.toLowerCase().endsWith(".pdf") && modoTextoPdf === "LAYOUT" && <label className="pdf-diseno-seleccion">
                  Páginas físicas para análisis estructural · máximo {limitePaginasDisenoPdf}
                  <input
                    value={paginasDisenoPdf}
                    onChange={(evento) => establecerPaginasDisenoPdf(evento.target.value)}
                    placeholder="Ej.: 34, 52-53, 88"
                    aria-label="Páginas físicas para extracción estructural"
                    disabled={subiendoArchivo}
                  />
                </label>}
                <button className="boton boton-principal" type="submit" disabled={!archivoCarga || subiendoArchivo}>
                  {subiendoArchivo ? <IndicadorCarga>Subiendo…</IndicadorCarga> : "Subir y procesar"}
                </button>
              </div>
            </form>
          )}

          {/* TAB 1: SOURCES — Tabla matriz estilo Elicit */}
          {pestana === "fuentes" && (
            <div className="pestana-contenido">
              {cargando ? (
                <div className="ed-config-inline"><IndicadorCarga>Cargando biblioteca de fuentes…</IndicadorCarga></div>
              ) : fuentes.length === 0 ? (
                <div className="ed-config-inline">
                  No hay fuentes registradas en este proyecto. Puedes subir un documento o buscar en el catálogo académico.
                </div>
              ) : (
                <div className="elicit-table-wrap">
                  <table className="elicit-table">
                    <thead>
                      <tr>
                        <th style={{ width: "32px" }} aria-label="Seleccionar" />
                        <th style={{ width: "44%" }}>Fuente</th>
                        <th>Año</th>
                        <th>Páginas</th>
                        <th>Estado</th>
                        <th style={{ textAlign: "right" }}>Evidencia</th>
                      </tr>
                    </thead>
                    <tbody>
                      {fuentes.map((origenLocal) => {
                        const estaSeleccionado = idsFuentesSeleccionadas.has(origenLocal.source_id)
                        const esActiva = fuenteInspector?.source_id === origenLocal.source_id
                        const esVerificada = origenLocal.verification_status === "TEXT_CHECKED"
                        const estadoTexto = esVerificada
                          ? `Verificada · ${origenLocal.excerpt_count} ext.`
                          : origenLocal.verification_status === "OCR_REQUIRED"
                            ? "Requiere OCR"
                            : origenLocal.verification_status === "PENDING_EXTRACTION"
                              ? "Pendiente"
                              : origenLocal.verification_status === "METADATA_CHECKED"
                                ? "Metadatos"
                                : "Sin verificar"
                        return (
                          <tr
                            key={origenLocal.source_id}
                            className={esActiva ? "seleccionada" : ""}
                            onClick={() => {
                              establecerFuenteInspectorId(origenLocal.source_id)
                              establecerInspectorCerrado(false)
                            }}
                          >
                            <td onClick={(e) => e.stopPropagation()}>
                              <input
                                type="checkbox"
                                checked={estaSeleccionado}
                                onChange={() => alternarSeleccionFuente(origenLocal.source_id)}
                                title="Seleccionar para consulta de pasajes"
                              />
                            </td>
                            <td>
                              <div className="elicit-paper-title">
                                {origenLocal.title || origenLocal.display_label || origenLocal.original_filename || "Documento sin título"}
                              </div>
                              <div className="elicit-paper-meta">
                                {origenLocal.authors?.length ? `${origenLocal.authors.slice(0, 2).join(", ")} · ` : ""}
                                {origenLocal.kind === "UPLOAD" ? "PDF cargado" : origenLocal.record_provider || "Externo"}
                              </div>
                            </td>
                            <td style={{ whiteSpace: "nowrap" }}>{origenLocal.publication_year ?? "—"}</td>
                            <td style={{ whiteSpace: "nowrap" }}>
                              {origenLocal.physical_page_count !== null ? `${origenLocal.physical_page_count} p.` : "—"}
                            </td>
                            <td>
                              <span className={`ed-badge ${esVerificada ? "ok" : "warn"}`}>
                                {estadoTexto}
                              </span>
                            </td>
                            <td style={{ textAlign: "right" }} onClick={(e) => e.stopPropagation()}>
                              <button
                                type="button"
                                className="ed-btn ed-btn-ghost"
                                onClick={() => void manejarVistaExtractos(origenLocal)}
                              >
                                Ver pasajes
                              </button>
                            </td>
                          </tr>
                        )
                      })}
                    </tbody>
                  </table>
                </div>
              )}
            </div>
          )}

          {/* TAB 2: PASSAGES (NOTEBOOKLM EXPERIENCE) */}
          {pestana === "pasajes" && (
            <div className="pestana-contenido">
              {idsFuentesSeleccionadas.size > 0 && (
                <div style={{ margin: "12px 0", display: "flex", alignItems: "center", gap: "8px", flexWrap: "wrap" }}>
                  <span style={{ fontSize: "11px", fontWeight: 600 }}>Filtrando sobre {idsFuentesSeleccionadas.size} fuente(s) seleccionada(s):</span>
                  <button className="boton boton-secundario" style={{ minHeight: "26px", padding: "0 8px", fontSize: "10px" }} onClick={() => {
                    establecerIdsFuentesSeleccionadas(new Set())
                  }} type="button">
                    Limpiar selección (buscar en todo el proyecto)
                  </button>
                </div>
              )}
              <PanelPasajes
                idProyecto={proyecto.project_id}
                tokenCsrf={tokenCsrf}
                alNoAutorizado={alNoAutorizado}
                puedeVincular={proyecto.role === "OWNER"}
                puedeRevisar={proyecto.role === "ADVISOR"}
                sourceIds={Array.from(idsFuentesSeleccionadas)}
                fuentes={fuentes}
              />
            </div>
          )}

          {/* TAB 3: DISCOVERY (SEMANTIC SCHOLAR, PERU ALICIA, SCOPUS/WOS) */}
          {pestana === "descubrimiento" && proyecto.role === "OWNER" && (
            <div className="biblioteca-busqueda-abierta pestana-contenido">
              {revisionDuplicados && revisionDuplicados.candidatos.length > 0 && <section className="duplicado-revision-panel seccion-tarjeta">
                <div className="duplicado-revision-titulo"><div><span className="sobretitulo azul">REVISIÓN HUMANA REQUERIDA</span><h3>Coincidencias posibles ({revisionDuplicados.candidatos.length})</h3><small>Registro importado: {revisionDuplicados.tituloFuente}{colaRevisionDuplicados.length ? ` · quedan ${colaRevisionDuplicados.length} registros por revisar` : ""}</small></div>
                  <button className="texto-enlace" type="button" onClick={() => {
                    if (colaRevisionDuplicados.length) {
                      establecerRevisionDuplicados(colaRevisionDuplicados[0])
                      establecerColaRevisionDuplicados((actual) => [...actual.slice(1), revisionDuplicados])
                      establecerDecisionesDuplicadosCompletadas([])
                    } else establecerRevisionDuplicados(null)
                  }}>{colaRevisionDuplicados.length ? "Posponer y continuar" : "Cerrar"}</button></div>
                <p>Las coincidencias se calcularon por DOI o título normalizado. Son indicios; no significan que los registros sean duplicados. Ninguna opción elimina ni fusiona fuentes.</p>
                {revisionDuplicados.candidatos.map((candidato) => <article className="duplicado-candidato-fila" key={candidato.source_id}>
                  <div><b>{candidato.title}</b><small>{candidato.provider} · coincidencia por {candidato.match}</small>
                    {decisionesDuplicadosCompletadas.includes(candidato.source_id) && <small className="asesor-asignacion-exito">Decisión registrada.</small>}</div>
                  <div className="duplicado-decision-acciones">
                    <button className="boton boton-secundario" type="button" disabled={decisionesDuplicadosCompletadas.includes(candidato.source_id)} onClick={() => void manejarDecisionDuplicado(candidato, "KEEP_SEPARATE")}>Mantener separados</button>
                    <button className="boton boton-secundario" type="button" disabled={decisionesDuplicadosCompletadas.includes(candidato.source_id)} onClick={() => void manejarDecisionDuplicado(candidato, "MARK_DUPLICATE")}>Marcar duplicado</button>
                    <details><summary>Definir registro principal</summary>
                      <button className="texto-enlace" type="button" disabled={decisionesDuplicadosCompletadas.includes(candidato.source_id)} onClick={() => void manejarDecisionDuplicado(candidato, "SET_PRIMARY", revisionDuplicados.idFuente)}>Conservar este resultado como principal</button>
                      <button className="texto-enlace" type="button" disabled={decisionesDuplicadosCompletadas.includes(candidato.source_id)} onClick={() => void manejarDecisionDuplicado(candidato, "SET_PRIMARY", candidato.source_id)}>Conservar el registro previo como principal</button>
                    </details>
                  </div>
                </article>)}
              </section>}
              <section className="seccion-tarjeta busqueda-ejecucion-vinculador">
                <strong>Vincular resultados a una búsqueda documentada</strong>
                <p>El vínculo conserva la procedencia declarada por el usuario. No certifica que el sistema haya ejecutado una búsqueda en la base externa.</p>
                <label>Estrategia<select value={idEstrategiaSeleccionada} onChange={(evento) => { establecerIdEstrategiaSeleccionada(evento.target.value); establecerIdEjecucionSeleccionada("") }}>
                  <option value="">Sin estrategia seleccionada</option>{estrategiasBusqueda.map((elemento) => <option key={elemento.strategy_id} value={elemento.strategy_id}>{elemento.title} · v{elemento.version_no}</option>)}
                </select></label>
                <label>Ejecución manual (opcional)<select value={idEjecucionSeleccionada} onChange={(evento) => establecerIdEjecucionSeleccionada(evento.target.value)} disabled={!idEstrategiaSeleccionada}>
                  <option value="">Sin ejecución asociada</option>{ejecucionesBusqueda.map((elemento) => <option key={elemento.execution_id} value={elemento.execution_id}>{elemento.execution_date} · {elemento.reported_result_count ?? "conteo no informado"} · declaración manual</option>)}
                </select></label>
              </section>
              <div className="biblioteca-proveedores-descubrimiento" style={{ display: "flex", gap: "8px", marginBottom: "10px", flexWrap: "wrap" }}>
                <button
                  className={`boton ${proveedorDescubrimiento === "UNIFIED" ? "boton-principal" : "boton-secundario"}`}
                  type="button"
                  onClick={() => { establecerProveedorDescubrimiento("UNIFIED"); establecerResultadosDescubrimiento([]) }}
                >
                  Buscador Unificado (9 APIs)
                </button>
                <button
                  className={`boton ${proveedorDescubrimiento === "SEMANTIC" ? "boton-principal" : "boton-secundario"}`}
                  type="button"
                  onClick={() => { establecerProveedorDescubrimiento("SEMANTIC"); establecerResultadosDescubrimiento([]) }}
                >
                  Semantic Scholar
                </button>
                <button
                  className={`boton ${proveedorDescubrimiento === "PERU" ? "boton-principal" : "boton-secundario"}`}
                  type="button"
                  onClick={() => { establecerProveedorDescubrimiento("PERU"); establecerResultadosDescubrimiento([]) }}
                >
                  ALICIA / Descubrimiento de Perú
                </button>
                <button
                  className={`boton ${proveedorDescubrimiento === "SCOPUS_WOS" ? "boton-principal" : "boton-secundario"}`}
                  type="button"
                  onClick={() => { establecerProveedorDescubrimiento("SCOPUS_WOS"); establecerResultadosDescubrimiento([]) }}
                >
                  Scopus / Web of Science (Asistencia)
                </button>
              </div>

              {proveedorDescubrimiento === "UNIFIED" ? (
                <BuscadorFuentesUnificado
                  idProyecto={proyecto.project_id}
                  tokenCsrf={tokenCsrf}
                  idEjecucionSeleccionada={idEjecucionSeleccionada}
                  alAgregarFuente={cargarDatosFuentes}
                />
              ) : proveedorDescubrimiento !== "SCOPUS_WOS" ? (
                <div>
                  <p style={{ margin: "0 0 10px", fontSize: "12px", color: "var(--atenuado)" }}>
                    Busca artículos o tesis y pulsa <strong>Importar a fuentes</strong> en un clic para incorporarlos sin copiar metadatos a mano.
                  </p>
                  <form onSubmit={(evento) => void manejarBusquedaDescubrimiento(evento)} style={{ display: "flex", gap: "10px", marginBottom: "20px" }}>
                    <input
                      type="text"
                      placeholder={`Buscar literatura en ${proveedorDescubrimiento === "SEMANTIC" ? "Semantic Scholar" : "repositorios de Perú (ALICIA)"}…`}
                      value={consultaDescubrimiento}
                      onChange={(evento) => establecerConsultaDescubrimiento(evento.target.value)}
                      style={{ flex: 1, height: "40px", padding: "0 12px", border: "1px solid var(--linea)", borderRadius: "6px", fontSize: "12px" }}
                    />
                    <button className="boton boton-principal" type="submit" disabled={buscandoDescubrimiento || !consultaDescubrimiento.trim()}>
                      {buscandoDescubrimiento ? <IndicadorCarga>Buscando…</IndicadorCarga> : "Buscar"}
                    </button>
                  </form>

                  {resultadosDescubrimiento.map((candidatoLocal) => (
                    <article key={candidatoLocal.provider_record_id} className="descubrimiento-tarjeta">
                      <div style={{ display: "flex", justifyContent: "space-between", alignItems: "flex-start", gap: "12px" }}>
                        <div>
                          <h4 style={{ margin: "0 0 6px", color: "var(--ed-text)", fontSize: "14px" }}>{candidatoLocal.title}</h4>
                          <p style={{ margin: "0 0 8px", fontSize: "11px", color: "var(--atenuado)" }}>
                            {candidatoLocal.authors?.join(", ")} · {candidatoLocal.publication_year || "S/F"} {candidatoLocal.publication_venue ? `· ${candidatoLocal.publication_venue}` : ""}
                          </p>
                          {candidatoLocal.abstract && (
                            <p style={{ margin: "0 0 10px", fontSize: "12px", color: "#3f3f3f", lineHeight: "1.5" }}>
                              {candidatoLocal.abstract.slice(0, 320)}…
                            </p>
                          )}
                          {candidatoLocal.record_url && (
                            <a href={candidatoLocal.record_url} target="_blank" rel="noreferrer" style={{ fontSize: "11px", color: "var(--azul)" }}>
                              Ver registro oficial ↗
                            </a>
                          )}
                        </div>
                        {proyecto.role === "OWNER" && (
                          <button
                            className="boton boton-secundario"
                            type="button"
                            onClick={() => void manejarSeleccionCandidato(candidatoLocal)}
                            disabled={idCandidatoImportando === candidatoLocal.provider_record_id}
                          >
                            {idCandidatoImportando === candidatoLocal.provider_record_id ? <IndicadorCarga>Importando…</IndicadorCarga> : "Importar a fuentes"}
                          </button>
                        )}
                      </div>
                    </article>
                  ))}
                </div>
              ) : (
                <div>
                  <div className="capitulo-informacion">
                    <strong>Acceso y asistencia para Scopus y Web of Science:</strong>
                    <p style={{ margin: "4px 0 0", fontSize: "11px" }}>
                      TesisMCP no declara acceso automático a textos completos bajo suscripción institucional.
                      Formula aquí tu ecuación de búsqueda, ejecútala en el portal oficial y luego importa el archivo
                      de exportación (.RIS, .BIB o .CSV).
                    </p>
                  </div>

                  <div style={{ background: "var(--ed-surface)", padding: "20px", borderRadius: "8px", border: "1px solid var(--ed-border)", marginBottom: "20px" }}>
                    <h3 style={{ margin: "0 0 10px", fontSize: "14px", color: "var(--ed-text)" }}>Enlaces a portales oficiales</h3>
                    <div style={{ display: "flex", gap: "12px", flexWrap: "wrap" }}>
                      <a href="https://www.scopus.com" target="_blank" rel="noreferrer" className="boton boton-secundario">
                        Abrir portal oficial de Scopus ↗
                      </a>
                      <a href="https://www.webofscience.com" target="_blank" rel="noreferrer" className="boton boton-secundario">
                        Abrir portal oficial de Web of Science ↗
                      </a>
                    </div>
                  </div>

                  {proyecto.role === "OWNER" && <form onSubmit={(evento) => void manejarImportacionArchivoBibliografico(evento)} style={{ background: "var(--ed-surface)", padding: "20px", borderRadius: "8px", border: "1px solid var(--ed-border)" }}>
                    <h3 style={{ margin: "0 0 6px", fontSize: "14px", color: "var(--ed-text)" }}>Importar exportación bibliográfica</h3>
                    <p style={{ margin: "0 0 14px", fontSize: "11px", color: "var(--atenuado)" }}>
                      Admite exportaciones .RIS, .BIB, .BIBTEX o .CSV de Scopus y Web of Science (hasta 5 MiB). Los formatos .CIW y .TXT no se importan directamente.
                    </p>
                    <div style={{ display: "flex", gap: "12px", alignItems: "center", flexWrap: "wrap" }}>
                      <select
                        value={proveedorBib}
                        onChange={(evento) => establecerProveedorBib(evento.target.value as "SCOPUS" | "WOS" | "OTHER")}
                        style={{ height: "36px", padding: "0 10px", border: "1px solid var(--linea)", borderRadius: "6px", fontSize: "12px" }}
                      >
                        <option value="SCOPUS">Scopus (.ris, .bib, .csv)</option>
                        <option value="WOS">Web of Science (.ris, .bib, .bibtex, .csv)</option>
                        <option value="OTHER">Otro gestor (.bib, .ris)</option>
                      </select>
                      <input
                        type="file"
                        accept=".ris,.bib,.bibtex,.csv"
                        onChange={(evento) => establecerArchivoBib(evento.target.files?.[0] ?? null)}
                        style={{ fontSize: "12px" }}
                        disabled={importandoBib}
                      />
                      <button className="boton boton-principal" type="submit" disabled={!archivoBib || importandoBib}>
                        {importandoBib ? <IndicadorCarga>Importando…</IndicadorCarga> : "Importar metadatos"}
                      </button>
                    </div>
                  </form>}
                </div>
              )}
            </div>
          )}

          {pestana === "manuscritos" && (
            <div className="manuscritos-diseno pestana-contenido">
              <section className="seccion-tarjeta manuscritos-lista">
                <span className="sobretitulo azul">BORRADORES DOCX</span><h2>Manuscritos del proyecto</h2>
                <p>La conversión muestra el texto y los campos de cita encontrados. No valida las referencias contra sus fuentes.</p>
                {proyecto.role === "OWNER" && <form className="manuscrito-carga-formulario" onSubmit={(evento) => void manejarCargaManuscrito(evento)}>
                  <label>Etiqueta<input value={etiquetaManuscrito} onChange={(evento) => establecerEtiquetaManuscrito(evento.target.value)} placeholder="Borrador para revisión" /></label>
                  <label>Archivo DOCX<input type="file" accept=".docx,application/vnd.openxmlformats-officedocument.wordprocessingml.document" onChange={(evento) => establecerArchivoManuscrito(evento.target.files?.[0] ?? null)} required /></label>
                  <button className="boton boton-principal" type="submit" disabled={!archivoManuscrito || subiendoManuscrito}>{subiendoManuscrito ? <IndicadorCarga>Cargando…</IndicadorCarga> : "Subir y convertir DOCX"}</button>
                </form>}
                {manuscritos.length === 0 ? <p>No hay manuscritos cargados.</p> : manuscritos.map((elemento) => <button type="button" className={`manuscrito-fila ${manuscritoSeleccionado?.manuscript_id === elemento.manuscript_id ? "activo" : ""}`} key={elemento.manuscript_id} onClick={() => void abrirManuscrito(elemento)}>
                  <span><b>{elemento.label}</b><small>{elemento.processing_status} · {elemento.citation_count} campos de cita · {new Date(elemento.created_at).toLocaleString()}</small></span><span className="estado">{elemento.processing_status}</span>
                </button>)}
              </section>
              <section className="seccion-tarjeta manuscrito-lector">
                {manuscritoSeleccionado ? <><span className="sobretitulo azul">VISTA CONVERTIDA · {manuscritoSeleccionado.format}</span><h2>{manuscritoSeleccionado.label}</h2>
                  <p className="manuscrito-advertencia">Campos de cita identificados: {manuscritoSeleccionado.citation_count}. Verificación frente a la fuente: no realizada.</p>
                  {manuscritoSeleccionado.processing_status === "FAILED" && <div className="capitulo-alerta">La conversión no se completó.</div>}
                  {manuscritoSeleccionado.processing_status === "QUEUED" && <p>Esperando procesamiento de la cola documental.</p>}
                  {manuscritoSeleccionado.markdown && <pre className="manuscrito-markdown">{manuscritoSeleccionado.markdown}</pre>}
                  {manuscritoSeleccionado.citations && <details><summary>Campos de cita extraídos ({manuscritoSeleccionado.citations.length})</summary>{manuscritoSeleccionado.citations.map((citaLocal, indice) => <pre key={`${citaLocal.part_name}:${citaLocal.paragraph_index}:${indice}`}>{JSON.stringify(citaLocal, null, 2)}</pre>)}</details>}
                </> : <p>Selecciona un manuscrito para ver su estado, el texto convertido y los campos de cita detectados.</p>}
              </section>
            </div>
          )}

          {pestana === "estrategias" && (
            <div className="busqueda-estrategias-diseno pestana-contenido">
              <section className="seccion-tarjeta busqueda-estrategia-formulario">
                <span className="sobretitulo azul">BÚSQUEDA REPRODUCIBLE</span>
                <h2>{editandoEstrategia ? "Revisar estrategia · v" + editandoEstrategia.version_no : "Nueva estrategia de búsqueda"}</h2>
                <p>Guarda tema, consulta, ecuación, filtros y URL oficial. Ejecutar la búsqueda en Scopus o Web of Science sigue siendo una acción manual.</p>
                {proyecto.role === "OWNER" ? <form onSubmit={(evento) => void manejarGuardadoEstrategia(evento)}>
                  <label>Fuente o plataforma<select value={formularioEstrategia.provider} onChange={(evento) => establecerFormularioEstrategia({ ...formularioEstrategia, provider: evento.target.value })}>
                    <option value="OPEN_WEB">Web abierta</option><option value="OPENALEX">OpenAlex</option><option value="SEMANTIC_SCHOLAR">Semantic Scholar</option><option value="ALICIA">ALICIA / CONCYTEC</option><option value="SCOPUS">Scopus</option><option value="WEB_OF_SCIENCE">Web of Science</option><option value="OTHER">Otra</option>
                  </select></label>
                  <label>Nombre de la estrategia<input required maxLength={160} value={formularioEstrategia.title} onChange={(evento) => establecerFormularioEstrategia({ ...formularioEstrategia, title: evento.target.value })} /></label>
                  <label>Tema investigado<textarea required maxLength={1000} value={formularioEstrategia.topic} onChange={(evento) => establecerFormularioEstrategia({ ...formularioEstrategia, topic: evento.target.value })} /></label>
                  <label>Consulta para la plataforma<textarea required maxLength={2000} value={formularioEstrategia.query_text} onChange={(evento) => establecerFormularioEstrategia({ ...formularioEstrategia, query_text: evento.target.value })} /></label>
                  <label>Ecuación booleana<textarea maxLength={5000} value={formularioEstrategia.search_equation} onChange={(evento) => establecerFormularioEstrategia({ ...formularioEstrategia, search_equation: evento.target.value })} /></label>
                  <label>Conceptos separados por coma<input value={formularioEstrategia.concepts} onChange={(evento) => establecerFormularioEstrategia({ ...formularioEstrategia, concepts: evento.target.value })} /></label>
                  <label>Filtros en formato JSON<textarea value={formularioEstrategia.filters} onChange={(evento) => establecerFormularioEstrategia({ ...formularioEstrategia, filters: evento.target.value })} /></label>
                  <label>URL oficial (HTTPS)<input type="url" value={formularioEstrategia.search_url} onChange={(evento) => establecerFormularioEstrategia({ ...formularioEstrategia, search_url: evento.target.value })} /></label>
                  <div className="busqueda-estrategia-acciones"><button className="boton boton-principal" disabled={guardandoEstrategia}>{guardandoEstrategia ? <IndicadorCarga>Guardando…</IndicadorCarga> : editandoEstrategia ? "Guardar nueva versión" : "Guardar estrategia"}</button>{editandoEstrategia && <button className="boton boton-secundario" type="button" onClick={reiniciarFormularioEstrategia}>Cancelar revisión</button>}</div>
                </form> : <p>Solo el propietario puede registrar o versionar estrategias.</p>}
              </section>
              <div className="busqueda-estrategia-lista">
                <section className="seccion-tarjeta"><h2>Estrategias vigentes</h2>
                  {estrategiasBusqueda.length === 0 ? <p>Aún no hay estrategias guardadas.</p> : estrategiasBusqueda.map((elemento) => <article className="busqueda-estrategia-tarjeta" key={elemento.strategy_id}>
                    <div><span className="recorrido-tarea-id-insignia">{elemento.provider} · v{elemento.version_no}</span><h3>{elemento.title}</h3><p>{elemento.topic}</p><pre>{elemento.query_text}</pre>{elemento.search_equation && <small>Ecuación: {elemento.search_equation}</small>}{elemento.search_url && <p><a href={elemento.search_url} target="_blank" rel="noreferrer">Abrir plataforma indicada</a></p>}</div>
                    {proyecto.role === "OWNER" && <button className="boton boton-secundario" type="button" onClick={() => iniciarRevisionEstrategia(elemento)}>Crear revisión</button>}
                  </article>)}
                </section>
                <section className="seccion-tarjeta"><h2>Registrar búsqueda realizada</h2><p>Es una declaración manual del usuario, no evidencia automática de ejecución en la base externa.</p>
                  <label>Estrategia<select value={idEstrategiaSeleccionada} onChange={(evento) => establecerIdEstrategiaSeleccionada(evento.target.value)}><option value="">Selecciona una estrategia</option>{estrategiasBusqueda.map((elemento) => <option key={elemento.strategy_id} value={elemento.strategy_id}>{elemento.title} · v{elemento.version_no}</option>)}</select></label>
                  {proyecto.role === "OWNER" && <form className="manual-ejecucion-formulario" onSubmit={(evento) => void manejarRegistroEjecucion(evento)}>
                    <label>Fecha de búsqueda<input type="date" max={valorFechaLocalEntrada()} required value={formularioEjecucion.execution_date} onChange={(evento) => establecerFormularioEjecucion({ ...formularioEjecucion, execution_date: evento.target.value })} /></label>
                    <label>Resultados reportados (opcional)<input type="number" min="0" max="1000000" value={formularioEjecucion.reported_result_count} onChange={(evento) => establecerFormularioEjecucion({ ...formularioEjecucion, reported_result_count: evento.target.value })} /></label>
                    <label>Notas<textarea maxLength={2000} value={formularioEjecucion.notes} onChange={(evento) => establecerFormularioEjecucion({ ...formularioEjecucion, notes: evento.target.value })} /></label>
                    <button className="boton boton-principal" type="submit" disabled={!idEstrategiaSeleccionada || guardandoEjecucion}>{guardandoEjecucion ? "Registrando…" : "Registrar ejecución manual"}</button>
                  </form>}
                  {ejecucionesBusqueda.map((elemento) => <div className="manual-ejecucion-fila" key={elemento.execution_id}><b>{elemento.execution_date} · {elemento.reported_result_count ?? "Conteo no informado"}</b><small>MANUAL_USER_DECLARED · v{elemento.strategy_version_no}</small>{elemento.notes && <p>{elemento.notes}</p>}</div>)}
                </section>
              </div>
            </div>
          )}

          {/* TAB 4: ZOTERO */}
          {pestana === "zotero" && proyecto.role === "OWNER" && (
            <div className="pestana-contenido">
              <div className="capitulo-informacion">
                <strong>Integración Zotero Web API:</strong>
                <p style={{ margin: "4px 0 0", fontSize: "11px" }}>
                  Permite sincronizar y consultar referencias de tu biblioteca personal de Zotero sin duplicar
                  su aplicación ni depender de Collabora Online.
                </p>
              </div>

              {cargandoZotero ? (
                <div className="capitulo-vacio"><IndicadorCarga>Consultando estado de conexión con Zotero…</IndicadorCarga></div>
              ) : errorConfiguracionZotero ? (
                <div className="capitulo-alerta">
                  <strong>Configuración pendiente en el servidor:</strong> {errorConfiguracionZotero}
                  <p style={{ margin: "6px 0 0", fontSize: "11px" }}>
                    Para probar OAuth real, el administrador debe definir <code>ZOTERO_OAUTH_CLIENT_KEY</code> y{" "}
                    <code>ZOTERO_OAUTH_CLIENT_SECRET</code> en el entorno.
                  </p>
                </div>
              ) : estadoZotero?.connected ? (
                <div>
                  <div style={{ background: "var(--ed-surface)", padding: "20px", borderRadius: "8px", border: "1px solid var(--ed-border)", marginBottom: "20px" }}>
                    <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                      <div>
                        <span className="estado estado-exito"><span className="punto-estado" />Zotero conectado</span>
                        <h3 style={{ margin: "8px 0 4px", fontSize: "15px", color: "var(--ed-text)" }}>
                          Usuario Zotero ID: {estadoZotero.zotero_user_id}
                        </h3>
                        <p style={{ margin: 0, fontSize: "11px", color: "var(--atenuado)" }}>
                          Permisos concedidos: {(estadoZotero.granted_scopes ?? []).join(", ") || "Lectura personal"}
                        </p>
                      </div>
                      <button className="boton boton-secundario" type="button" onClick={() => void manejarDesconexionZotero()}>
                        Desconectar Zotero
                      </button>
                    </div>
                  </div>

                  <h3 style={{ fontSize: "14px", color: "var(--ed-text)", margin: "0 0 12px" }}>Ítems en tu biblioteca personal de Zotero</h3>
                  {elementosZotero.length === 0 ? (
                    <div className="capitulo-vacio">No se encontraron ítems en tu biblioteca o la sincronización está en curso.</div>
                  ) : (
                    elementosZotero.map((elemento, idx) => {
                      const datos = (elemento.data as Record<string, unknown>) || {}
                      const claveElemento = (elemento.key as string) || (datos.key as string) || ""
                      return (
                        <div key={claveElemento || idx} className="descubrimiento-tarjeta" style={{ display: "flex", justifyContent: "space-between", alignItems: "center" }}>
                          <div>
                            <b>{(datos.title as string) || "Referencia sin título"}</b>
                            <p style={{ margin: "4px 0 0", fontSize: "11px", color: "var(--atenuado)" }}>
                              Tipo: {(datos.itemType as string) || "Desconocido"} {datos.date ? `· ${datos.date}` : ""}
                            </p>
                          </div>
                          {proyecto.role === "OWNER" && <button
                            className="boton boton-secundario"
                            type="button"
                            onClick={() => {
                              if (claveElemento) {
                                void importarElementoZotero(proyecto.project_id, claveElemento, tokenCsrf)
                                  .then(() => { establecerAviso("Ítem importado desde Zotero."); void cargarDatosFuentes() })
                                  .catch((errorCapturado) => establecerError(errorCapturado instanceof Error ? errorCapturado.message : "Error al importar de Zotero"))
                              }
                            }}
                          >
                            Importar al proyecto
                          </button>}
                        </div>
                      )
                    })
                  )}
                </div>
              ) : (
                <div style={{ background: "var(--ed-surface)", padding: "24px", borderRadius: "8px", border: "1px solid var(--ed-border)", display: "grid", gap: "14px", justifyItems: "center", textAlign: "center" }}>
                  <div>
                    <h3 style={{ margin: "0 0 8px", fontSize: "16px", color: "var(--ed-text)" }}>Conectar cuenta de Zotero</h3>
                    <p style={{ margin: "0 auto", maxWidth: "520px", fontSize: "12px", color: "var(--atenuado)", lineHeight: "1.5" }}>
                      {estadoZotero?.oauth_configured !== false
                        ? "Inicia el flujo OAuth para vincular tu biblioteca personal de Zotero o usa una API Key personal."
                        : "OAuth no está configurado en este servidor. Conecta directamente con tu API Key personal de Zotero."}
                    </p>
                  </div>
                  {estadoZotero?.oauth_configured !== false && (
                    <a
                      href={`/api/v1/integrations/zotero/connect?next=${encodeURIComponent(`/proyectos/${proyecto.project_id}/fuentes?tab=zotero&zotero=connected`)}`}
                      className="boton boton-principal"
                      style={{ textDecoration: "none", display: "inline-flex" }}
                    >
                      Iniciar conexión OAuth con Zotero ↗
                    </a>
                  )}
                  <details open={estadoZotero?.oauth_configured === false} style={{ width: "100%", maxWidth: "460px", textAlign: "left" }}>
                    <summary style={{ cursor: "pointer", fontSize: "12.5px", fontWeight: 600 }}>
                      Conectar con API Key personal de Zotero
                    </summary>
                    <form
                      onSubmit={(e) => {
                        e.preventDefault()
                        if (!zoteroApiKeyInput.trim()) return
                        establecerConectandoZoteroClave(true)
                        establecerError(null)
                        establecerAviso(null)
                        void conectarZoteroApiKey(
                          zoteroApiKeyInput.trim(),
                          tokenCsrf,
                          zoteroUserIdInput.trim() || undefined,
                        )
                          .then(async () => {
                            const st = await obtenerEstadoZotero()
                            establecerEstadoZotero(st)
                            if (st.connected) {
                              const lista = await listarElementosZotero(proyecto.project_id)
                              if (Array.isArray(lista.items)) {
                                establecerElementosZotero(lista.items as Array<Record<string, unknown>>)
                              }
                            }
                            establecerZoteroApiKeyInput("")
                            establecerAviso("Cuenta Zotero conectada con API Key personal.")
                          })
                          .catch((causa) => {
                            establecerError(causa instanceof Error ? causa.message : "No se pudo validar la API Key de Zotero.")
                          })
                          .finally(() => establecerConectandoZoteroClave(false))
                      }}
                      style={{ display: "grid", gap: "8px", marginTop: "10px" }}
                    >
                      <small style={{ color: "var(--atenuado)" }}>
                        Crea una clave de lectura en{" "}
                        <a href="https://www.zotero.org/settings/keys/new" target="_blank" rel="noreferrer">
                          zotero.org/settings/keys/new
                        </a>{" "}
                        (el User ID se detecta automáticamente).
                      </small>
                      <input
                        type="password"
                        placeholder="API Key personal de Zotero"
                        value={zoteroApiKeyInput}
                        onChange={(e) => establecerZoteroApiKeyInput(e.target.value)}
                        required
                      />
                      <input
                        type="text"
                        placeholder="User ID de Zotero (opcional)"
                        value={zoteroUserIdInput}
                        onChange={(e) => establecerZoteroUserIdInput(e.target.value)}
                      />
                      <button
                        type="submit"
                        className="boton boton-principal"
                        disabled={conectandoZoteroClave || !zoteroApiKeyInput.trim()}
                      >
                        {conectandoZoteroClave ? "Verificando clave…" : "Conectar con API Key"}
                      </button>
                    </form>
                  </details>
                </div>
              )}
            </div>
          )}

          {/* VIEW EXCERPTS MODAL (SPLIT VIEWER: REAL PDF + EVIDENCE) */}
          {fuenteVisualizada && (() => {
            const pdfDescargable = tienePdfDescargado(fuenteVisualizada)
            const totalPaginas = fuenteVisualizada.physical_page_count
            const segmentosDePagina = typeof totalPaginas === "number"
              ? segmentosLocales.filter((seg) => {
                  const pag = seg.locator?.physical_page
                  return typeof pag !== "number" || pag === paginaFuenteActual
                })
              : segmentosLocales
            const paginasConTablas = Array.from(new Set(
              segmentosLocales
                .filter((seg) => seg.kind === "TABLE" && typeof seg.locator?.physical_page === "number")
                .map((seg) => seg.locator!.physical_page as number),
            )).sort((a, b) => a - b)
            const tablasDePagina = segmentosDePagina.filter((seg) => seg.kind === "TABLE")
            const idsIncrustadosEnExtractos = new Set<number>()
            for (const extractoLocal of extractosLocales) {
              const { idsSegmentosIncrustados } = construirPlanBloquesEvidencia(extractoLocal.text, tablasDePagina)
              idsSegmentosIncrustados.forEach((idSeg) => idsIncrustadosEnExtractos.add(idSeg))
            }
            const segmentosVisibles = segmentosDePagina.filter((seg) => !idsIncrustadosEnExtractos.has(seg.segment_id))

            return (
              <div className="recorrido-modal-fondo" onClick={cerrarModalExtractos}>
                <div
                  className="recorrido-modal-tarjeta"
                  role="dialog"
                  aria-modal="true"
                  aria-label="Visor de documento y evidencia"
                  onClick={(evento) => evento.stopPropagation()}
                  style={{ maxWidth: "1320px", width: "95vw", height: "88vh", display: "flex", flexDirection: "column", gap: "10px", overflow: "hidden" }}
                >
                  <div className="visor-evidencia-cabecera">
                    <div style={{ minWidth: 0, flex: 1 }}>
                      <span className="sobretitulo azul">VISOR DE DOCUMENTO Y EVIDENCIA</span>
                      <h2 style={{ margin: "2px 0 4px" }}>{fuenteVisualizada.title || fuenteVisualizada.display_label || fuenteVisualizada.original_filename}</h2>
                      <p style={{ margin: 0 }}>
                        Estado: <b>{fuenteVisualizada.verification_status}</b> · Método: {fuenteVisualizada.text_extraction_method || "No especificado"} · Páginas físicas: {totalPaginas ?? "N/A"}
                      </p>
                    </div>
                    <div style={{ display: "flex", gap: "8px", alignItems: "center", flexWrap: "wrap" }}>
                      {pdfDescargable && (
                        <a
                          className="boton boton-secundario"
                          href={urlPdfOriginal(proyecto.project_id, fuenteVisualizada.source_id)}
                          target="_blank"
                          rel="noopener noreferrer"
                        >
                          Abrir PDF en pestaña nueva
                        </a>
                      )}
                      <button className="boton boton-principal" type="button" onClick={cerrarModalExtractos}>
                        Cerrar
                      </button>
                    </div>
                  </div>

                  {typeof totalPaginas === "number" && (
                    <div className="visor-evidencia-barra">
                      <button
                        className="boton boton-secundario"
                        type="button"
                        disabled={paginaFuenteActual <= 1 || cargandoExtractos}
                        onClick={() => void manejarVistaExtractos(fuenteVisualizada, paginaFuenteActual - 1)}
                      >
                        ← Anterior
                      </button>
                      <label htmlFor="source-physical-page">Ir a página física</label>
                      <input
                        id="source-physical-page"
                        type="number"
                        min={1}
                        max={totalPaginas}
                        value={entradaPaginaFuente}
                        onChange={(evento) => establecerEntradaPaginaFuente(evento.target.value)}
                      />
                      <button className="boton boton-secundario" type="button" onClick={() => {
                        const numeroPagina = Number(entradaPaginaFuente)
                        if (!Number.isInteger(numeroPagina) || numeroPagina < 1 || numeroPagina > totalPaginas) {
                          establecerError(`Indica una página física entre 1 y ${totalPaginas}.`)
                          return
                        }
                        void manejarVistaExtractos(fuenteVisualizada, numeroPagina)
                      }}>Mostrar página</button>
                      <button
                        className="boton boton-secundario"
                        type="button"
                        disabled={paginaFuenteActual >= totalPaginas || cargandoExtractos}
                        onClick={() => void manejarVistaExtractos(fuenteVisualizada, paginaFuenteActual + 1)}
                      >
                        Siguiente →
                      </button>
                      <span style={{ color: "var(--atenuado)" }}>Mostrando página {paginaFuenteActual} de {totalPaginas}</span>
                    </div>
                  )}

                  <div className={`visor-evidencia-dividido${pdfDescargable ? "" : " sin-pdf"}`}>
                    {pdfDescargable && (
                      <div className="visor-evidencia-pdf">
                        {visorExtractosPdfCargando && (
                          <div className="capitulo-vacio" style={{ margin: "auto" }}><IndicadorCarga>Cargando PDF original…</IndicadorCarga></div>
                        )}
                        {visorExtractosPdfError && !visorExtractosPdfCargando && (
                          <p className="mensaje-error" role="alert" style={{ margin: "16px" }}>
                            {visorExtractosPdfError}
                          </p>
                        )}
                        {visorExtractosPdfUrl && !visorExtractosPdfCargando && (
                          <iframe
                            key={`${fuenteVisualizada.source_id}-${paginaFuenteActual}`}
                            src={`${visorExtractosPdfUrl}#page=${paginaFuenteActual}&navpanes=0&view=FitH`}
                            title={`PDF original - ${fuenteVisualizada.title || fuenteVisualizada.original_filename}`}
                            className="visor-evidencia-iframe"
                          />
                        )}
                      </div>
                    )}

                    <div className="visor-evidencia-panel">
                      <div style={{ display: "flex", gap: "8px", flexWrap: "wrap", alignItems: "center", justifyContent: "space-between" }}>
                        <span className="recorrido-tarea-id-insignia">Lectura estructurada</span>
                        {proyecto.role === "OWNER" && fuenteVisualizada.pdf_layout_available && pdfDescargable && (
                          <button
                            className="boton boton-secundario"
                            type="button"
                            disabled={reintentandoExtraccionId !== null}
                            onClick={() => {
                              const objetivo = fuenteVisualizada
                              const paginaObjetivo = paginaFuenteActual
                              cerrarModalExtractos()
                              void manejarReintentoExtraccion(objetivo, "LAYOUT", String(paginaObjetivo))
                            }}
                          >
                            Mejorar detección de tablas y formato en pág. {paginaFuenteActual}
                          </button>
                        )}
                      </div>

                      {paginasConTablas.length > 0 && !paginasConTablas.includes(paginaFuenteActual) && (
                        <div style={{ display: "flex", gap: "6px", flexWrap: "wrap", alignItems: "center", fontSize: "11px", color: "var(--atenuado)" }}>
                          <span>Tablas detectadas en pág.:</span>
                          {paginasConTablas.slice(0, 8).map((pagTabla) => (
                            <button
                              key={pagTabla}
                              type="button"
                              className="boton boton-secundario"
                              style={{ minHeight: "24px", padding: "0 8px", fontSize: "11px" }}
                              onClick={() => void manejarVistaExtractos(fuenteVisualizada, pagTabla)}
                            >
                              Pág. {pagTabla}
                            </button>
                          ))}
                        </div>
                      )}

                      {paginasEscaneadasConTextoMinimo(fuenteVisualizada).includes(paginaFuenteActual) && (
                        <div className="fuente-revision-nota" role="note">
                          Esta página contiene una imagen escaneada de página completa con texto digital mínimo (p. ej. numeración de página). Ejecuta OCR sobre esta página para leer su contenido.
                        </div>
                      )}
                      {fuenteRequiereRevisionVisual(fuenteVisualizada) && (
                        <div className="fuente-revision-nota" role="note">
                          El orden de lectura y las tablas requieren cotejo con el PDF original. La extracción no valida el significado ni la exactitud de las celdas.
                        </div>
                      )}

                      {cargandoExtractos ? (
                        <div className="capitulo-vacio"><IndicadorCarga>Cargando pasajes y extractos…</IndicadorCarga></div>
                      ) : extractosLocales.length === 0 && segmentosDePagina.length === 0 ? (
                        <div className="capitulo-vacio">
                          {paginasEnBlanco(fuenteVisualizada).includes(paginaFuenteActual)
                            ? `La página física ${paginaFuenteActual} es una página en blanco en el PDF original (sin texto ni imágenes).`
                            : fuenteVisualizada.excerpt_count > 0
                              ? paginasOcrSinTexto(fuenteVisualizada).includes(paginaFuenteActual)
                                ? `La página física ${paginaFuenteActual} quedó sin texto detectable tras el OCR.`
                                : paginasOcrPendientes(fuenteVisualizada).includes(paginaFuenteActual)
                                  ? `La página física ${paginaFuenteActual} aún requiere procesamiento OCR.`
                                  : `La página física ${paginaFuenteActual} no tiene texto extraído (el documento suma ${fuenteVisualizada.excerpt_count} extractos en otras páginas).`
                              : `Este documento aún no tiene extractos de texto extraídos.${fuenteVisualizada.verification_status === "OCR_REQUIRED" ? " Requiere procesamiento OCR." : ""}`}
                        </div>
                      ) : (
                        <div style={{ display: "grid", gap: "12px", minWidth: 0 }}>
                          {extractosLocales.map((extractoLocal) => {
                            const textoMostrado = formatearTextoLecturaLimpia(extractoLocal.text)
                            const estaCopiado = copiadoExtractoId === extractoLocal.excerpt_id
                            return (
                              <div key={extractoLocal.excerpt_id} style={{ minWidth: 0, maxWidth: "100%", padding: "12px", background: "var(--ed-surface-subtle)", border: "1px solid var(--ed-border)", borderRadius: "6px" }}>
                                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "8px", fontSize: "11px", color: "var(--atenuado)", marginBottom: "6px" }}>
                                  <span className="recorrido-tarea-id-insignia">Página física {extractoLocal.physical_page}</span>
                                  <div style={{ display: "flex", alignItems: "center", gap: "8px" }}>
                                    <span>Pasaje #{extractoLocal.excerpt_id}</span>
                                    <button
                                      type="button"
                                      className="boton boton-secundario"
                                      style={{ minHeight: "24px", padding: "0 8px", fontSize: "11px" }}
                                      onClick={() => {
                                        if (navigator.clipboard?.writeText) {
                                          void navigator.clipboard.writeText(textoMostrado).then(() => {
                                            establecerCopiadoExtractoId(extractoLocal.excerpt_id)
                                            window.setTimeout(() => {
                                              establecerCopiadoExtractoId((actual) => actual === extractoLocal.excerpt_id ? null : actual)
                                            }, 1800)
                                          })
                                        }
                                      }}
                                    >
                                      {estaCopiado ? "Copiado ✓" : "Copiar texto"}
                                    </button>
                                  </div>
                                </div>
                                <VisorEvidenciaEstructurada
                                  texto={extractoLocal.text}
                                  segmentosTabla={tablasDePagina}
                                />
                                <details className="fuente-original-detalles" style={{ marginTop: "8px", fontSize: "11px", color: "var(--atenuado)" }}>
                                  <summary style={{ cursor: "pointer" }}>Ver texto literal exacto y huella SHA-256</summary>
                                  <div style={{ marginTop: "6px", display: "grid", gap: "6px" }}>
                                    <div>
                                      Huella SHA-256 exacta: <code>{extractoLocal.text_sha256}</code>
                                    </div>
                                    <pre style={{ margin: 0, whiteSpace: "pre-wrap", fontFamily: "inherit", fontSize: "12px", color: "var(--ed-text)", background: "var(--ed-surface)", padding: "8px", borderRadius: "4px", border: "1px solid var(--ed-border)" }}>
                                      {extractoLocal.text}
                                    </pre>
                                  </div>
                                </details>
                              </div>
                            )
                          })}
                          {segmentosVisibles.map((segmentoLocal) => {
                            if (segmentoLocal.kind === "TABLE") {
                              return <TablaEstructuradaHtml key={segmentoLocal.segment_id} segmento={segmentoLocal} />
                            }
                            const loc = segmentoLocal.locator || {}
                            const paginaFisica = typeof loc.physical_page === "number" ? loc.physical_page : null
                            const indiceTabla = typeof (loc.table ?? loc.table_index) === "number" ? (loc.table ?? loc.table_index) : null
                            const sheet = loc.sheet ?? loc.sheet_name
                            const row = loc.row ?? loc.row_index
                            const cellRange = loc.cell_range
                            const slide = loc.slide ?? loc.slide_number
                            const paragraph = loc.paragraph ?? loc.paragraph_index
                            const partesLoc: string[] = []
                            if (paginaFisica !== null) partesLoc.push(`Página física ${paginaFisica}`)
                            if (sheet) partesLoc.push(`Hoja ${String(sheet)}`)
                            if (row !== undefined && row !== null) partesLoc.push(`Fila ${String(row)}`)
                            if (cellRange) partesLoc.push(`Celdas ${String(cellRange)}`)
                            if (slide !== undefined && slide !== null) partesLoc.push(`Diapositiva ${String(slide)}`)
                            if (paragraph !== undefined && paragraph !== null) partesLoc.push(`Párrafo ${String(paragraph)}`)
                            if (indiceTabla !== null) partesLoc.push(`Tabla ${indiceTabla}`)
                            const textoLoc = partesLoc.length > 0 ? partesLoc.join(" · ") : `Secuencia #${segmentoLocal.sequence_no}`
                            return <article key={segmentoLocal.segment_id} className="fuente-segmento-tarjeta">
                              <div className="fuente-segmento-meta">
                                <span className="recorrido-tarea-id-insignia">{segmentoLocal.kind || "Segmento"}</span>
                                <span>{textoLoc}</span>
                              </div>
                              {segmentoLocal.heading && <strong className="fuente-segmento-titulo">{segmentoLocal.heading}</strong>}
                              <p className="fuente-segmento-texto">{segmentoLocal.text}</p>
                              <small className="fuente-segmento-procedencia">{segmentoLocal.extraction_method} {segmentoLocal.extraction_version} · secuencia #{segmentoLocal.sequence_no}</small>
                            </article>
                          })}
                          {segmentosLocales.length < totalSegmentos && <button className="boton boton-secundario" type="button" disabled={cargandoMasSegmentos} onClick={() => void manejarCargaMasSegmentos()}>
                            {cargandoMasSegmentos ? <IndicadorCarga>Cargando…</IndicadorCarga> : `Cargar más segmentos (${segmentosLocales.length}/${totalSegmentos})`}
                          </button>}
                        </div>
                      )}
                    </div>
                  </div>
                </div>
              </div>
            )
          })()}

          {pdfModalFuente && (
            <div className="recorrido-modal-fondo" onClick={cerrarModalPdfOriginal}>
              <div
                className="recorrido-modal-tarjeta"
                onClick={(evento) => evento.stopPropagation()}
                style={{ maxWidth: "1000px", width: "92vw", height: "86vh", display: "flex", flexDirection: "column", gap: "12px" }}
              >
                <div style={{ display: "flex", justifyContent: "space-between", alignItems: "center", gap: "12px", flexWrap: "wrap" }}>
                  <div>
                    <span className="sobretitulo azul">VISOR DE DOCUMENTO ORIGINAL</span>
                    <h2 style={{ margin: "2px 0 0" }}>{pdfModalFuente.title || pdfModalFuente.display_label || pdfModalFuente.original_filename}</h2>
                  </div>
                  <div style={{ display: "flex", gap: "8px", alignItems: "center" }}>
                    <a
                      className="boton boton-secundario"
                      href={urlPdfOriginal(proyecto.project_id, pdfModalFuente.source_id)}
                      target="_blank"
                      rel="noopener noreferrer"
                    >
                      Abrir en pestaña nueva
                    </a>
                    <button className="boton boton-principal" type="button" onClick={cerrarModalPdfOriginal}>
                      Cerrar
                    </button>
                  </div>
                </div>
                {pdfModalCargando && <p style={{ margin: "auto" }}><IndicadorCarga>Cargando PDF original…</IndicadorCarga></p>}
                {pdfModalError && (
                  <p className="mensaje-error" role="alert">
                    {pdfModalError}
                  </p>
                )}
                {pdfModalUrl && !pdfModalCargando && (
                  <iframe
                    src={pdfModalUrl}
                    title={pdfModalFuente.title || pdfModalFuente.display_label || pdfModalFuente.original_filename || "PDF original"}
                    style={{ width: "100%", flex: 1, minHeight: "480px", border: "1px solid #dbdbdb", borderRadius: "8px" }}
                  />
                )}
              </div>
            </div>
          )}
        </div>
      </main>

      {/* Drawer lateral estilo SciSpace para inspeccionar la fuente seleccionada */}
      {pestana === "fuentes" && fuenteInspector && (
        <aside className="scispace-drawer" aria-label="Inspector de fuente">
          <div className="scispace-drawer-header" style={{ justifyContent: "space-between", alignItems: "center" }}>
            <div style={{ display: "flex", gap: "6px", alignItems: "center", flexWrap: "wrap" }}>
              <span className="ed-badge accent">
                {fuenteInspector.kind === "UPLOAD" ? "PDF cargado" : fuenteInspector.record_provider || "Externo"}
              </span>
              {fuenteInspector.physical_page_count !== null && (
                <span className="ed-badge">{fuenteInspector.physical_page_count} p.</span>
              )}
              <span className={`ed-badge ${fuenteInspector.verification_status === "TEXT_CHECKED" ? "ok" : "warn"}`}>
                {traducirEtiquetaEstado(fuenteInspector.verification_status)}
              </span>
            </div>
            <button
              type="button"
              className="ed-btn ed-btn-ghost"
              style={{ height: "26px", padding: "0 8px", fontSize: "12px" }}
              onClick={() => establecerInspectorCerrado(true)}
              aria-label="Cerrar inspector de fuente"
              title="Cerrar inspector"
            >
              ✕
            </button>
          </div>

          <div>
            <h2 style={{ margin: "0 0 6px", fontSize: "15px", lineHeight: 1.4 }}>
              {fuenteInspector.title || fuenteInspector.display_label || fuenteInspector.original_filename || "Documento sin título"}
            </h2>
            <div className="elicit-paper-meta">
              {fuenteInspector.authors?.length ? `${fuenteInspector.authors.join(", ")} · ` : ""}
              {fuenteInspector.publication_year ?? "S/F"}
              {fuenteInspector.publication_venue ? ` · ${fuenteInspector.publication_venue}` : ""}
            </div>
            {fuenteInspector.doi && (
              <div style={{ fontSize: "11.5px", color: "var(--ed-muted)", marginTop: "4px" }}>
                DOI: {fuenteInspector.doi}
              </div>
            )}
          </div>

          {!fuenteInspector.cover_metadata_verified && (
            <div className="ed-config-inline">
              <span style={{ fontSize: "12px", color: "var(--ed-warn)" }}>
                Metadatos de portada sin cotejo manual.
                {fuenteInspector.cover_metadata_missing?.length
                  ? ` Pendientes: ${fuenteInspector.cover_metadata_missing
                      .map((campo) => ({
                        title: "título",
                        authors: "autores",
                        publication_year: "año de publicación",
                        doi: "DOI",
                        publication_venue: "revista o editorial",
                        abstract: "resumen",
                      }[campo] ?? campo))
                      .join(", ")}.`
                  : ""}
              </span>
            </div>
          )}

          <div style={{ display: "grid", gap: "8px" }}>
            <button
              type="button"
              className="ed-btn ed-btn-primary"
              onClick={() => void manejarVistaExtractos(fuenteInspector)}
            >
              Ver extractos y pasajes ({fuenteInspector.excerpt_count})
            </button>
            {tienePdfDescargado(fuenteInspector) && (
              <button
                type="button"
                className="ed-btn ed-btn-ghost"
                onClick={() => void abrirModalPdfOriginal(fuenteInspector)}
              >
                Abrir PDF original
              </button>
            )}
          </div>

          {proyecto.role === "OWNER" && (
            <details style={{ fontSize: "12px" }}>
              <summary className="ed-summary-link">Acciones de análisis, OCR y referencias</summary>
              <div style={{ display: "grid", gap: "8px", marginTop: "10px" }}>
                {fuenteInspector.extraction_state !== "NO_TEXT" &&
                  (fuenteInspector.verification_status === "TEXT_CHECKED" ||
                    (fuenteInspector.verification_status === "OCR_REQUIRED" &&
                      (fuenteInspector.excerpt_count > 0 || fuenteInspector.segment_count > 0))) && (
                    <button
                      type="button"
                      className="ed-btn ed-btn-ghost"
                      onClick={() => void manejarTrabajoFuente(fuenteInspector, "INDEX")}
                    >
                      Indexar pasajes
                    </button>
                  )}
                {fuenteInspector.verification_status === "TEXT_CHECKED" && tienePdfDescargado(fuenteInspector) && (
                  <button
                    type="button"
                    className="ed-btn ed-btn-ghost"
                    disabled={ejecutandoBibliografia === fuenteInspector.source_id}
                    onClick={() => void manejarTrabajoFuente(fuenteInspector, "BIBLIOGRAPHY")}
                  >
                    {ejecutandoBibliografia === fuenteInspector.source_id ? "Analizando…" : "Analizar referencias (local)"}
                  </button>
                )}
                {fuenteInspector.verification_status === "TEXT_CHECKED" &&
                  tienePdfDescargado(fuenteInspector) &&
                  !resultadosBibliografia[fuenteInspector.source_id] && (
                    <button
                      type="button"
                      className="ed-btn ed-btn-ghost"
                      onClick={() => void manejarVistaBibliografia(fuenteInspector.source_id)}
                    >
                      Ver análisis bibliográfico previo
                    </button>
                  )}
                {fuenteInspector.doi && (
                  <button
                    type="button"
                    className="ed-btn ed-btn-ghost"
                    onClick={() => void manejarTrabajoFuente(fuenteInspector, "DOI_CHECK")}
                  >
                    Comprobar DOI
                  </button>
                )}
                {fuenteInspector.verification_status === "OCR_REQUIRED" && (
                  <div className="ed-config-inline">
                    <input
                      className="ed-input"
                      value={seleccionesPaginasOcr[fuenteInspector.source_id] || ""}
                      onChange={(evento) =>
                        establecerSeleccionesPaginasOcr((actual) => ({
                          ...actual,
                          [fuenteInspector.source_id]: evento.target.value,
                        }))
                      }
                      placeholder="Páginas OCR: ej. 2-12, 18"
                    />
                    <button
                      type="button"
                      className="ed-btn ed-btn-ghost"
                      onClick={() => void manejarTrabajoFuente(fuenteInspector, "OCR")}
                    >
                      Encolar OCR seleccionado
                    </button>
                  </div>
                )}
                {(fuenteInspector.extraction_state === "FAILED" ||
                  Boolean(fuenteInspector.extraction_details?.last_error_code) ||
                  (tienePdfDescargado(fuenteInspector) &&
                    fuenteInspector.verification_status === "OCR_REQUIRED" &&
                    fuenteInspector.excerpt_count === 0)) && (
                  <button
                    type="button"
                    className="ed-btn ed-btn-ghost"
                    disabled={reintentandoExtraccionId === fuenteInspector.source_id}
                    onClick={() => void manejarReintentoExtraccion(fuenteInspector, "READING_ORDER")}
                  >
                    {reintentandoExtraccionId === fuenteInspector.source_id ? "Reintentando…" : "Reintentar extracción rápida"}
                  </button>
                )}
                {fuenteInspector.verification_status === "TEXT_CHECKED" &&
                  fuenteInspector.kind === "UPLOAD" &&
                  /\.pdf$/i.test(fuenteInspector.original_filename || "") && (
                    <details>
                      <summary className="ed-summary-link">GROBID (opcional)</summary>
                      <div style={{ display: "grid", gap: "6px", marginTop: "6px" }}>
                        {!resultadosGrobid[fuenteInspector.source_id] && (
                          <button
                            type="button"
                            className="ed-btn ed-btn-ghost"
                            onClick={() => void manejarTrabajoFuente(fuenteInspector, "GROBID")}
                          >
                            Encolar GROBID manualmente
                          </button>
                        )}
                        {!resultadosGrobid[fuenteInspector.source_id] && (
                          <button
                            type="button"
                            className="ed-btn ed-btn-ghost"
                            onClick={() => void manejarVistaGrobid(fuenteInspector.source_id)}
                          >
                            Ver análisis GROBID previo
                          </button>
                        )}
                      </div>
                    </details>
                  )}
              </div>
            </details>
          )}

          {resultadosBibliografia[fuenteInspector.source_id] && (
            <LectorReferenciasFuente
              proyectoId={proyecto.project_id}
              fuente={fuenteInspector}
              analisis={resultadosBibliografia[fuenteInspector.source_id]}
              puedeRevisar={proyecto.role === "OWNER"}
              tokenCsrf={tokenCsrf}
              alActualizarFuente={(actualizada) => {
                establecerFuentes((actual) =>
                  actual.map((item) => (item.source_id === actualizada.source_id ? actualizada : item)),
                )
              }}
            />
          )}
          {resultadosDoi[fuenteInspector.source_id] && (
            <details>
              <summary className="ed-summary-link">Resultado DOI</summary>
              <pre style={{ fontSize: "11px", overflowX: "auto" }}>
                {JSON.stringify(resultadosDoi[fuenteInspector.source_id], null, 2)}
              </pre>
            </details>
          )}
        </aside>
      )}
    </div>
  )
}
