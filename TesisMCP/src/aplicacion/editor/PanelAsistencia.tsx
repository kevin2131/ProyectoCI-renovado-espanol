import { useState, type PointerEvent } from "react"
import { IndicadorCarga, InsigniaEstado } from "../base"
import { useIndicadorPestanas } from "../useIndicadorPestanas"
import type {
  ArbolContenidoCapitulo,
  BloqueCapitulo,
  ResumenInstantaneaCapituloAPI,
  ComentarioRevision,
  ContribucionApoyoProyecto,
  InformeCalidadCapitulo,
  DocumentoFuente,
} from "../../api/tipos"
import { InformeCalidad } from "./InformeCalidad"
import { PanelApoyosEditor } from "./PanelApoyosEditor"
import { PanelBorradorAsistido, type InsumoExternoBorrador } from "./PanelBorradorAsistido"
import { PanelDatosFigurasIA } from "./PanelDatosFigurasIA"
import { PanelEvidencia } from "./PanelEvidencia"
import { PanelIeee } from "./PanelIeee"
import { PanelPasajes } from "../fuentes/PanelPasajes"
import { PanelReemplazoCita } from "./PanelReemplazoCita"
import { limpiarSintaxisMarkdown } from "./textoEnriquecido"

export type PestañaDerecha =
  | "versiones"
  | "observaciones"
  | "apoyos"
  | "citas"
  | "evidencia"
  | "reemplazos"
  | "consulta"
  | "datos_figuras"
  | "asistente"

/** Panel derecho del editor consolidado en 4 pestañas limpias en 1 sola fila:
 * IA (Borrador IA / Buscar pasajes), Asesor (Observaciones), Apoyos y Calidad
 * (Informe de calidad, Versiones, Citas IEEE, Evidencia y Revisar citas). */
