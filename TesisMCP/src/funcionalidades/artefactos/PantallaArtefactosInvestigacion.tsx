import { useEffect, useRef, useState } from "react"
import { IndicadorCarga } from "../../aplicacion/base"
import {
  obtenerCitasIEEECapitulo,
  listarEvidenciasCita,
} from "../../api/capitulos"
import PanelRevisionCitas from "./PanelRevisionCitas"
import { EstudioArtefactosFuentesIA } from "./EstudioArtefactosFuentesIA"
import { EstudioDiagramasMermaid } from "./EstudioDiagramasMermaid"
import { useIndicadorPestanas } from "../../aplicacion/useIndicadorPestanas"
import { descargarCapituloAprobadoDOCX, descargarBorradorDOCX, iniciarDescargaBlob } from "../../api/exportaciones"
import {
  crearConjuntoDatos,
  crearFigura,
  crearRecetaTabla,
  descargarArchivoConjuntoDatos,
  obtenerURLVistaPreviaFigura,
  listarConjuntosDatos,
  listarVersionesConjuntoDatos,
  listarFiguras,
  listarVersionesFigura,
  listarRecetasTabla,
  listarVersionesRecetaTabla,
} from "../../api/investigacion"
import type {
  RevisionEvidenciaCita,
  VistaCitasIEEE,
  ConjuntoDatosInvestigacion,
  VersionConjuntoDatosInvestigacion,
  FiguraInvestigacion,
  VersionFiguraInvestigacion,
  RecetaTabla,
  VersionRecetaTabla,
} from "../../api/tipos"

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

function especificacionRecetaPara(versionLocal?: VersionConjuntoDatosInvestigacion): string {
  if (!versionLocal || versionLocal.column_names.length === 0 || versionLocal.row_count === 0) return ""
  return JSON.stringify({ columns: versionLocal.column_names, filters: [], sort: [], limit: 50 }, null, 2)
}

function esNumeroFinito(valor: unknown): boolean {
  if (typeof valor === "number") return Number.isFinite(valor)
  if (typeof valor === "string") {
    const limpio = valor.trim()
    if (!limpio) return false
    return Number.isFinite(Number(limpio))
  }
  return false
}

function especificacionFiguraPara(tabla: VersionRecetaTabla): string {
  const numerico = tabla.result_columns.find((columna) =>
    tabla.rows.length > 0 && tabla.rows.every((fila) => esNumeroFinito(fila[columna])),
  )
  const x = tabla.result_columns.find((columna) => columna !== numerico) ?? numerico
  if (!x || !numerico || tabla.rows.length === 0 || tabla.rows.length > 30) return ""
  return JSON.stringify({
    chart_type: "BAR", x_column: x, y_column: numerico, title: tabla.name || "Figura tabular",
    x_label: x, y_label: numerico, alt_text: `Gráfico de barras de ${numerico} por ${x}`,
  }, null, 2)
}

export type PropiedadesPantallaArtefactosInvestigacion = {
  idProyecto: string
  nombreProyecto: string
  puedeEscribir: boolean
  tokenCsrf?: string
  versionEstado: number
  alVolver: () => void
}

type ClavePestanaArtefactos = "fuentes" | "datos_graficos" | "diagramas" | "citas_docx"

