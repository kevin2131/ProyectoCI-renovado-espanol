import { useCallback, useEffect, useState } from "react"
import { ErrorAPI } from "../../api/cliente"
import { obtenerCitasIEEECapitulo, listarEvidenciasCita } from "../../api/capitulos"
import type { RevisionEvidenciaCita, VistaCitasIEEE } from "../../api/tipos"
import { IndicadorCarga } from "../base"
import PanelRevisionCitas from "../../funcionalidades/artefactos/PanelRevisionCitas"

export function PanelReemplazoCita({
  idProyecto, numeroCapitulo, tokenCsrf, puedeEscribir, puedeRevisar, activo, alNoAutorizado,
}: {
  idProyecto: string
  numeroCapitulo: number | null
  tokenCsrf: string
  puedeEscribir: boolean
  puedeRevisar: boolean
  activo: boolean
  alNoAutorizado: () => void
}) {
  const [vistaLocal, establecerVista] = useState<VistaCitasIEEE | null>(null)
  const [idAparicion, establecerIdAparicion] = useState("")
  const [revisiones, establecerRevisiones] = useState<RevisionEvidenciaCita[]>([])
  const [cargando, establecerCargando] = useState(false)
  const [errorLocal, establecerError] = useState<string | null>(null)

  const recargarLocal = useCallback(async () => {
    if (numeroCapitulo === null) return
    establecerCargando(true)
    establecerError(null)
    try {
      const siguiente = await obtenerCitasIEEECapitulo(idProyecto, numeroCapitulo)
      establecerVista(siguiente)
      const apariciones = (siguiente.marks ?? []).flatMap((marcaLocal) => marcaLocal.occurrence_ids ?? [])
      const siguienteAparicion = apariciones.includes(idAparicion) ? idAparicion : apariciones[0] ?? ""
      establecerIdAparicion(siguienteAparicion)
      establecerRevisiones(siguienteAparicion ? await listarEvidenciasCita(idProyecto, numeroCapitulo, siguienteAparicion) : [])
    } catch (causa) {
      if (causa instanceof ErrorAPI && causa.status === 401) alNoAutorizado()
      else establecerError(causa instanceof Error ? causa.message : "No se pudo cargar la revisión de citas.")
    } finally {
      establecerCargando(false)
    }
  }, [idProyecto, numeroCapitulo, idAparicion, alNoAutorizado])

  useEffect(() => {
    if (activo && numeroCapitulo !== null) void recargarLocal()
  }, [activo, recargarLocal])

  async function seleccionarAparicion(identificador: string) {
    establecerIdAparicion(identificador)
    if (numeroCapitulo === null || !identificador) { establecerRevisiones([]); return }
    establecerCargando(true)
    establecerError(null)
    try { establecerRevisiones(await listarEvidenciasCita(idProyecto, numeroCapitulo, identificador)) }
    catch (causa) {
      if (causa instanceof ErrorAPI && causa.status === 401) alNoAutorizado()
      else establecerError(causa instanceof Error ? causa.message : "No se pudo consultar la evidencia de la cita.")
    } finally { establecerCargando(false) }
  }

  if (!activo) return null
  if (numeroCapitulo === null) return <p className="aviso">Selecciona un capítulo con número.</p>
  const apariciones = (vistaLocal?.marks ?? []).flatMap((marcaLocal) => (marcaLocal.occurrence_ids ?? []).map((identificador, indice) => ({
    id: identificador, mark: marcaLocal, idFuente: (marcaLocal.source_ids ?? [])[indice] ?? "", number: (marcaLocal.numbers ?? [])[indice] ?? (marcaLocal.numbers ?? [])[0] ?? 1,
  })))

  return <div className="comentarios-lista">
    <div className="aviso">Las propuestas se comparan y se aplican solo tras una decisión explícita del tesista. La evaluación de evidencia del asesor se conserva en su historial.</div>
    {errorLocal && <div className="aviso aviso-error" role="alert">{errorLocal}</div>}
    {cargando && !vistaLocal && <p className="aviso" role="status"><IndicadorCarga>Cargando citas confirmadas…</IndicadorCarga></p>}
    {!cargando && vistaLocal && apariciones.length === 0 && <p className="aviso">No hay citas guardadas en la revisión actual de este capítulo.</p>}
    {apariciones.length > 0 && <label className="artefacto-selector">Cita a revisar
      <select value={idAparicion} onChange={(evento) => void seleccionarAparicion(evento.target.value)}>
        {apariciones.map((elemento) => <option key={elemento.id} value={elemento.id}>[{elemento.number}] · párrafo {elemento.mark.block_id.slice(0, 8)}… · {elemento.idFuente.slice(0, 8)}…</option>)}
      </select>
    </label>}
    {cargando && vistaLocal && <p className="aviso" role="status"><IndicadorCarga>Actualizando información…</IndicadorCarga></p>}
    {idAparicion && vistaLocal && !cargando && <PanelRevisionCitas
      key={`${numeroCapitulo}:${idAparicion}:${vistaLocal.document_revision_id}`}
      idProyecto={idProyecto} numeroCapitulo={numeroCapitulo} idAparicion={idAparicion}
      vistaIeee={vistaLocal} revisiones={revisiones} puedeEscribir={puedeEscribir} puedeRevisar={puedeRevisar}
      tokenCsrf={tokenCsrf} alCambiarEvidencia={recargarLocal} alCambiarCita={recargarLocal}
    />}
    <button type="button" className="texto-enlace" disabled={cargando} onClick={() => void recargarLocal()}>Actualizar revisión</button>
  </div>
}
