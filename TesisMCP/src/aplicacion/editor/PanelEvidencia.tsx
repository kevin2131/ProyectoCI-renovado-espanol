import { useRef } from "react"
import type { ArbolContenidoCapitulo, ExtractoFuente } from "../../api/tipos"
import { utf16APuntosCodigo } from "./citas"
import { opcionesDeEvidencia, useEvidencia } from "./evidencia"
import { Boton, IndicadorCarga } from "../base"

/**
 * Pestaña «Evidencia» del panel derecho: vincula una afirmación del párrafo
 * citado con un pasaje real de la fuente citada (candidato CANDIDATE) y
 * muestra el historial de evaluaciones. La afirmación se selecciona con el
 * cursor sobre el texto del párrafo y el rango del pasaje sobre su texto;
 * los offsets se convierten a puntos de código Unicode (regla del backend).
 * Crear candidato: solo propietario (owner_only en citation_evidence.py).
 * Decidir (SUPPORTS/CONTRADICTS/UNRELATED/INSUFFICIENT): solo asesor.
 */
export function PanelEvidencia({
  idProyecto,
  numeroCapitulo,
  tokenCsrf,
  activa,
  borrador,
  esPropietario,
  esAsesor,
  alNoAutorizado,
}: {
  idProyecto: string
  numeroCapitulo: number | null
  tokenCsrf: string
  activa: boolean
  borrador: ArbolContenidoCapitulo | null
  esPropietario: boolean
  esAsesor: boolean
  alNoAutorizado: () => void
}) {
  const ev = useEvidencia({ idProyecto, numeroCapitulo, tokenCsrf, activa, borrador, esPropietario, esAsesor, alNoAutorizado })
  const areaAfirmacion = useRef<HTMLTextAreaElement | null>(null)
  const areaExtracto = useRef<HTMLTextAreaElement | null>(null)
  const opciones = opcionesDeEvidencia(ev.vista)
  const opcion = ev.opcion
  const extracto: ExtractoFuente | null =
    ev.extractos?.find((evento) => evento.excerpt_id === ev.extractoId) ?? null
  const ultima = ev.historial?.[ev.historial.length - 1] ?? null

  function registrarAfirmacion() {
    const el = areaAfirmacion.current
    if (!el) return
    ev.setClaimStart(utf16APuntosCodigo(el.value, el.selectionStart))
    ev.setClaimEnd(utf16APuntosCodigo(el.value, el.selectionEnd))
  }
  function registrarPasaje() {
    const el = areaExtracto.current
    if (!el) return
    ev.setExStart(utf16APuntosCodigo(el.value, el.selectionStart))
    ev.setExEnd(utf16APuntosCodigo(el.value, el.selectionEnd))
  }

  if (!activa) return null
  if (ev.cargando && !ev.vista) {
    return <p className="aviso" role="status"><IndicadorCarga>Consultando las citas confirmadas del capítulo…</IndicadorCarga></p>
  }
  if (ev.error && !ev.vista) {
    return (
      <div className="comentarios-lista">
        <div className="aviso aviso-error" role="alert">{ev.error}</div>
        <button className="texto-enlace" onClick={() => void ev.cargarVista()}>Reintentar</button>
      </div>
    )
  }
  if (opciones.length === 0) {
    return (
      <p className="aviso">
        Este capítulo no tiene citas confirmadas en el servidor: crea una cita
        y guarda la versión para poder vincular evidencia.
      </p>
    )
  }
  return (
    <div className="comentarios-lista">
      {ev.error && <div className="aviso aviso-error" role="alert">{ev.error}</div>}
      {ev.notice && <div className="aviso" role="status">{ev.notice}</div>}
      <div className="artefacto-selector">
        <label>
          Cita (ocurrencia y fuente)
          <select
            value={opcion ? `${opcion.idGrupo}:${opcion.indice}` : ""}
            onChange={(evento) => {
              const [idGrupo, indice] = evento.target.value.split(":")
              const o = opciones.find((x) => x.idGrupo === idGrupo && x.indice === Number(indice))
              if (o) void ev.elegirOpcion(o)
            }}
          >
            <option value="">— Elegir cita —</option>
            {opciones.map((o) => (
              <option key={`${o.idGrupo}:${o.indice}`} value={`${o.idGrupo}:${o.indice}`}>
                {o.textoCita} · {o.number} · posición {o.position}
              </option>
            ))}
          </select>
        </label>
        {opcion && (
          <label>
            Extracto de la fuente citada
            <select value={ev.extractoId ?? ""} onChange={(evento) => {
              const sel = ev.extractos?.find((x) => x.excerpt_id === Number(evento.target.value))
              if (sel) ev.elegirExtracto(sel)
            }}>
              <option value="">— Elegir extracto —</option>
              {(ev.extractos ?? []).map((x) => (
                <option key={x.excerpt_id} value={x.excerpt_id}>
                  Página física {x.physical_page} · {x.text.slice(0, 60)}…
                </option>
              ))}
            </select>
          </label>
        )}
      </div>
      {opcion && ev.textoClaim === null && (
        <p className="aviso">
          El párrafo citado no está disponible en el borrador actual; recarga el
          capítulo para vincular evidencia.
        </p>
      )}
      {opcion && extracto && ev.textoClaim !== null && (
        <>
          <small className="version-sha">
            Selecciona con el cursor la afirmación en el párrafo (debe incluir el
            ancla de la cita, posición {opcion.position}) y el tramo del pasaje
            que la respalda.
          </small>
          <textarea
            ref={areaAfirmacion}
            className="hoja-bloque-area-texto"
            aria-label="Texto del párrafo citado"
            readOnly
            rows={4}
            value={ev.textoClaim}
            onSelect={registrarAfirmacion}
            onKeyUp={registrarAfirmacion}
          />
          <small className="version-sha">
            Afirmación: caracteres {ev.claimStart}–{ev.claimEnd}
          </small>
          <textarea
            ref={areaExtracto}
            className="hoja-bloque-area-texto"
            aria-label="Texto del extracto"
            readOnly
            rows={4}
            value={extracto.text}
            onSelect={registrarPasaje}
            onKeyUp={registrarPasaje}
          />
          <small className="version-sha">
            Pasaje: caracteres {ev.exStart}–{ev.exEnd}
          </small>
          {esPropietario ? (
            <Boton deshabilitado={ev.creando || ev.extractoId === null} onClick={() => void ev.crearCandidato()}>
              {ev.creando ? <IndicadorCarga>Creando…</IndicadorCarga> : "Crear candidato de evidencia"}
            </Boton>
          ) : (
            <small className="version-sha">
              Solo el propietario del proyecto puede crear candidatos de evidencia.
            </small>
          )}
        </>
      )}
      {opcion && (
        <>
          <span className="sobretitulo azul">HISTORIAL DE EVALUACIONES</span>
          {ev.cargandoHistorial ? (
            <p className="aviso" role="status"><IndicadorCarga>Cargando historial…</IndicadorCarga></p>
          ) : (ev.historial ?? []).length === 0 ? (
            <p className="aviso">Sin evaluaciones registradas para esta ocurrencia.</p>
          ) : (
            (ev.historial ?? []).map((r) => (
              <article className="capitulo-fila" key={r.review_id}>
                <div>
                  <b>v{r.review_version} · {r.status}</b>
                  <small>
                    Afirmación: «{r.claim_text.slice(0, 80)}{r.claim_text.length > 80 ? "…" : ""}» ·{" "}
                    página física {r.physical_page} · pasaje: «{r.matched_text.slice(0, 60)}…»
                  </small>
                  {r.review_note && <small>Nota: {r.review_note}</small>}
                </div>
              </article>
            ))
          )}
          {esAsesor && ultima && (
            <div className="artefacto-selector">
              <label>
                Nota de la decisión (opcional)
                <input type="text" maxLength={2000} value={ev.nota} onChange={(evento) => ev.setNota(evento.target.value)} />
              </label>
              <div className="recorrido-tarea-acciones">
                {(["SUPPORTS", "CONTRADICTS", "UNRELATED", "INSUFFICIENT"] as const).map((s) => (
                  <Boton key={s} variante="secundario" deshabilitado={ev.decidiendo} onClick={() => void ev.decidir(s)}>
                    {s === "SUPPORTS" ? "Respalda" : s === "CONTRADICTS" ? "Contradice" : s === "UNRELATED" ? "No relacionada" : "Insuficiente"}
                  </Boton>
                ))}
              </div>
            </div>
          )}
          {esAsesor && !ultima && (
            <small className="version-sha">
              Las evaluaciones las registra el asesor sobre un candidato creado por el tesista.
            </small>
          )}
          {!esAsesor && (
            <small className="version-sha">
              La decisión (respalda / contradice / no relacionada / insuficiente)
              la toma el asesor del proyecto.
            </small>
          )}
        </>
      )}
    </div>
  )
}
