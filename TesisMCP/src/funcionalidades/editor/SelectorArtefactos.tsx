import { useEffect, useState } from "react"
import { IndicadorCarga } from "../../aplicacion/base"
import {
  listarConjuntosDatos, listarVersionesConjuntoDatos, listarRecetasTabla, listarVersionesRecetaTabla,
  listarFiguras, listarVersionesFigura,
} from "../../api/investigacion"
import type {
  ConjuntoDatosInvestigacion, VersionConjuntoDatosInvestigacion, RecetaTabla, VersionRecetaTabla,
  FiguraInvestigacion, VersionFiguraInvestigacion,
} from "../../api/tipos"

export type EleccionArtefacto =
  | { type: "data_table"; version: VersionRecetaTabla; caption: string }
  | { type: "figure"; version: VersionFiguraInvestigacion; caption: string }

type PropiedadesSelectorArtefactos = {
  idProyecto: string
  type: "data_table" | "figure"
  alSeleccionar: (eleccion: EleccionArtefacto) => void
  alCancelar: () => void
}

export default function SelectorArtefactos({ idProyecto, type, alSeleccionar, alCancelar }: PropiedadesSelectorArtefactos) {
  const [conjuntosDatos, establecerConjuntosDatos] = useState<ConjuntoDatosInvestigacion[]>([])
  const [idConjuntoDatos, establecerIdConjuntoDatos] = useState("")
  const [versionesConjuntoDatos, establecerVersionesConjuntoDatos] = useState<VersionConjuntoDatosInvestigacion[]>([])
  const [numeroVersionConjuntoDatos, establecerNumeroVersionConjuntoDatos] = useState(0)
  const [recetasLocales, establecerRecetas] = useState<RecetaTabla[]>([])
  const [idReceta, establecerIdReceta] = useState("")
  const [versionesTabla, establecerVersionesTabla] = useState<VersionRecetaTabla[]>([])
  const [idVersionTabla, establecerIdVersionTabla] = useState("")
  const [figuras, establecerFiguras] = useState<FiguraInvestigacion[]>([])
  const [idFigura, establecerIdFigura] = useState("")
  const [versionesFigura, establecerVersionesFigura] = useState<VersionFiguraInvestigacion[]>([])
  const [idVersionFigura, establecerIdVersionFigura] = useState("")
  const [leyenda, establecerLeyenda] = useState("")
  const [errorLocal, establecerError] = useState<string | null>(null)
  const [cargando, establecerCargando] = useState(false)

  useEffect(() => {
    let activo = true
    establecerCargando(true)
    establecerError(null)
    listarConjuntosDatos(idProyecto).then((elementosLocales) => {
      if (activo) establecerConjuntosDatos(elementosLocales)
    }).catch((causa) => {
      if (activo) establecerError(causa instanceof Error ? causa.message : "No se pudieron cargar los datasets.")
    }).finally(() => { if (activo) establecerCargando(false) })
    return () => { activo = false }
  }, [idProyecto])

  useEffect(() => {
    if (!idConjuntoDatos) return
    let activo = true
    establecerCargando(true)
    establecerError(null)
    listarVersionesConjuntoDatos(idProyecto, idConjuntoDatos).then((elementosLocales) => {
      if (activo) establecerVersionesConjuntoDatos(elementosLocales)
    }).catch((causa) => {
      if (activo) establecerError(causa instanceof Error ? causa.message : "No se pudieron cargar las versiones del dataset.")
    }).finally(() => { if (activo) establecerCargando(false) })
    return () => { activo = false }
  }, [idProyecto, idConjuntoDatos])

  useEffect(() => {
    if (!idConjuntoDatos || !numeroVersionConjuntoDatos) return
    let activo = true
    establecerCargando(true)
    establecerError(null)
    listarRecetasTabla(idProyecto, idConjuntoDatos, numeroVersionConjuntoDatos).then((elementosLocales) => {
      if (activo) establecerRecetas(elementosLocales)
    }).catch((causa) => {
      if (activo) establecerError(causa instanceof Error ? causa.message : "No se pudieron cargar las recetas.")
    }).finally(() => { if (activo) establecerCargando(false) })
    return () => { activo = false }
  }, [idProyecto, idConjuntoDatos, numeroVersionConjuntoDatos])

  useEffect(() => {
    if (!idConjuntoDatos || !idReceta) return
    let activo = true
    establecerCargando(true)
    establecerError(null)
    listarVersionesRecetaTabla(idProyecto, idConjuntoDatos, idReceta).then((elementosLocales) => {
      if (activo) establecerVersionesTabla(elementosLocales.filter((elemento) => elemento.dataset_version_no === numeroVersionConjuntoDatos))
    }).catch((causa) => {
      if (activo) establecerError(causa instanceof Error ? causa.message : "No se pudieron cargar las versiones de la tabla.")
    }).finally(() => { if (activo) establecerCargando(false) })
    return () => { activo = false }
  }, [idProyecto, idConjuntoDatos, numeroVersionConjuntoDatos, idReceta])

  const versionTabla = versionesTabla.find((elemento) => elemento.version_id === idVersionTabla)
  useEffect(() => {
    if (type !== "figure" || !idConjuntoDatos || !idReceta || !versionTabla) return
    let activo = true
    establecerCargando(true)
    establecerError(null)
    listarFiguras(idProyecto, idConjuntoDatos, idReceta, versionTabla.version_no).then((elementosLocales) => {
      if (activo) establecerFiguras(elementosLocales)
    }).catch((causa) => {
      if (activo) establecerError(causa instanceof Error ? causa.message : "No se pudieron cargar las figuras.")
    }).finally(() => { if (activo) establecerCargando(false) })
    return () => { activo = false }
  }, [idProyecto, idConjuntoDatos, idReceta, idVersionTabla, type])

  useEffect(() => {
    if (type !== "figure" || !idConjuntoDatos || !idFigura) return
    let activo = true
    establecerCargando(true)
    establecerError(null)
    listarVersionesFigura(idProyecto, idConjuntoDatos, idFigura).then((elementosLocales) => {
      if (activo) establecerVersionesFigura(elementosLocales.filter((elemento) => elemento.table_recipe_version_no === versionTabla?.version_no))
    }).catch((causa) => {
      if (activo) establecerError(causa instanceof Error ? causa.message : "No se pudieron cargar las versiones de la figura.")
    }).finally(() => { if (activo) establecerCargando(false) })
    return () => { activo = false }
  }, [idProyecto, idConjuntoDatos, idFigura, idVersionTabla, type])

  const versionFigura = versionesFigura.find((elemento) => elemento.version_id === idVersionFigura)
  const elegido = type === "data_table" ? versionTabla : versionFigura

  function insertar() {
    if (!elegido || !leyenda.trim() || cargando) return
    if (type === "data_table" && versionTabla) alSeleccionar({ type, version: versionTabla, caption: leyenda.trim() })
    if (type === "figure" && versionFigura) alSeleccionar({ type, version: versionFigura, caption: leyenda.trim() })
  }

  return <div className="recorrido-modal-fondo" role="presentation" onMouseDown={(evento) => {
    if (evento.target === evento.currentTarget) alCancelar()
  }}>
    <section className="recorrido-modal-tarjeta artefacto-selector" role="dialog" aria-modal="true" aria-label={type === "data_table" ? "Elegir tabla" : "Elegir figura"}>
      <h2>{type === "data_table" ? "Insertar tabla" : "Insertar figura"}</h2>
      <p>Elige una versión guardada. El editor tomará su identificador y hash del proyecto.</p>
      {errorLocal && <div className="capitulo-alerta" role="alert">{errorLocal}</div>}
      {cargando && <p role="status"><IndicadorCarga>Cargando versiones…</IndicadorCarga></p>}
      {!cargando && conjuntosDatos.length === 0 && <p>No hay datasets registrados en este proyecto.</p>}
      <label>Conjunto de datos
        <select value={idConjuntoDatos} onChange={(evento) => {
          establecerIdConjuntoDatos(evento.target.value); establecerNumeroVersionConjuntoDatos(0); establecerVersionesConjuntoDatos([])
          establecerIdReceta(""); establecerRecetas([]); establecerIdVersionTabla(""); establecerVersionesTabla([])
          establecerIdFigura(""); establecerFiguras([]); establecerIdVersionFigura(""); establecerVersionesFigura([]); establecerLeyenda("")
        }}>
          <option value="">Selecciona un dataset</option>
          {conjuntosDatos.map((elemento) => <option key={elemento.dataset_id} value={elemento.dataset_id}>{elemento.name}</option>)}
        </select>
      </label>
      {idConjuntoDatos && <label>Versión del dataset
        <select value={numeroVersionConjuntoDatos} onChange={(evento) => {
          establecerNumeroVersionConjuntoDatos(Number(evento.target.value)); establecerIdReceta(""); establecerRecetas([])
          establecerIdVersionTabla(""); establecerVersionesTabla([]); establecerIdFigura(""); establecerFiguras([])
          establecerIdVersionFigura(""); establecerVersionesFigura([]); establecerLeyenda("")
        }}>
          <option value={0}>Selecciona una versión</option>
          {versionesConjuntoDatos.map((elemento) => <option key={elemento.version_id} value={elemento.version_no}>v{elemento.version_no} · {elemento.original_filename}</option>)}
        </select>
      </label>}
      {!!numeroVersionConjuntoDatos && <label>Receta tabular
        <select value={idReceta} onChange={(evento) => {
          establecerIdReceta(evento.target.value); establecerIdVersionTabla(""); establecerVersionesTabla([])
          establecerIdFigura(""); establecerFiguras([]); establecerIdVersionFigura(""); establecerVersionesFigura([]); establecerLeyenda("")
        }}>
          <option value="">Selecciona una receta</option>
          {recetasLocales.map((elemento) => <option key={elemento.recipe_id} value={elemento.recipe_id}>{elemento.name}</option>)}
        </select>
      </label>}
      {idReceta && <label>Versión de la tabla
        <select value={idVersionTabla} onChange={(evento) => {
          establecerIdVersionTabla(evento.target.value); establecerIdFigura(""); establecerFiguras([])
          establecerIdVersionFigura(""); establecerVersionesFigura([])
          const elemento = versionesTabla.find((versionLocal) => versionLocal.version_id === evento.target.value)
          establecerLeyenda(type === "data_table" && elemento ? `Tabla. ${elemento.name}` : "")
        }}>
          <option value="">Selecciona una versión</option>
          {versionesTabla.map((elemento) => <option key={elemento.version_id} value={elemento.version_id}>v{elemento.version_no} · {elemento.name} · {elemento.row_count} filas</option>)}
        </select>
      </label>}
      {type === "figure" && versionTabla && <label>Figura
        <select value={idFigura} onChange={(evento) => {
          establecerIdFigura(evento.target.value); establecerIdVersionFigura(""); establecerVersionesFigura([]); establecerLeyenda("")
        }}>
          <option value="">Selecciona una figura</option>
          {figuras.map((elemento) => <option key={elemento.figure_id} value={elemento.figure_id}>{elemento.name}</option>)}
        </select>
      </label>}
      {type === "figure" && idFigura && <label>Versión de la figura
        <select value={idVersionFigura} onChange={(evento) => {
          establecerIdVersionFigura(evento.target.value)
          const elemento = versionesFigura.find((versionLocal) => versionLocal.version_id === evento.target.value)
          establecerLeyenda(elemento ? `Figura. ${elemento.name}` : "")
        }}>
          <option value="">Selecciona una versión</option>
          {versionesFigura.map((elemento) => <option key={elemento.version_id} value={elemento.version_id}>v{elemento.version_no} · {elemento.name}</option>)}
        </select>
      </label>}
      {elegido && <label>Leyenda
        <input value={leyenda} maxLength={500} onChange={(evento) => establecerLeyenda(evento.target.value)} />
      </label>}
      <div className="modal-acciones">
        <button className="boton boton-secundario" type="button" onClick={alCancelar}>Cancelar</button>
        <button className="boton boton-principal" type="button" disabled={!elegido || !leyenda.trim() || cargando} onClick={insertar}>Insertar en el borrador</button>
      </div>
    </section>
  </div>
}
