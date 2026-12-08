import { useEffect, useRef, useState } from "react"
import type {
  ProyectoPanelAsesor,
  DetalleInstantaneaCapituloAPI,
  ResumenInstantaneaCapituloAPI,
  EstadoCapitulo,
  ComentarioRevision,
} from "../../api/tipos"
import { Icono, IndicadorCarga } from "../base"
import { calcularAnclaje, type Anclaje } from "./anclaje"
import { useCargaRevision } from "./carga"
import { ComentariosMarginales } from "./ComentariosMarginales"
import { DocumentoRevision } from "./DocumentoRevision"
import { PanelVersionesAsesor } from "./PanelVersionesAsesor"
import { EncabezadoRevision } from "./EncabezadoRevision"
import {
  abrirVersionEnviada,
  decidirCapitulo,
  registrarObservacion,
  resolverComentarioAsesor,
  type ContextoRevision,
} from "./acciones"

/** Revisión del asesor sobre una versión concreta del capítulo: historial de
 * versiones, documento con anclaje por selección y decisiones (cambiar /
 * aprobar / reabrir). El estado y las acciones enlazadas viven aquí; la
 * lógica de red vive en carga.ts y acciones.ts, y el JSX en los subcomponentes. */
export function RevisionAsesor({
  sel,
  tokenCsrf,
  alNoAutorizado,
  alPerderAcceso,
  alActualizarCsrf,
  alVolver,
  alRefrescar,
}: {
  sel: ProyectoPanelAsesor
  tokenCsrf: string
  alNoAutorizado: () => void
  alPerderAcceso: () => void
  alActualizarCsrf: () => Promise<void>
  alVolver: () => void
  alRefrescar: () => Promise<void>
}) {
  const [capituloNo, establecerCapituloNo] = useState<number>(sel.chapters[0]?.chapter_no ?? 1)
  const [estado, establecerEstado] = useState<EstadoCapitulo | null>(null)
  const [instantaneas, establecerInstantaneas] = useState<ResumenInstantaneaCapituloAPI[]>([])
  const [detalle, establecerDetalle] = useState<DetalleInstantaneaCapituloAPI | null>(null)
  const [comentarios, establecerComentarios] = useState<ComentarioRevision[]>([])
  const [anclaje, establecerAnclaje] = useState<Anclaje | null>(null)
  const [cargandoDatos, establecerCargandoDatos] = useState(true)
  const [procesando, establecerProcesando] = useState<string | null>(null)
  const [errorLocal, establecerError] = useState<string | null>(null)
  const [aviso, establecerAviso] = useState<string | null>(null)
  const [motivo, establecerMotivo] = useState("")
  const [versionAbierta, establecerVersionAbierta] = useState(true)
  const textoRef = useRef<HTMLDivElement | null>(null)
  const secuencia = useRef(0)

  const { cargar } = useCargaRevision({
    idProyecto: sel.project_id,
    alNoAutorizado,
    alPerderAcceso,
    secuencia,
    establecerEstado: establecerEstado,
    establecerInstantaneas: establecerInstantaneas,
    establecerComentarios: establecerComentarios,
    establecerDetalle: establecerDetalle,
    establecerAnclaje: establecerAnclaje,
    establecerCargandoDatos: establecerCargandoDatos,
    establecerError: establecerError,
    establecerAviso: establecerAviso,
  })

  useEffect(() => {
    void cargar(capituloNo)
  }, [capituloNo, cargar])

  function capturarAnclaje() {
    if (!detalle || !textoRef.current) return
    const resultado = calcularAnclaje(detalle, textoRef.current)
    if (resultado.error) {
      establecerError(resultado.error)
      return
    }
    if (resultado.anclaje) {
      establecerAnclaje(resultado.anclaje)
      establecerError(null)
    }
  }

  // Contexto del render vigente para las acciones (mismos valores que un
  // cierre en línea del render actual).
  const contexto: ContextoRevision = {
    idProyecto: sel.project_id,
    capituloNo,
    tokenCsrf,
    procesando,
    motivo,
    anclaje,
    establecerEstado: establecerEstado,
    establecerDetalle: establecerDetalle,
    establecerComentarios: establecerComentarios,
    establecerAnclaje: establecerAnclaje,
    establecerProcesando: establecerProcesando,
    establecerError: establecerError,
    establecerAviso: establecerAviso,
    establecerMotivo: establecerMotivo,
    alNoAutorizado: alNoAutorizado,
    alPerderAcceso: alPerderAcceso,
    alActualizarCsrf: alActualizarCsrf,
    alRefrescar,
  }

  const abiertas = comentarios.filter((c) => c.status === "OPEN").length

  if (cargandoDatos) {
    return (
      <main className="pagina">
        <div className="estado-pantalla" role="status"><IndicadorCarga>Cargando la revisión del proyecto…</IndicadorCarga></div>
      </main>
    )
  }

  return (
    <main className="pagina revision-pagina">
      <EncabezadoRevision
        estado={estado}
        capituloNo={capituloNo}
        nombreProyecto={sel.project_name}
        procesando={procesando}
        hayObservacionesAbiertas={abiertas > 0}
        motivo={motivo}
        onMotivo={establecerMotivo}
        onVolver={alVolver}
        onDecidir={(accion) => void decidirCapitulo(contexto, accion)}
      />

      {errorLocal && <div className="aviso aviso-error" role="alert">{errorLocal}</div>}
      {aviso && <div className="aviso" role="status">{aviso}</div>}

      <div className="revision-barra-herramientas">
        <label style={{ display: "inline-flex", gap: 8, alignItems: "center" }}>
          Capítulo
          <select value={capituloNo} onChange={(evento) => establecerCapituloNo(Number(evento.target.value))}>
            {sel.chapters.map((c) => (
              <option key={c.chapter_no} value={c.chapter_no}>Capítulo {c.chapter_no}</option>
            ))}
          </select>
        </label>
        <span className="barra-herramientas-separador" />
        <button onClick={() => establecerVersionAbierta(!versionAbierta)}>
          <Icono nombre="documento" tamano={16} /> Historial de versiones
        </button>
        <span className="abierto-comentarios">
          <span />{abiertas} observaciones abiertas
        </span>
      </div>

      <div className="revision-espacio-trabajo">
        {versionAbierta && (
          <PanelVersionesAsesor
            instantaneas={instantaneas}
            detalleId={detalle?.id ?? null}
            procesando={procesando}
            onAbrir={(s) => void abrirVersionEnviada(contexto, s)}
          />
        )}

        <DocumentoRevision
          detalle={detalle}
          anclaje={anclaje}
          motivo={motivo}
          onMotivo={establecerMotivo}
          procesando={procesando}
          textoRef={textoRef}
          onCapturarAnclaje={capturarAnclaje}
          onRegistrarObservacion={() => void registrarObservacion(contexto)}
          onCancelarAnclaje={() => { establecerAnclaje(null); establecerMotivo("") }}
        />

        <ComentariosMarginales
          comentarios={comentarios}
          abiertas={abiertas}
          procesando={procesando}
          onResolver={(c) => void resolverComentarioAsesor(contexto, c)}
        />
      </div>
    </main>
  )
}