export function PanelAsistencia({
  pestana,
  alCambiarPestana,
  idProyecto,
  numeroCapitulo,
  borrador,
  tokenCsrf,
  esPropietario,
  esAsesor,
  instantaneas,
  cargandoVersion,
  alAbrirVersion,
  comentarios,
  abiertas,
  resolviendoId,
  puedeResolver,
  alResolver,
  alNoAutorizado,
  versionEstado,
  alRecargarDocumento,
  alCambiarVersionEstado,
  tieneRevisionCanonica = true,
  insumoExterno,
  alLimpiarInsumoExterno,
  alAtenderObservacionConIA,
  alInsertarAporteEnCapitulo,
  alUsarAporteComoInsumoIA,
  revisionId,
  congeladoCalidad,
  fuentes,
  alInsertarBloque,
  alAbrirEstudioCompleto,
  redimensionando,
  alIniciarRedimension,
  alRestaurarAncho,
}: {
  pestana: PestañaDerecha
  alCambiarPestana: (pestana: PestañaDerecha) => void
  idProyecto: string
  numeroCapitulo: number | null
  borrador: ArbolContenidoCapitulo | null
  tokenCsrf: string
  esPropietario: boolean
  esAsesor: boolean
  instantaneas: ResumenInstantaneaCapituloAPI[]
  cargandoVersion: boolean
  alAbrirVersion: (idInstantanea: string) => void
  comentarios: ComentarioRevision[]
  abiertas: number
  resolviendoId: number | null
  puedeResolver: boolean
  alResolver: (c: ComentarioRevision) => void
  alNoAutorizado: () => void
  versionEstado: number
  alRecargarDocumento: () => void
  alCambiarVersionEstado?: (nuevaVersion: number) => void
  tieneRevisionCanonica?: boolean
  insumoExterno?: InsumoExternoBorrador | null
  alLimpiarInsumoExterno?: () => void
  alAtenderObservacionConIA?: (c: ComentarioRevision) => void
  alInsertarAporteEnCapitulo?: (aporte: ContribucionApoyoProyecto) => void
  alUsarAporteComoInsumoIA?: (aporte: ContribucionApoyoProyecto) => void
  revisionId?: string | null
  congeladoCalidad?: InformeCalidadCapitulo | null
  fuentes?: DocumentoFuente[] | null
  alInsertarBloque?: (bloque: BloqueCapitulo) => void
  alAbrirEstudioCompleto?: () => void
  redimensionando?: boolean
  alIniciarRedimension?: (evento: PointerEvent<HTMLDivElement>) => void
  alRestaurarAncho?: () => void
}) {
  const [subCalidad, establecerSubCalidad] = useState<"informe" | "versiones" | "citas" | "evidencia" | "reemplazos">("informe")

  const grupoActivo: "ia" | "asesor" | "apoyos" | "calidad" =
    pestana === "asistente" || pestana === "consulta" || pestana === "datos_figuras"
      ? "ia"
      : pestana === "observaciones"
        ? "asesor"
        : pestana === "apoyos"
          ? "apoyos"
          : "calidad"

  const vistaCalidadActiva =
    pestana === "versiones"
      ? subCalidad === "informe"
        ? "informe"
        : "versiones"
      : pestana === "citas" || pestana === "evidencia" || pestana === "reemplazos"
        ? pestana
        : subCalidad
  const refPestanasIA = useIndicadorPestanas<HTMLDivElement>(pestana)
  const refPestanasCalidad = useIndicadorPestanas<HTMLDivElement>(vistaCalidadActiva)

  return (
    <aside className="editor-derecha">
      {alIniciarRedimension && (
        <div
          className={`editor-divisor-derecho ${redimensionando ? "activo" : ""}`}
          role="separator"
          aria-orientation="vertical"
          aria-label="Ajustar ancho del panel derecho"
          title="Arrastra para ajustar el ancho (doble clic para restaurar)"
          onPointerDown={alIniciarRedimension}
          onDoubleClick={alRestaurarAncho}
        />
      )}
      {/* 4 pestañas limpias en 1 sola fila */}
      <div style={{ padding: "10px 12px 8px", borderBottom: "1px solid var(--ed-border)" }}>
        <div className="ed-segmented" style={{ width: "100%", justifyContent: "space-between" }}>
          <button
            type="button"
            className={grupoActivo === "ia" ? "activo" : ""}
            style={{ flex: 1 }}
            onClick={() => alCambiarPestana("asistente")}
          >
            IA
          </button>
          <button
            type="button"
            className={grupoActivo === "asesor" ? "activo" : ""}
            style={{ flex: 1 }}
            onClick={() => alCambiarPestana("observaciones")}
          >
            Asesor{abiertas > 0 ? ` (${abiertas})` : ""}
          </button>
          <button
            type="button"
            className={grupoActivo === "apoyos" ? "activo" : ""}
            style={{ flex: 1 }}
            onClick={() => alCambiarPestana("apoyos")}
          >
            Apoyos
          </button>
          <button
            type="button"
            className={grupoActivo === "calidad" ? "activo" : ""}
            style={{ flex: 1 }}
            onClick={() => {
              establecerSubCalidad("informe")
              alCambiarPestana("versiones")
            }}
          >
            Calidad
          </button>
        </div>
      </div>

      {grupoActivo === "ia" && (
        <>
          <div ref={refPestanasIA} className="ia-subtabs" role="tablist" aria-label="Subsecciones de IA">
            <button
              type="button"
              role="tab"
              aria-selected={pestana === "asistente"}
              className={`ia-subtab ${pestana === "asistente" ? "activo" : ""}`}
              onClick={() => alCambiarPestana("asistente")}
            >
              Borrador IA
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={pestana === "consulta"}
              className={`ia-subtab ${pestana === "consulta" ? "activo" : ""}`}
              onClick={() => alCambiarPestana("consulta")}
            >
              Pasajes
            </button>
            <button
              type="button"
              role="tab"
              aria-selected={pestana === "datos_figuras"}
              className={`ia-subtab ${pestana === "datos_figuras" ? "activo" : ""}`}
              onClick={() => alCambiarPestana("datos_figuras")}
            >
              Artefactos
            </button>
          </div>
          {pestana === "consulta" ? (
            <PanelPasajes
              idProyecto={idProyecto}
              tokenCsrf={tokenCsrf}
              alNoAutorizado={alNoAutorizado}
              puedeVincular={esPropietario}
              puedeRevisar={esAsesor}
              fuentes={fuentes ?? undefined}
            />
          ) : pestana === "datos_figuras" ? (
            <PanelDatosFigurasIA
              idProyecto={idProyecto}
              tokenCsrf={tokenCsrf}
              puedeEscribir={esPropietario}
              fuentes={fuentes ?? undefined}
              alInsertarBloque={alInsertarBloque}
              alAbrirEstudioCompleto={alAbrirEstudioCompleto}
            />
          ) : (
            <PanelBorradorAsistido
              idProyecto={idProyecto}
              numeroCapitulo={numeroCapitulo}
              tokenCsrf={tokenCsrf}
              puedeEscribir={esPropietario}
              versionEstado={versionEstado}
              alRecargarDocumento={alRecargarDocumento}
              alCambiarVersionEstado={alCambiarVersionEstado}
              alNoAutorizado={alNoAutorizado}
              insumoExterno={insumoExterno}
              alLimpiarInsumoExterno={alLimpiarInsumoExterno}
            />
          )}
        </>
      )}

      {grupoActivo === "apoyos" && (
        <PanelApoyosEditor
          idProyecto={idProyecto}
          puedeEscribir={esPropietario}
          alInsertarEnCapitulo={(aporte) => alInsertarAporteEnCapitulo?.(aporte)}
          alUsarComoInsumoIA={(aporte) => alUsarAporteComoInsumoIA?.(aporte)}
        />
      )}

      {grupoActivo === "calidad" && (
        <>
          <div ref={refPestanasCalidad} className="ia-subtabs" role="tablist" aria-label="Subsecciones de Calidad">
            {(
              [
                { id: "informe", etiqueta: "Informe", tab: "versiones" as const },
                { id: "versiones", etiqueta: `Versiones (${instantaneas.length})`, tab: "versiones" as const },
                { id: "citas", etiqueta: "Citas IEEE", tab: "citas" as const },
                { id: "evidencia", etiqueta: "Evidencia", tab: "evidencia" as const },
                { id: "reemplazos", etiqueta: "Revisar citas", tab: "reemplazos" as const },
              ] as const
            ).map((item) => (
              <button
                key={item.id}
                type="button"
                role="tab"
                aria-selected={vistaCalidadActiva === item.id}
                className={`ia-subtab ${vistaCalidadActiva === item.id ? "activo" : ""}`}
                onClick={() => {
                  establecerSubCalidad(item.id)
                  alCambiarPestana(item.tab)
                }}
              >
                {item.etiqueta}
              </button>
            ))}
          </div>

          {vistaCalidadActiva === "informe" ? (
            <div style={{ padding: "10px 12px", overflowY: "auto" }}>
              {numeroCapitulo !== null ? (
                <InformeCalidad
                  idProyecto={idProyecto}
                  numeroCapitulo={numeroCapitulo}
                  revisionId={revisionId}
                  tokenCsrf={tokenCsrf}
                  congelado={congeladoCalidad}
                />
              ) : (
                <p className="aviso">Selecciona un capítulo para consultar su informe de calidad.</p>
              )}
            </div>
          ) : vistaCalidadActiva === "citas" ? (
            <PanelIeee
              idProyecto={idProyecto}
              numeroCapitulo={numeroCapitulo}
              activa={vistaCalidadActiva === "citas"}
              tieneRevisionCanonica={tieneRevisionCanonica}
              alNoAutorizado={alNoAutorizado}
            />
          ) : vistaCalidadActiva === "evidencia" ? (
            <PanelEvidencia
              idProyecto={idProyecto}
              numeroCapitulo={numeroCapitulo}
              tokenCsrf={tokenCsrf}
              activa={vistaCalidadActiva === "evidencia"}
              borrador={borrador}
              esPropietario={esPropietario}
              esAsesor={esAsesor}
              alNoAutorizado={alNoAutorizado}
            />
          ) : vistaCalidadActiva === "reemplazos" ? (
            <PanelReemplazoCita
              idProyecto={idProyecto}
              numeroCapitulo={numeroCapitulo}
              tokenCsrf={tokenCsrf}
              puedeEscribir={esPropietario}
              puedeRevisar={esAsesor}
              activo={vistaCalidadActiva === "reemplazos"}
              alNoAutorizado={alNoAutorizado}
            />
          ) : (
            <div className="fuentes-panel">
              {cargandoVersion ? (
                <p className="aviso" role="status"><IndicadorCarga>Cargando versión…</IndicadorCarga></p>
              ) : instantaneas.length === 0 ? (
                <p className="aviso">
                  Este capítulo no tiene versiones enviadas. Las versiones (snapshots) se crean al enviar el capítulo a revisión.
                </p>
              ) : (
                instantaneas.map((s) => (
                  <button
                    className="capitulo-fila"
                    key={s.id}
                    onClick={() => alAbrirVersion(s.id)}
                    title="Ver el contenido de esta versión"
                  >
                    <span className="capitulo-numero">{s.snapshot_no}</span>
                    <div>
                      <strong>Instantánea #{s.snapshot_no} · v{s.document_revision_no ?? s.format_version}</strong>
                      <small className="version-sha">
                        SHA {s.payload_sha256.slice(0, 12)}… · {new Date(s.created_at).toLocaleString()}
                      </small>
                    </div>
                  </button>
                ))
              )}
            </div>
          )}
        </>
      )}

      {grupoActivo === "asesor" && (
        <div className="comentarios-lista">
          {comentarios.length === 0 ? (
            <p className="aviso">No hay observaciones registradas para este capítulo.</p>
          ) : (
            comentarios.map((c) => (
              <article
                className={`asesor-comentario ${c.status === "RESOLVED" ? "resuelto" : ""}`}
                key={`${c.comment_id}:${c.snapshot_id ?? "base"}`}
              >
                <div className="comentario-encabezado">
                  <div className="avatar asesor-avatar">{c.author.slice(0, 2).toUpperCase()}</div>
                  <div>
                    <b>{c.author}</b>
                    <span>{new Date(c.created_at).toLocaleString()}</span>
                  </div>
                  <InsigniaEstado punto={false}>{c.status === "OPEN" ? "Pendiente" : "Resuelta"}</InsigniaEstado>
                </div>
                <p>{c.body}</p>
                {c.selected_text && <div className="anclado-cita">«{limpiarSintaxisMarkdown(c.selected_text)}»</div>}
                {c.status === "OPEN" && (puedeResolver || (esPropietario && alAtenderObservacionConIA)) && (
                  <div className="comentario-acciones" style={{ display: "flex", gap: "8px", flexWrap: "wrap" }}>
                    {esPropietario && alAtenderObservacionConIA && (
                      <button type="button" className="texto-enlace" onClick={() => alAtenderObservacionConIA(c)}>
                        Atender con IA
                      </button>
                    )}
                    {puedeResolver && (
                      <button
                        className="texto-enlace"
                        disabled={resolviendoId !== null}
                        onClick={() => alResolver(c)}
                      >
                        {resolviendoId === c.comment_id ? "Marcando…" : "Marcar como atendida"}
                      </button>
                    )}
                  </div>
                )}
              </article>
            ))
          )}
          {!puedeResolver && comentarios.length > 0 && (
            <small className="version-sha">
              Las observaciones las crea y las resuelve el asesor del proyecto.
            </small>
          )}
        </div>
      )}
    </aside>
  )
}