export function PantallaArtefactosInvestigacion({
  idProyecto,
  nombreProyecto,
  puedeEscribir,
  tokenCsrf,
  versionEstado: _versionEstado,
  alVolver: _alVolver,
}: PropiedadesPantallaArtefactosInvestigacion) {
  const [pestanaActiva, establecerPestanaActiva] = useState<ClavePestanaArtefactos>("fuentes")
  const [subTabDatos, establecerSubTabDatos] = useState<"conjuntos_datos" | "tablas" | "figuras">("conjuntos_datos")
  const [subTabCitas, establecerSubTabCitas] = useState<"citas" | "exportacion">("citas")
  const refTabs = useIndicadorPestanas<HTMLDivElement>(pestanaActiva)

  // Estado de los conjuntos de datos.
  const [conjuntosDatos, establecerConjuntosDatos] = useState<ConjuntoDatosInvestigacion[]>([])
  const [conjuntoDatosSeleccionado, establecerConjuntoDatosSeleccionado] = useState<ConjuntoDatosInvestigacion | null>(null)
  const [versionesConjuntoDatos, establecerVersionesConjuntoDatos] = useState<VersionConjuntoDatosInvestigacion[]>([])
  const [nombreConjuntoDatos, establecerNombreConjuntoDatos] = useState("")
  const [descripcionConjuntoDatos, establecerDescripcionConjuntoDatos] = useState("")
  const [archivoConjuntoDatos, establecerArchivoConjuntoDatos] = useState<File | null>(null)

  // Estado de las tablas.
  const [recetasTabla, establecerRecetasTabla] = useState<RecetaTabla[]>([])
  const [recetaSeleccionada, establecerRecetaSeleccionada] = useState<RecetaTabla | null>(null)
  const [versionesReceta, establecerVersionesReceta] = useState<VersionRecetaTabla[]>([])
  const [nuevoNombreReceta, establecerNuevoNombreReceta] = useState("")
  const [nuevaEspecificacionReceta, establecerNuevaEspecificacionReceta] = useState("")

  // Estado de las figuras.
  const [figuras, establecerFiguras] = useState<FiguraInvestigacion[]>([])
  const [figuraSeleccionada, establecerFiguraSeleccionada] = useState<FiguraInvestigacion | null>(null)
  const [versionesFigura, establecerVersionesFigura] = useState<VersionFiguraInvestigacion[]>([])
  const [nuevoNombreFigura, establecerNuevoNombreFigura] = useState("")
  const [nuevaEspecificacionFigura, establecerNuevaEspecificacionFigura] = useState("")
  const [aceptarEntradaTruncada, establecerAceptarEntradaTruncada] = useState(false)

  // Estado de las citas IEEE.
  const [numeroCapituloSeleccionado, establecerNumeroCapituloSeleccionado] = useState<number>(1)
  const [vistaIeee, establecerVistaIeee] = useState<VistaCitasIEEE | null>(null)
  const [idAparicionSeleccionada, establecerIdAparicionSeleccionada] = useState<string | null>(null)
  const [listaEvidencias, establecerListaEvidencias] = useState<RevisionEvidenciaCita[]>([])
  const [cargandoEvidencias, establecerCargandoEvidencias] = useState(false)
  const refSolicitudEvidencia = useRef(0)
  const refSolicitudCitas = useRef(0)
  const refSolicitudVersionConjuntoDatos = useRef(0)
  const refSolicitudVersionReceta = useRef(0)

  // Estado general.
  const [cargando, establecerCargando] = useState(false)
  const [mensajeError, establecerMensajeError] = useState<string | null>(null)
  const [mensajeExito, establecerMensajeExito] = useState<string | null>(null)

// Cargar los conjuntos de datos al montar la pantalla.
  useEffect(() => {
    cargarConjuntosDatos()
  }, [idProyecto])

  const cargarConjuntosDatos = async () => {
    try {
      const listaLocal = await listarConjuntosDatos(idProyecto)
      establecerConjuntosDatos(listaLocal)
      if (listaLocal.length > 0 && !conjuntoDatosSeleccionado) {
        establecerConjuntoDatosSeleccionado(listaLocal[0])
        cargarVersionesConjuntoDatos(listaLocal[0].dataset_id)
      }
    } catch (errorCapturado) {
      establecerMensajeError(errorCapturado instanceof Error ? errorCapturado.message : String(errorCapturado))
    }
  }

  const cargarVersionesConjuntoDatos = async (idConjuntoDatos: string) => {
    const numeroSolicitud = ++refSolicitudVersionConjuntoDatos.current
    try {
      const versionesLocales = await listarVersionesConjuntoDatos(idProyecto, idConjuntoDatos)
      if (numeroSolicitud !== refSolicitudVersionConjuntoDatos.current) return
      establecerVersionesConjuntoDatos(versionesLocales)
      establecerNuevaEspecificacionReceta(especificacionRecetaPara(versionesLocales[versionesLocales.length - 1]))
      if (versionesLocales.length > 0) {
        cargarRecetasTabla(idConjuntoDatos, versionesLocales[versionesLocales.length - 1].version_no)
      }
    } catch {
      if (numeroSolicitud !== refSolicitudVersionConjuntoDatos.current) return
      establecerVersionesConjuntoDatos([])
      establecerNuevaEspecificacionReceta("")
    }
  }

  const cargarRecetasTabla = async (idConjuntoDatos: string, numeroVersion: number) => {
    try {
      const listaLocal = await listarRecetasTabla(idProyecto, idConjuntoDatos, numeroVersion)
      establecerRecetasTabla(listaLocal)
      if (listaLocal.length > 0) {
        establecerRecetaSeleccionada(listaLocal[0])
        cargarVersionesRecetaTabla(idConjuntoDatos, listaLocal[0].recipe_id)
      }
    } catch {
      establecerRecetasTabla([])
    }
  }

  const cargarVersionesRecetaTabla = async (idConjuntoDatos: string, idReceta: string) => {
    const numeroSolicitud = ++refSolicitudVersionReceta.current
    try {
      const versionesLocales = await listarVersionesRecetaTabla(idProyecto, idConjuntoDatos, idReceta)
      if (numeroSolicitud !== refSolicitudVersionReceta.current) return
      establecerVersionesReceta(versionesLocales)
      establecerNuevaEspecificacionFigura(versionesLocales.length ? especificacionFiguraPara(versionesLocales[versionesLocales.length - 1]) : "")
      establecerAceptarEntradaTruncada(false)
      if (versionesLocales.length > 0) {
        cargarFiguras(idConjuntoDatos, idReceta, versionesLocales[versionesLocales.length - 1].version_no)
      }
    } catch {
      if (numeroSolicitud !== refSolicitudVersionReceta.current) return
      establecerVersionesReceta([])
      establecerNuevaEspecificacionFigura("")
    }
  }

  const cargarFiguras = async (idConjuntoDatos: string, idReceta: string, tableVersionNo: number) => {
    try {
      const listaLocal = await listarFiguras(idProyecto, idConjuntoDatos, idReceta, tableVersionNo)
      establecerFiguras(listaLocal)
      if (listaLocal.length > 0) {
        establecerFiguraSeleccionada(listaLocal[0])
        cargarVersionesFigura(idConjuntoDatos, listaLocal[0].figure_id)
      }
    } catch {
      establecerFiguras([])
    }
  }

  const cargarVersionesFigura = async (idConjuntoDatos: string, idFigura: string) => {
    try {
      const versionesLocales = await listarVersionesFigura(idProyecto, idConjuntoDatos, idFigura)
      establecerVersionesFigura(versionesLocales)
    } catch {
      establecerVersionesFigura([])
    }
  }

  // Carga las citas IEEE al abrir esa pestaña o al cambiar de capítulo.
  useEffect(() => {
    if (pestanaActiva === "citas_docx" && subTabCitas === "citas") {
      cargarCitasIeee(numeroCapituloSeleccionado)
    }
  }, [pestanaActiva, subTabCitas, numeroCapituloSeleccionado, idProyecto])

  const cargarCitasIeee = async (numeroCapitulo: number) => {
    const numeroSolicitud = ++refSolicitudCitas.current
    refSolicitudEvidencia.current += 1
    establecerIdAparicionSeleccionada(null)
    establecerListaEvidencias([])
    establecerCargandoEvidencias(false)
    establecerVistaIeee(null)
    establecerCargando(true)
    establecerMensajeError(null)
    try {
      const vistaLocal = await obtenerCitasIEEECapitulo(idProyecto, numeroCapitulo)
      if (numeroSolicitud === refSolicitudCitas.current) establecerVistaIeee(vistaLocal)
    } catch (errorCapturado) {
      if (numeroSolicitud === refSolicitudCitas.current) {
        establecerMensajeError(errorCapturado instanceof Error ? errorCapturado.message : String(errorCapturado))
      }
    } finally {
      if (numeroSolicitud === refSolicitudCitas.current) establecerCargando(false)
    }
  }

  const cargarEvidenciaAparicion = async (idAparicion: string) => {
    const numeroSolicitud = ++refSolicitudEvidencia.current
    establecerIdAparicionSeleccionada(idAparicion)
    establecerListaEvidencias([])
    establecerCargandoEvidencias(true)
    establecerMensajeError(null)
    try {
      const revisiones = await listarEvidenciasCita(idProyecto, numeroCapituloSeleccionado, idAparicion)
      if (numeroSolicitud === refSolicitudEvidencia.current) establecerListaEvidencias(revisiones)
    } catch (errorCapturado) {
      if (numeroSolicitud === refSolicitudEvidencia.current) {
        establecerMensajeError(errorCapturado instanceof Error ? errorCapturado.message : "No se pudo consultar la evidencia de esta cita.")
      }
    } finally {
      if (numeroSolicitud === refSolicitudEvidencia.current) establecerCargandoEvidencias(false)
    }
  }

  const actualizarEvidenciaAparicion = async (idAparicion: string) => {
    const numeroSolicitud = ++refSolicitudEvidencia.current
    const revisiones = await listarEvidenciasCita(idProyecto, numeroCapituloSeleccionado, idAparicion)
    if (numeroSolicitud === refSolicitudEvidencia.current) establecerListaEvidencias(revisiones)
  }

  const manejarCargaConjuntoDatos = async (evento: React.FormEvent) => {
    evento.preventDefault()
    if (!puedeEscribir) return
    if (!archivoConjuntoDatos || !nombreConjuntoDatos.trim()) {
      establecerMensajeError("Debe ingresar el nombre del dataset y seleccionar un archivo.")
      return
    }

    establecerCargando(true)
    establecerMensajeError(null)
    establecerMensajeExito(null)

    const fd = new FormData()
    fd.append("name", nombreConjuntoDatos.trim())
    fd.append("description", descripcionConjuntoDatos.trim())
    fd.append("file", archivoConjuntoDatos)
    fd.append("idempotency_key", generarUuid())

    try {
      const respuestaAuxiliar = await crearConjuntoDatos(idProyecto, fd, tokenCsrf)
      establecerMensajeExito(`Conjunto de datos creado con éxito (Versión v${respuestaAuxiliar.version.version_no}).`)
      establecerNombreConjuntoDatos("")
      establecerDescripcionConjuntoDatos("")
      establecerArchivoConjuntoDatos(null)
      cargarConjuntosDatos()
    } catch (errorCapturado) {
      establecerMensajeError(errorCapturado instanceof Error ? errorCapturado.message : String(errorCapturado))
    } finally {
      establecerCargando(false)
    }
  }

  const manejarDescargaConjuntoDatos = async (idConjuntoDatos: string, numeroVersion: number) => {
    try {
      const { blob, filename } = await descargarArchivoConjuntoDatos(idProyecto, idConjuntoDatos, numeroVersion)
      iniciarDescargaBlob(blob, filename || `dataset-${idConjuntoDatos.slice(0, 8)}-v${numeroVersion}.csv`)
    } catch (errorCapturado) {
      establecerMensajeError(errorCapturado instanceof Error ? errorCapturado.message : String(errorCapturado))
    }
  }

  const manejarCreacionRecetaTabla = async () => {
    if (!puedeEscribir) return
    if (!conjuntoDatosSeleccionado || versionesConjuntoDatos.length === 0 || !nuevoNombreReceta.trim()) {
      establecerMensajeError("Seleccione un dataset y defina el nombre de la receta.")
      return
    }

    let especificacionProcesada: Record<string, unknown> = {}
    try {
      especificacionProcesada = JSON.parse(nuevaEspecificacionReceta)
    } catch {
      establecerMensajeError("La especificación de la receta debe ser un JSON válido.")
      return
    }
    const columnas = versionesConjuntoDatos[versionesConjuntoDatos.length - 1]?.column_names ?? []
    if (!especificacionProcesada || Array.isArray(especificacionProcesada) || typeof especificacionProcesada !== "object"
        || !Array.isArray(especificacionProcesada.columns) || especificacionProcesada.columns.length === 0
        || especificacionProcesada.columns.some((columna) => typeof columna !== "string" || !columnas.includes(columna))
        || typeof especificacionProcesada.limit !== "number" || !Number.isInteger(especificacionProcesada.limit)
        || especificacionProcesada.limit < 1 || especificacionProcesada.limit > 10000) {
      establecerMensajeError("La receta requiere columns con nombres del dataset y limit entre 1 y 10000.")
      return
    }

    establecerCargando(true)
    establecerMensajeError(null)
    establecerMensajeExito(null)

    const ultimaVersionConjuntoDatos = versionesConjuntoDatos[versionesConjuntoDatos.length - 1].version_no

    try {
      const respuestaAuxiliar = await crearRecetaTabla(
        idProyecto,
        conjuntoDatosSeleccionado.dataset_id,
        ultimaVersionConjuntoDatos,
        {
          name: nuevoNombreReceta.trim(),
          spec: especificacionProcesada,
          idempotency_key: generarUuid(),
        },
        tokenCsrf,
      )
      establecerMensajeExito(`Receta tabular creada con éxito (v${respuestaAuxiliar.version_no}).`)
      establecerNuevoNombreReceta("")
      cargarRecetasTabla(conjuntoDatosSeleccionado.dataset_id, ultimaVersionConjuntoDatos)
    } catch (errorCapturado) {
      establecerMensajeError(errorCapturado instanceof Error ? errorCapturado.message : String(errorCapturado))
    } finally {
      establecerCargando(false)
    }
  }

  const manejarCreacionFigura = async () => {
    if (!puedeEscribir) return
    if (!conjuntoDatosSeleccionado || !recetaSeleccionada || versionesReceta.length === 0 || !nuevoNombreFigura.trim()) {
      establecerMensajeError("Seleccione una receta tabular y defina el nombre de la figura.")
      return
    }

    let especificacionProcesada: Record<string, unknown> = {}
    try {
      especificacionProcesada = JSON.parse(nuevaEspecificacionFigura)
    } catch {
      establecerMensajeError("La especificación de la figura debe ser un JSON válido.")
      return
    }
    const tabla = versionesReceta[versionesReceta.length - 1]
    const keys = ["chart_type", "x_column", "y_column", "title", "x_label", "y_label", "alt_text"]
    if (!tabla || !especificacionProcesada || Array.isArray(especificacionProcesada) || typeof especificacionProcesada !== "object"
        || Object.keys(especificacionProcesada).length !== keys.length || keys.some((clave) => !(clave in especificacionProcesada))
        || !["BAR", "HORIZONTAL_BAR", "LINE", "SCATTER", "HISTOGRAM", "BOXPLOT", "PIE"].includes(String(especificacionProcesada.chart_type))
        || !tabla.result_columns.includes(String(especificacionProcesada.x_column))
        || !tabla.result_columns.includes(String(especificacionProcesada.y_column))
        || keys.slice(3).some((clave) => typeof especificacionProcesada[clave] !== "string" || !String(especificacionProcesada[clave]).trim())) {
      establecerMensajeError("La figura requiere un tipo válido, columnas x/y de la tabla, título, etiquetas y texto alternativo.")
      return
    }

    establecerCargando(true)
    establecerMensajeError(null)
    establecerMensajeExito(null)

    const ultimaVersionTabla = versionesReceta[versionesReceta.length - 1].version_no

    try {
      const respuestaAuxiliar = await crearFigura(
        idProyecto,
        conjuntoDatosSeleccionado.dataset_id,
        recetaSeleccionada.recipe_id,
        ultimaVersionTabla,
        {
          name: nuevoNombreFigura.trim(),
          spec: especificacionProcesada,
          idempotency_key: generarUuid(),
          accept_truncated_input: aceptarEntradaTruncada,
        },
        tokenCsrf,
      )
      establecerMensajeExito(`Figura científica generada con éxito (v${respuestaAuxiliar.version_no}).`)
      establecerNuevoNombreFigura("")
      cargarFiguras(conjuntoDatosSeleccionado.dataset_id, recetaSeleccionada.recipe_id, ultimaVersionTabla)
    } catch (errorCapturado) {
      establecerMensajeError(errorCapturado instanceof Error ? errorCapturado.message : String(errorCapturado))
    } finally {
      establecerCargando(false)
    }
  }

  const manejarExportacionBorrador = async () => {
    establecerCargando(true)
    establecerMensajeError(null)
    establecerMensajeExito(null)
    try {
      const nombre = await descargarBorradorDOCX(idProyecto)
      establecerMensajeExito(`Borrador descargado correctamente como '${nombre}'.`)
    } catch (errorCapturado) {
      establecerMensajeError(errorCapturado instanceof Error ? errorCapturado.message : String(errorCapturado))
    } finally {
      establecerCargando(false)
    }
  }

  const manejarExportacionCapituloAprobado = async () => {
    establecerCargando(true)
    establecerMensajeError(null)
    establecerMensajeExito(null)
    try {
      const nombre = await descargarCapituloAprobadoDOCX(idProyecto, numeroCapituloSeleccionado)
      establecerMensajeExito(`Capítulo ${numeroCapituloSeleccionado} aprobado descargado como '${nombre}'.`)
    } catch (errorCapturado) {
      establecerMensajeError(
        errorCapturado instanceof Error
          ? errorCapturado.message
          : `No se pudo descargar el capítulo ${numeroCapituloSeleccionado}. Verifica que haya sido aprobado formalmente por el asesor.`,
      )
    } finally {
      establecerCargando(false)
    }
  }

  return (
    <main className="conectado-pantalla artifacts-pantalla">
      <div className="editorial-page-header">
        <h1 className="editorial-page-title">Artefactos y Evidencia Visual</h1>
        <p className="editorial-page-sub">
          Genera tablas desde PDFs verificados, gráficos cuantitativos editables, diagramas sin código y audita tus citas y exportación DOCX ({nombreProyecto}).
        </p>
      </div>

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

      <div className="mensaje-informativo" style={{ marginBottom: "14px", padding: "10px 14px", borderRadius: "8px", background: "var(--ed-surface-alt)", border: "1px solid var(--ed-border)", fontSize: "12.5px", color: "var(--ed-text-secondary)" }}>
        <strong>Módulo cuantitativo opcional:</strong> úsalo solo si tu investigación procesa tablas CSV/XLSX o figuras estadísticas. Tu recorrido documental P01–P32 y redacción en el Editor funcionan sin necesidad de crear datasets aquí.
      </div>

      <div ref={refTabs} className="editorial-tabs" role="tablist" aria-label="Secciones de artefactos">
        <button
          type="button"
          className={`editorial-tab-btn ${pestanaActiva === "fuentes" ? "activo" : ""}`}
          onClick={() => establecerPestanaActiva("fuentes")}
        >
          <span className="material-symbols-outlined" style={{ fontSize: 16 }}>
            table_chart
          </span>
          Desde fuentes (IA)
        </button>
        <button
          type="button"
          className={`editorial-tab-btn ${pestanaActiva === "datos_graficos" ? "activo" : ""}`}
          onClick={() => establecerPestanaActiva("datos_graficos")}
        >
          <span className="material-symbols-outlined" style={{ fontSize: 16 }}>
            bar_chart
          </span>
          Datos y gráficos (CSV)
        </button>
        <button
          type="button"
          className={`editorial-tab-btn ${pestanaActiva === "diagramas" ? "activo" : ""}`}
          onClick={() => establecerPestanaActiva("diagramas")}
        >
          <span className="material-symbols-outlined" style={{ fontSize: 16 }}>
            account_tree
          </span>
          Diagramas visuales
        </button>
        <button
          type="button"
          className={`editorial-tab-btn ${pestanaActiva === "citas_docx" ? "activo" : ""}`}
          onClick={() => establecerPestanaActiva("citas_docx")}
        >
          <span className="material-symbols-outlined" style={{ fontSize: 16 }}>
            fact_check
          </span>
          Citas y DOCX
        </button>
      </div>

      {pestanaActiva === "datos_graficos" && (
        <div className="ed-segmented" role="group" aria-label="Subsecciones de datos y gráficos" style={{ marginBottom: "14px" }}>
          <button
            type="button"
            className={subTabDatos === "conjuntos_datos" ? "activo" : ""}
            onClick={() => establecerSubTabDatos("conjuntos_datos")}
          >
            Conjuntos de datos ({conjuntosDatos.length})
          </button>
          <button
            type="button"
            className={subTabDatos === "tablas" ? "activo" : ""}
            onClick={() => establecerSubTabDatos("tablas")}
          >
            Recetas tabulares ({recetasTabla.length})
          </button>
          <button
            type="button"
            className={subTabDatos === "figuras" ? "activo" : ""}
            onClick={() => establecerSubTabDatos("figuras")}
          >
            Figuras científicas ({figuras.length})
          </button>
        </div>
      )}

      {pestanaActiva === "citas_docx" && (
        <div className="ed-segmented" role="group" aria-label="Subsecciones de citas y exportación" style={{ marginBottom: "14px" }}>
          <button
            type="button"
            className={subTabCitas === "citas" ? "activo" : ""}
            onClick={() => establecerSubTabCitas("citas")}
          >
            Citas IEEE y Evidencia
          </button>
          <button
            type="button"
            className={subTabCitas === "exportacion" ? "activo" : ""}
            onClick={() => establecerSubTabCitas("exportacion")}
          >
            Exportación Word (.docx)
          </button>
        </div>
      )}

      {/* PESTAÑA 1: DATASETS */}
      {pestanaActiva === "datos_graficos" && subTabDatos === "conjuntos_datos" && (
        <div className="pestana-contenido conjuntos-datos-vista">
          {puedeEscribir && <div className="conjunto-datos-carga-tarjeta">
            <h3>Subir nuevo conjunto de datos de investigación</h3>
            <p className="campo-indicacion">
              Admite archivos estructurados (.csv, .xlsx) con datos experimentales o encuestas. Se preservan versiones inmutables y hashes SHA-256.
            </p>
            <form onSubmit={manejarCargaConjuntoDatos} className="formulario-cuadricula">
              <div className="formulario-grupo">
                <label>Nombre del conjunto de datos:</label>
                <input
                  type="text"
                  value={nombreConjuntoDatos}
                  onChange={(evento) => establecerNombreConjuntoDatos(evento.target.value)}
                  placeholder="Ej: Resultados_Experimento_Algoritmo_A"
                  required
                />
              </div>
              <div className="formulario-grupo">
                <label>Descripción:</label>
                <input
                  type="text"
                  value={descripcionConjuntoDatos}
                  onChange={(evento) => establecerDescripcionConjuntoDatos(evento.target.value)}
                  placeholder="Muestra de 100 ejecuciones con tiempos y consumo"
                />
              </div>
              <div className="formulario-grupo">
                <label>Archivo (.csv, .xlsx):</label>
                <input
                  type="file"
                  accept=".csv,.xlsx,.xls"
                  onChange={(evento) => establecerArchivoConjuntoDatos(evento.target.files?.[0] || null)}
                  required
                />
              </div>
              <div className="formulario-acciones">
                <button type="submit" className="boton-auxiliar-principal" disabled={cargando}>
                  {cargando ? <IndicadorCarga>Subiendo…</IndicadorCarga> : "Registrar conjunto de datos"}
                </button>
              </div>
            </form>
          </div>}

          <div className="conjuntos-datos-navegador-cuadricula">
            <div className="conjuntos-datos-barra-lateral">
              <h4>Conjuntos de datos registrados ({conjuntosDatos.length})</h4>
              {conjuntosDatos.length === 0 ? (
                <p className="vacio-indicacion">No hay datasets registrados en este proyecto.</p>
              ) : (
                <div className="conjuntos-datos-lista">
                  {conjuntosDatos.map((d) => (
                    <div
                      key={d.dataset_id}
                      className={`conjunto-datos-elemento ${conjuntoDatosSeleccionado?.dataset_id === d.dataset_id ? "seleccionado" : ""}`}
                      onClick={() => {
                        establecerConjuntoDatosSeleccionado(d)
                        refSolicitudVersionConjuntoDatos.current += 1
                        refSolicitudVersionReceta.current += 1
                        establecerVersionesConjuntoDatos([])
                        establecerRecetasTabla([])
                        establecerRecetaSeleccionada(null)
                        establecerVersionesReceta([])
                        establecerFiguras([])
                        establecerFiguraSeleccionada(null)
                        establecerVersionesFigura([])
                        establecerNuevaEspecificacionReceta("")
                        establecerNuevaEspecificacionFigura("")
                        void cargarVersionesConjuntoDatos(d.dataset_id)
                      }}
                    >
                      <strong>{d.name}</strong>
                      <small>v{d.current_version_no} · {new Date(d.created_at).toLocaleDateString()}</small>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="conjunto-datos-detalle-panel">
              {conjuntoDatosSeleccionado ? (
                <div>
                  <h4>{conjuntoDatosSeleccionado.name}</h4>
                  <p>{conjuntoDatosSeleccionado.description || "Sin descripción."}</p>

                  <h5>Historial de Versiones:</h5>
                  {versionesConjuntoDatos.length === 0 ? (
                    <p className="vacio-indicacion"><IndicadorCarga>Cargando versiones...</IndicadorCarga></p>
                  ) : (
                    <table className="datos-tabla">
                      <thead>
                        <tr>
                          <th>Versión</th>
                          <th>Archivo</th>
                          <th>Filas</th>
                          <th>Columnas</th>
                          <th>Hash SHA-256</th>
                          <th>Acciones</th>
                        </tr>
                      </thead>
                      <tbody>
                        {versionesConjuntoDatos.map((v) => (
                          <tr key={v.version_no}>
                            <td><strong>v{v.version_no}</strong></td>
                            <td>{v.original_filename}</td>
                            <td>{v.row_count}</td>
                            <td>
                              <span title={v.column_names.join(", ")}>
                                {v.column_names.length} columnas
                              </span>
                            </td>
                            <td><code>{v.file_sha256.slice(0, 10)}...</code></td>
                            <td>
                              <button
                                className="boton-auxiliar-secundario boton-auxiliar-pequeno"
                                onClick={() => manejarDescargaConjuntoDatos(conjuntoDatosSeleccionado.dataset_id, v.version_no)}
                              >
                                Descargar
                              </button>
                            </td>
                          </tr>
                        ))}
                      </tbody>
                    </table>
                  )}
                </div>
              ) : (
                <p className="vacio-indicacion">Selecciona un dataset de la lista izquierda.</p>
              )}
            </div>
          </div>
        </div>
      )}

      {/* PESTAÑA 2: RECETAS TABULARES */}
      {pestanaActiva === "datos_graficos" && subTabDatos === "tablas" && (
        <div className="pestana-contenido tablas-vista">
          {puedeEscribir && <div className="receta-creacion-tarjeta">
            <h3>Definir Receta Tabular Declarativa</h3>
            <p className="campo-indicacion">
              Crea tablas con columnas, filtros, orden y límite de filas. El backend no calcula agregaciones.
            </p>
            <div className="formulario-cuadricula">
              <div className="formulario-grupo">
                <label>Nombre de la Receta:</label>
                <input
                  type="text"
                  value={nuevoNombreReceta}
                  onChange={(evento) => establecerNuevoNombreReceta(evento.target.value)}
                  placeholder="Ej: Tabla_Comparativa_Métricas"
                />
              </div>
              {(() => {
                const versionDataset = versionesConjuntoDatos[versionesConjuntoDatos.length - 1]
                const columnasDisponibles = versionDataset?.column_names ?? []
                let specReceta: { columns: string[]; filters: unknown[]; sort: unknown[]; limit: number } = {
                  columns: columnasDisponibles,
                  filters: [],
                  sort: [],
                  limit: 50,
                }
                try {
                  const parsed = JSON.parse(nuevaEspecificacionReceta) as Partial<typeof specReceta>
                  if (parsed && typeof parsed === "object") {
                    specReceta = {
                      columns: Array.isArray(parsed.columns) ? parsed.columns : columnasDisponibles,
                      filters: Array.isArray(parsed.filters) ? parsed.filters : [],
                      sort: Array.isArray(parsed.sort) ? parsed.sort : [],
                      limit: typeof parsed.limit === "number" ? parsed.limit : 50,
                    }
                  }
                } catch {
                  // Usar valores por defecto del dataset
                }
                const actualizarReceta = (parcial: Partial<typeof specReceta>) => {
                  const siguiente = { ...specReceta, ...parcial }
                  establecerNuevaEspecificacionReceta(JSON.stringify(siguiente, null, 2))
                }
                return (
                  <>
                    <div className="formulario-grupo">
                      <label>Columnas a incluir ({specReceta.columns.length}/{columnasDisponibles.length}):</label>
                      {columnasDisponibles.length === 0 ? (
                        <small className="campo-indicacion">Selecciona un conjunto de datos con columnas.</small>
                      ) : (
                        <div style={{ display: "flex", flexWrap: "wrap", gap: "8px", paddingTop: "4px" }}>
                          {columnasDisponibles.map((col) => {
                            const activa = specReceta.columns.includes(col)
                            return (
                              <label key={col} className="ed-rubric-item" style={{ padding: "4px 10px" }}>
                                <input
                                  type="checkbox"
                                  checked={activa}
                                  onChange={() => {
                                    const siguientes = activa
                                      ? specReceta.columns.filter((c) => c !== col)
                                      : [...specReceta.columns, col]
                                    if (siguientes.length > 0) {
                                      actualizarReceta({ columns: siguientes })
                                    }
                                  }}
                                />
                                <span>{col}</span>
                              </label>
                            )
                          })}
                        </div>
                      )}
                    </div>
                    <div className="formulario-grupo">
                      <label htmlFor="recipe-limit-input">Máximo de filas:</label>
                      <input
                        id="recipe-limit-input"
                        type="number"
                        min={1}
                        max={100}
                        value={specReceta.limit}
                        onChange={(e) => {
                          const val = Math.max(1, Math.min(100, Number(e.target.value) || 1))
                          actualizarReceta({ limit: val })
                        }}
                      />
                    </div>
                  </>
                )
              })()}
              <div className="formulario-acciones">
                <button
                  className="boton-auxiliar-principal"
                  onClick={manejarCreacionRecetaTabla}
                  disabled={cargando || !conjuntoDatosSeleccionado || !nuevaEspecificacionReceta}
                >
                  {cargando ? <IndicadorCarga>Generando…</IndicadorCarga> : "Crear Receta Tabular"}
                </button>
              </div>
              {!nuevaEspecificacionReceta && conjuntoDatosSeleccionado && (
                <p className="campo-indicacion">El dataset necesita columnas y al menos una fila para crear una receta.</p>
              )}
            </div>
          </div>}

          <div className="tablas-navegador-cuadricula">
            <div className="tablas-barra-lateral">
              <h4>Recetas de este conjunto de datos ({recetasTabla.length})</h4>
              {recetasTabla.length === 0 ? (
                <p className="vacio-indicacion">No hay recetas tabulares para este dataset.</p>
              ) : (
                <div className="recipes-lista">
                  {recetasTabla.map((r) => (
                    <div
                      key={r.recipe_id}
                      className={`receta-elemento ${recetaSeleccionada?.recipe_id === r.recipe_id ? "seleccionado" : ""}`}
                      onClick={() => {
                        establecerRecetaSeleccionada(r)
                        refSolicitudVersionReceta.current += 1
                        establecerVersionesReceta([])
                        establecerFiguras([])
                        establecerFiguraSeleccionada(null)
                        establecerVersionesFigura([])
                        establecerNuevaEspecificacionFigura("")
                        if (conjuntoDatosSeleccionado) void cargarVersionesRecetaTabla(conjuntoDatosSeleccionado.dataset_id, r.recipe_id)
                      }}
                    >
                      <strong>{r.name}</strong>
                      <small>v{r.current_version_no}</small>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="tabla-detalle-panel">
              {recetaSeleccionada && versionesReceta.length > 0 ? (
                <div>
                  {(() => {
                    const ultimo = versionesReceta[versionesReceta.length - 1]
                    return (
                      <div>
                        <div className="tabla-encabezado-fila">
                          <h4>{ultimo.name} (v{ultimo.version_no})</h4>
                          <span className="insignia insignia-informacion">{ultimo.row_count} filas {ultimo.truncated ? "(truncadas)" : ""}</span>
                        </div>

                        <div className="tabla-vista-previa-caja">
                          <table className="datos-tabla">
                            <thead>
                              <tr>
                                {ultimo.result_columns.map((col) => (
                                  <th key={col}>{col}</th>
                                ))}
                              </tr>
                            </thead>
                            <tbody>
                              {ultimo.rows.slice(0, 15).map((fila, idx) => (
                                <tr key={idx}>
                                  {ultimo.result_columns.map((col) => (
                                    <td key={col}>{String(fila[col] ?? "")}</td>
                                  ))}
                                </tr>
                              ))}
                            </tbody>
                          </table>
                          {ultimo.rows.length > 15 && (
                            <small className="nota-truncada">Mostrando 15 de {ultimo.row_count} filas.</small>
                          )}
                        </div>

                        <div className="artefacto-incrustado-tarjeta">
                          <p className="campo-indicacion" style={{ margin: 0 }}>
                            Disponible para insertar directamente en el <strong>Editor</strong> mediante el botón <strong>+ Tabla</strong>.
                          </p>
                        </div>
                      </div>
                    )
                  })()}
                </div>
              ) : (
                <p className="vacio-indicacion">Selecciona una receta tabular para ver su contenido.</p>
              )}
            </div>
          </div>
        </div>
      )}

      {/* PESTAÑA 3: FIGURAS CIENTÍFICAS */}
      {pestanaActiva === "datos_graficos" && subTabDatos === "figuras" && (
        <div className="pestana-contenido figuras-vista">
          {puedeEscribir && <div className="figura-creacion-tarjeta">
            <h3>Generar Figura Científica</h3>
            <p className="campo-indicacion">
              Crea visualizaciones (barras, líneas, etc.) a partir de una receta tabular. El backend genera un archivo PNG inmutable con hash SHA-256 verificado.
            </p>
            <div className="formulario-cuadricula">
              <div className="formulario-grupo">
                <label>Título de la Figura:</label>
                <input
                  type="text"
                  value={nuevoNombreFigura}
                  onChange={(evento) => establecerNuevoNombreFigura(evento.target.value)}
                  placeholder="Ej: Comparativa_Tiempos_Ejecucion"
                />
              </div>
              {(() => {
                const ultimaReceta = versionesReceta[versionesReceta.length - 1]
                const cols = ultimaReceta?.result_columns ?? []
                const colsNum = cols.filter((c) => ultimaReceta?.rows.length && ultimaReceta.rows.every((f) => esNumeroFinito(f[c])))
                const colsY = colsNum.length > 0 ? colsNum : cols
                let spec: Record<string, string> = {
                  chart_type: "BAR",
                  x_column: cols[0] ?? "",
                  y_column: colsY[0] ?? "",
                  title: nuevoNombreFigura || "Figura tabular",
                  x_label: cols[0] ?? "",
                  y_label: colsY[0] ?? "",
                  alt_text: "",
                }
                try {
                  if (nuevaEspecificacionFigura.trim()) {
                    const parsed = JSON.parse(nuevaEspecificacionFigura) as Record<string, unknown>
                    spec = {
                      chart_type: String(parsed.chart_type || "BAR"),
                      x_column: String(parsed.x_column || cols[0] || ""),
                      y_column: String(parsed.y_column || colsY[0] || ""),
                      title: String(parsed.title || ""),
                      x_label: String(parsed.x_label || ""),
                      y_label: String(parsed.y_label || ""),
                      alt_text: String(parsed.alt_text || ""),
                    }
                  }
                } catch { /* fallback a valores por defecto */ }
                const actualizarSpec = (parcial: Partial<typeof spec>) => {
                  const siguiente = { ...spec, ...parcial }
                  if (!siguiente.alt_text?.trim()) {
                    siguiente.alt_text = `Gráfico ${siguiente.chart_type} de ${siguiente.y_label || siguiente.y_column} por ${siguiente.x_label || siguiente.x_column}`.trim()
                  }
                  establecerNuevaEspecificacionFigura(JSON.stringify(siguiente, null, 2))
                }
                return (
                  <>
                    <div className="formulario-grupo">
                      <label htmlFor="fig-chart-type">Tipo de gráfico:</label>
                      <select
                        id="fig-chart-type"
                        value={spec.chart_type}
                        onChange={(e) => actualizarSpec({ chart_type: e.target.value })}
                      >
                        <option value="BAR">Barras verticales (BAR)</option>
                        <option value="HORIZONTAL_BAR">Barras horizontales (HORIZONTAL_BAR)</option>
                        <option value="LINE">Líneas / tendencia (LINE)</option>
                        <option value="SCATTER">Dispersión X vs. Y (SCATTER)</option>
                        <option value="HISTOGRAM">Histograma de frecuencias (HISTOGRAM)</option>
                        <option value="BOXPLOT">Diagrama de caja y bigotes (BOXPLOT)</option>
                        <option value="PIE">Circular / sectores (PIE)</option>
                      </select>
                    </div>
                    {cols.length > 0 && (
                      <>
                        <div className="formulario-grupo">
                          <label htmlFor="fig-x-col">Columna Eje X:</label>
                          <select
                            id="fig-x-col"
                            value={spec.x_column}
                            onChange={(e) => actualizarSpec({ x_column: e.target.value, x_label: e.target.value })}
                          >
                            {cols.map((c) => <option key={c} value={c}>{c}</option>)}
                          </select>
                        </div>
                        <div className="formulario-grupo">
                          <label htmlFor="fig-y-col">Columna Eje Y (numérica):</label>
                          <select
                            id="fig-y-col"
                            value={spec.y_column}
                            onChange={(e) => actualizarSpec({ y_column: e.target.value, y_label: e.target.value })}
                          >
                            {colsY.map((c) => <option key={c} value={c}>{c}</option>)}
                          </select>
                        </div>
                      </>
                    )}
                    <div className="formulario-grupo">
                      <label htmlFor="fig-inner-title">Título interno del gráfico:</label>
                      <input
                        id="fig-inner-title"
                        type="text"
                        value={spec.title}
                        onChange={(e) => actualizarSpec({ title: e.target.value })}
                      />
                    </div>
                    <div className="formulario-grupo">
                      <label htmlFor="fig-x-label">Etiqueta Eje X:</label>
                      <input
                        id="fig-x-label"
                        type="text"
                        value={spec.x_label}
                        onChange={(e) => actualizarSpec({ x_label: e.target.value })}
                      />
                    </div>
                    <div className="formulario-grupo">
                      <label htmlFor="fig-y-label">Etiqueta Eje Y:</label>
                      <input
                        id="fig-y-label"
                        type="text"
                        value={spec.y_label}
                        onChange={(e) => actualizarSpec({ y_label: e.target.value })}
                      />
                    </div>
                  </>
                )
              })()}
              {versionesReceta[versionesReceta.length - 1]?.truncated && (
                <label className="campo-indicacion">
                  <input type="checkbox" checked={aceptarEntradaTruncada} onChange={(evento) => establecerAceptarEntradaTruncada(evento.target.checked)} />
                  Acepto que la figura use una tabla truncada.
                </label>
              )}
              {!nuevaEspecificacionFigura && recetaSeleccionada && (
                <p className="campo-indicacion">La tabla necesita filas y una columna numérica; para barras admite hasta 30 filas. Ajusta la receta si es necesario.</p>
              )}
              <div className="formulario-acciones">
                <button
                  className="boton-auxiliar-principal"
                  onClick={manejarCreacionFigura}
                  disabled={cargando || !recetaSeleccionada || !nuevaEspecificacionFigura || (versionesReceta[versionesReceta.length - 1]?.truncated && !aceptarEntradaTruncada)}
                >
                  {cargando ? <IndicadorCarga>Generando…</IndicadorCarga> : "Crear Figura"}
                </button>
              </div>
            </div>
          </div>}

          <div className="figuras-navegador-cuadricula">
            <div className="figuras-barra-lateral">
              <h4>Figuras ({figuras.length})</h4>
              {figuras.length === 0 ? (
                <p className="vacio-indicacion">No hay figuras generadas para esta receta.</p>
              ) : (
                <div className="figuras-lista">
                  {figuras.map((f) => (
                    <div
                      key={f.figure_id}
                      className={`figura-elemento ${figuraSeleccionada?.figure_id === f.figure_id ? "seleccionado" : ""}`}
                      onClick={() => {
                        establecerFiguraSeleccionada(f)
                        if (conjuntoDatosSeleccionado) cargarVersionesFigura(conjuntoDatosSeleccionado.dataset_id, f.figure_id)
                      }}
                    >
                      <strong>{f.name}</strong>
                      <small>v{f.current_version_no}</small>
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="figura-detalle-panel">
              {figuraSeleccionada && versionesFigura.length > 0 && conjuntoDatosSeleccionado ? (
                <div>
                  {(() => {
                    const ultimo = versionesFigura[versionesFigura.length - 1]
                    const urlVistaPrevia = obtenerURLVistaPreviaFigura(
                      idProyecto,
                      conjuntoDatosSeleccionado.dataset_id,
                      figuraSeleccionada.figure_id,
                      ultimo.version_no,
                    )
                    return (
                      <div>
                        <h4>{ultimo.name} (v{ultimo.version_no})</h4>
                        <div className="figura-vista-previa-caja">
                          <img
                            src={urlVistaPrevia}
                            alt={ultimo.name}
                            className="figura-imagen-vista-previa"
                            onError={(evento) => {
// Si falla la vista previa, mostrar un marcador de posición.
                              ;(evento.target as HTMLElement).style.display = "none"
                            }}
                          />
                        </div>
                        <div className="figura-meta">
                          <span>Dimensiones: {ultimo.image_width_px} × {ultimo.image_height_px} px</span>
                          <span>Hash: <code>{ultimo.output_sha256.slice(0, 16)}...</code></span>
                        </div>

                        <div className="artefacto-incrustado-tarjeta">
                          <p className="campo-indicacion" style={{ margin: 0 }}>
                            Disponible para insertar directamente en el <strong>Editor</strong> mediante el botón <strong>+ Figura</strong>.
                          </p>
                        </div>
                      </div>
                    )
                  })()}
                </div>
              ) : (
                <p className="vacio-indicacion">Selecciona una figura para ver su previsualización.</p>
              )}
            </div>
          </div>
        </div>
      )}

      {/* PESTAÑA 4: ASISTENTE DE ARTEFACTOS DESDE FUENTES PDF */}
      {pestanaActiva === "fuentes" && (
        <EstudioArtefactosFuentesIA
          idProyecto={idProyecto}
          puedeEscribir={puedeEscribir}
          tokenCsrf={tokenCsrf}
          alMaterializarTabla={cargarConjuntosDatos}
        />
      )}

      {/* PESTAÑA 5: DIAGRAMAS MERMAID CONFIGURABLES */}
      {pestanaActiva === "diagramas" && (
        <EstudioDiagramasMermaid
          idProyecto={idProyecto}
          nombreProyecto={nombreProyecto}
          puedeEscribir={puedeEscribir}
          tokenCsrf={tokenCsrf}
        />
      )}

      {/* PESTAÑA 5: CITAS IEEE Y EVIDENCIA */}
      {pestanaActiva === "citas_docx" && subTabCitas === "citas" && (
        <div className="pestana-contenido citas-vista">
          <div className="citas-encabezado-tarjeta">
            <div className="capitulo-selector-fila">
              <label htmlFor="chap-select">Seleccionar Capítulo para Vista IEEE:</label>
              <select
                id="chap-select"
                value={numeroCapituloSeleccionado}
                onChange={(evento) => establecerNumeroCapituloSeleccionado(Number(evento.target.value))}
              >
                {[1, 2, 3, 4, 5, 6, 7].map((numeroLocal) => (
                  <option key={numeroLocal} value={numeroLocal}>
                    Capítulo {numeroLocal}
                  </option>
                ))}
              </select>
              <button
                className="boton-auxiliar-secundario boton-auxiliar-pequeno"
                onClick={() => cargarCitasIeee(numeroCapituloSeleccionado)}
              >
                Actualizar Vista
              </button>
            </div>
            {vistaIeee?.notice && (
              <p className="institucional-aviso">
                ℹ <em>{vistaIeee.notice}</em>
              </p>
            )}
          </div>

          <div className="citas-cuerpo-cuadricula">
            <div className="referencias-panel">
              <h4>Referencias Numeradas IEEE ({vistaIeee?.references.length ?? 0})</h4>
              {!vistaIeee || vistaIeee.references.length === 0 ? (
                <p className="vacio-indicacion">No hay referencias registradas en este capítulo.</p>
              ) : (
                <div className="referencias-lista">
                  {vistaIeee.references.map((ref) => (
                    <div key={ref.number} className="referencia-elemento">
                      <div className="ref-encabezado">
                        <strong className="ref-numero">[{ref.number}]</strong>
                        <span
                          className={`insignia insignia-pequeno ${
                            ref.status === "METADATA_COMPLETE" ? "insignia-exito" : "insignia-advertencia"
                          }`}
                        >
                          {ref.status === "METADATA_COMPLETE" ? "Metadatos completos" : "Metadatos incompletos"}
                        </span>
                      </div>
                      <p className="ref-texto">{ref.ieee_text}</p>
                      {ref.missing_fields.length > 0 && (
                        <p className="faltante-campos-nota">
                          Campos pendientes para norma institucional: {ref.missing_fields.join(", ")}
                        </p>
                      )}
                    </div>
                  ))}
                </div>
              )}
            </div>

            <div className="apariciones-panel">
              <h4>Marcas de Citas en el Texto ({vistaIeee?.marks.length ?? 0})</h4>
              {!vistaIeee || vistaIeee.marks.length === 0 ? (
                <p className="vacio-indicacion">No hay anclas de citas en los párrafos de este capítulo.</p>
              ) : (
                <div className="marks-lista">
                  {vistaIeee.marks.map((marcaLocal, idx) => (
                    <div key={idx} className="marca-elemento">
                      <div className="marca-encabezado">
                        <strong>Cita {marcaLocal.citation_text}</strong>
                        <small>Bloque: <code>{marcaLocal.block_id.slice(0, 8)}</code> · Posición: {marcaLocal.position}</small>
                      </div>
                      {marcaLocal.occurrence_ids.map((idAparicion, indiceFuente) => (
                        <button
                          key={idAparicion}
                          className="boton-auxiliar-secundario boton-auxiliar-pequeno"
                          type="button"
                          onClick={() => void cargarEvidenciaAparicion(idAparicion)}
                        >
                          Auditar evidencia [{marcaLocal.numbers[indiceFuente]}]
                        </button>
                      ))}
                    </div>
                  ))}
                </div>
              )}

              {idAparicionSeleccionada && vistaIeee && (cargandoEvidencias
                ? <p className="vacio-indicacion"><IndicadorCarga>Consultando evidencia…</IndicadorCarga></p>
                : <PanelRevisionCitas key={idAparicionSeleccionada} idProyecto={idProyecto} numeroCapitulo={numeroCapituloSeleccionado}
                    idAparicion={idAparicionSeleccionada} vistaIeee={vistaIeee} revisiones={listaEvidencias}
                    puedeEscribir={puedeEscribir} puedeRevisar={!puedeEscribir} tokenCsrf={tokenCsrf}
                    alCambiarEvidencia={() => actualizarEvidenciaAparicion(idAparicionSeleccionada)}
                    alCambiarCita={() => cargarCitasIeee(numeroCapituloSeleccionado)} />)}
            </div>
          </div>
        </div>
      )}

      {/* PESTAÑA 5: EXPORTACIÓN WORD (.DOCX) */}
      {pestanaActiva === "citas_docx" && subTabCitas === "exportacion" && (
        <div className="pestana-contenido exportacion-vista">
          <div className="exportacion-tarjetas-cuadricula">
            <div className="exportacion-tarjeta borrador-tarjeta">
              <div className="tarjeta-insignia">Borrador General</div>
              <h3>Descargar Manuscrito Completo (.docx)</h3>
              <p>
                Genera un documento Word editable que compila las revisiones guardadas de todos los pasos recorridos en la tesis.
              </p>
              <ul className="especificacion-lista">
                <li>Formato institucional UTP / IEEE</li>
                <li>Tipografía Arial 11 pt, espaciado doble (2.0)</li>
                <li>Márgenes normativos: Izquierdo 3 cm, Inferior 3 cm, Superior 2.5 cm, Derecho 2.5 cm</li>
                <li>Encabezados estructurados por capítulo y títulos de pasos</li>
                <li>Tablas y figuras incrustadas desde artefactos v2</li>
              </ul>
              <button
                className="boton-auxiliar-principal boton-auxiliar-grande"
                onClick={manejarExportacionBorrador}
                disabled={cargando}
              >
                {cargando ? <IndicadorCarga>Generando documento…</IndicadorCarga> : "Descargar Borrador Completo (.docx)"}
              </button>
            </div>

            <div className="exportacion-tarjeta aprobado-tarjeta">
              <div className="tarjeta-insignia aprobado-insignia">Capítulo Aprobado</div>
              <h3>Descargar Capítulo Aprobado por Asesor (.docx)</h3>
              <p>
                Exporta la instantánea exacta congelada que fue aprobado formalmente por el asesor en la revisión académica.
              </p>
              <div className="formulario-grupo">
                <label>Seleccionar Capítulo:</label>
                <select
                  value={numeroCapituloSeleccionado}
                  onChange={(evento) => establecerNumeroCapituloSeleccionado(Number(evento.target.value))}
                >
                  {[1, 2, 3, 4, 5, 6, 7].map((numeroLocal) => (
                    <option key={numeroLocal} value={numeroLocal}>
                      Capítulo {numeroLocal}
                    </option>
                  ))}
                </select>
              </div>
              <p className="tarjeta-aviso">
                ℹ <em>Solo disponible para capítulos que cuenten con una instantánea en estado <strong>APPROVED</strong>. Los borradores en curso deben descargarse mediante la opción de borrador general.</em>
              </p>
              <button
                className="boton-auxiliar-exito boton-auxiliar-grande"
                onClick={manejarExportacionCapituloAprobado}
                disabled={cargando}
              >
                {cargando ? <IndicadorCarga>Descargando…</IndicadorCarga> : `Descargar Capítulo ${numeroCapituloSeleccionado} Aprobado (.docx)`}
              </button>
            </div>
          </div>
        </div>
      )}
    </main>
  )
}
