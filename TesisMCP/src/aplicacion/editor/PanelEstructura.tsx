import type { ArbolContenidoCapitulo, EstadoCapitulo, DocumentoFuente, TareaRecorrido } from "../../api/tipos"
import { Icono, InsigniaEstado } from "../base"
import { useIndicadorPestanas } from "../useIndicadorPestanas"
import { TITULOS_CAPITULO, etiquetaVerificacion } from "./etiquetas"
import { resolverMetadatosFuente } from "./fuentesCita"

/** Panel izquierdo del editor: navegación de capítulos del recorrido
 * publicado con sus pasos de metodología, y pestaña de fuentes reales. */
export function PanelEstructura({
  numerosCapitulo,
  numeroCapitulo,
  tareasRecorrido = [],
  onCambiarCapitulo,
  cargado,
  borrador,
  fuentes,
  pestana,
  alCambiarPestana,
}: {
  numerosCapitulo: number[]
  numeroCapitulo: number | null
  tareasRecorrido?: TareaRecorrido[]
  onCambiarCapitulo: (numero: number) => void
  cargado: { estado: EstadoCapitulo } | null
  borrador?: ArbolContenidoCapitulo | null
  fuentes: DocumentoFuente[] | null
  pestana: "estructura" | "fuentes"
  alCambiarPestana: (pestana: "estructura" | "fuentes") => void
}) {
  const refPestanas = useIndicadorPestanas<HTMLDivElement>(pestana)
  const encabezados = (borrador?.blocks ?? []).filter((b) => b.type === "heading")
  const progresoPorCodigo = new Map(
    (cargado?.estado.steps ?? []).map((s) => [s.step_code, s.status]),
  )
  const tareasCapitulo = (tareasRecorrido ?? []).filter((t) => t.chapter_no === numeroCapitulo)
  const pasosCapitulo =
    tareasCapitulo.length > 0
      ? tareasCapitulo.map((t) => ({
          code: t.task_id,
          title: t.title,
          status: progresoPorCodigo.get(t.task_id) ?? "PENDING",
          active: t.is_active,
        }))
      : (cargado?.estado.steps ?? []).map((s) => ({
          code: s.step_code,
          title: s.step_code,
          status: s.status,
          active: true,
        }))
  return (
    <aside className="editor-izquierda">
      <div ref={refPestanas} className="panel-pestanas panel-pestanas-deslizantes">
        <button
          className={pestana === "estructura" ? "activo" : ""}
          onClick={() => alCambiarPestana("estructura")}
        >
          Estructura
        </button>
        <button
          className={pestana === "fuentes" ? "activo" : ""}
          onClick={() => alCambiarPestana("fuentes")}
        >
          Fuentes {fuentes && <span>{fuentes.length}</span>}
        </button>
      </div>
      {pestana === "estructura" ? (
        <div className="esquema-arbol">
          <div className="esquema-progreso">
            <span>
              {numerosCapitulo.length} capítulos con pasos del recorrido
            </span>
          </div>
          {numerosCapitulo.map((n) => (
            <button
              key={n}
              className={n === numeroCapitulo ? "esquema-capitulo activo" : "esquema-capitulo"}
              onClick={() => onCambiarCapitulo(n)}
            >
              <Icono nombre="flecha" tamano={13} />
              <span>
                <b>Capítulo {n}</b>
                {TITULOS_CAPITULO[n] && <small className="esquema-subtitulo">{TITULOS_CAPITULO[n]}</small>}
              </span>
            </button>
          ))}
          {encabezados.length > 0 && (
            <div className="esquema-secciones">
              <small className="esquema-secciones-titulo">Secciones del borrador</small>
              {encabezados.map((enc) => (
                <button
                  key={enc.id}
                  type="button"
                  className={`esquema-seccion-item nivel-${"level" in enc ? enc.level : 2}`}
                  onClick={() => {
                    const destino = document.querySelector<HTMLElement>(`[data-block-id="${CSS.escape(enc.id)}"]`)
                    destino?.scrollIntoView({ behavior: "smooth", block: "center" })
                  }}
                >
                  {"text" in enc ? enc.text : ""}
                </button>
              ))}
            </div>
          )}
          {cargado && pasosCapitulo.length > 0 && (
            <div style={{ padding: "8px 10px", fontSize: "11px", color: "var(--ed-muted)", borderTop: "1px solid var(--ed-border)" }}>
              {pasosCapitulo.filter((p) => p.status === "COMPLETED").length}/{pasosCapitulo.length} pasos del capítulo completados
            </div>
          )}
        </div>
      ) : (
        <div className="fuentes-panel">
          {fuentes === null ? (
            <p className="aviso">No se pudo listar las fuentes del proyecto.</p>
          ) : fuentes.length === 0 ? (
            <p className="aviso">Aún no hay fuentes cargadas en el proyecto.</p>
          ) : (
            fuentes.map((f) => {
              const meta = resolverMetadatosFuente(f.source_id, fuentes)
              const subtitulo = meta.authors.length > 0
                ? meta.authors.join(", ")
                : f.original_filename || f.record_provider
              return (
                <label className="fuente-fila compact" key={f.source_id}>
                  <span className="pdf-icono">PDF</span>
                  <span className="fuente-copia">
                    <b>{meta.title}</b>
                    <small>{subtitulo}</small>
                    <InsigniaEstado punto={false}>{etiquetaVerificacion(f.verification_status)}</InsigniaEstado>
                  </span>
                </label>
              )
            })
          )}
        </div>
      )}
    </aside>
  )
}
