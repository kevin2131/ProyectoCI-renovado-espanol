import { useState } from "react"
import { IndicadorCarga } from "../../aplicacion/base"
import {
  buscarFuentesUnificadas,
  seleccionarCandidatoDescubrimiento,
  type CandidatoDescubrimientoUnificado,
  type EstadoProveedorBusqueda,
  type ProveedorDescubrimientoUnificado,
} from "../../api/fuentes"

type PropsBuscadorFuentesUnificado = {
  idProyecto: string
  tokenCsrf: string
  idEjecucionSeleccionada?: string
  alAgregarFuente: () => Promise<void> | void
}

const PROVEEDORES_META: Array<{
  id: ProveedorDescubrimientoUnificado
  etiqueta: string
  tipo: string
}> = [
  { id: "OPENALEX", etiqueta: "OpenAlex", tipo: "Papers" },
  { id: "SEMANTIC_SCHOLAR", etiqueta: "Semantic Scholar", tipo: "Papers" },
  { id: "CROSSREF", etiqueta: "Crossref", tipo: "DOI" },
  { id: "ARXIV", etiqueta: "arXiv", tipo: "Preprints + PDF" },
  { id: "OPEN_LIBRARY", etiqueta: "Open Library", tipo: "Libros" },
  { id: "ALICIA", etiqueta: "ALICIA Perú", tipo: "Tesis Perú" },
  { id: "DOAJ", etiqueta: "DOAJ", tipo: "Revistas OA" },
  { id: "OPENAIRE", etiqueta: "OpenAIRE", tipo: "Grafo OA" },
  { id: "EUROPE_PMC", etiqueta: "Europe PMC", tipo: "Salud / Bio" },
]

const PERFILES: Array<{
  id: string
  etiqueta: string
  proveedores: ProveedorDescubrimientoUnificado[]
}> = [
  {
    id: "ARTICULOS",
    etiqueta: "Artículos / Papers",
    proveedores: ["OPENALEX", "SEMANTIC_SCHOLAR", "CROSSREF", "ARXIV"],
  },
  {
    id: "LIBROS",
    etiqueta: "Libros (Marco Teórico)",
    proveedores: ["OPEN_LIBRARY"],
  },
  {
    id: "TESIS_PERU",
    etiqueta: "Tesis Perú",
    proveedores: ["ALICIA"],
  },
  {
    id: "ABIERTO_SALUD",
    etiqueta: "Acceso Abierto / Salud",
    proveedores: ["DOAJ", "OPENAIRE", "EUROPE_PMC"],
  },
]

export function BuscadorFuentesUnificado({
  idProyecto,
  tokenCsrf,
  idEjecucionSeleccionada,
  alAgregarFuente,
}: PropsBuscadorFuentesUnificado) {
  const [consulta, establecerConsulta] = useState("")
  const [proveedores, establecerProveedores] = useState<ProveedorDescubrimientoUnificado[]>([
    "OPENALEX",
    "OPEN_LIBRARY",
    "ARXIV",
  ])
  const [anioDesde, establecerAnioDesde] = useState("")
  const [anioHasta, establecerAnioHasta] = useState("")
  const [soloPdfAbierto, establecerSoloPdfAbierto] = useState(false)

  const [buscando, establecerBuscando] = useState(false)
  const [agregandoId, establecerAgregandoId] = useState<string | null>(null)
  const [errorLocal, establecerErrorLocal] = useState<string | null>(null)
  const [avisoLocal, establecerAvisoLocal] = useState<string | null>(null)
  const [resultados, establecerResultados] = useState<CandidatoDescubrimientoUnificado[]>([])
  const [estadosProveedores, establecerEstadosProveedores] = useState<EstadoProveedorBusqueda[]>([])
  const [agregados, establecerAgregados] = useState<string[]>([])

  function alternarProveedor(id: ProveedorDescubrimientoUnificado) {
    establecerProveedores((prev) =>
      prev.includes(id) ? prev.filter((p) => p !== id) : [...prev, id],
    )
  }

  async function manejarBuscar(evento: React.FormEvent) {
    evento.preventDefault()
    if (!consulta.trim()) {
      establecerErrorLocal("Escribe un tema, autor, título o palabra clave para buscar.")
      return
    }
    if (proveedores.length === 0) {
      establecerErrorLocal("Selecciona al menos una fuente/API para buscar.")
      return
    }
    establecerBuscando(true)
    establecerErrorLocal(null)
    establecerAvisoLocal(null)
    try {
      const resp = await buscarFuentesUnificadas(idProyecto, {
        query: consulta.trim(),
        providers: proveedores,
        year_from: anioDesde.trim() ? Number(anioDesde.trim()) : null,
        year_to: anioHasta.trim() ? Number(anioHasta.trim()) : null,
        only_open_pdf: soloPdfAbierto,
        limit_per_provider: 6,
      })
      establecerResultados(resp.items ?? [])
      establecerEstadosProveedores(resp.provider_statuses ?? [])
    } catch (causa) {
      establecerErrorLocal(causa instanceof Error ? causa.message : "No se pudo completar la búsqueda unificada.")
    } finally {
      establecerBuscando(false)
    }
  }

  async function manejarAgregar(item: CandidatoDescubrimientoUnificado) {
    const clave = `${item.provider}:${item.provider_record_id}`
    establecerAgregandoId(clave)
    establecerErrorLocal(null)
    establecerAvisoLocal(null)
    try {
      await seleccionarCandidatoDescubrimiento(
        idProyecto,
        {
          provider: item.provider,
          provider_record_id: item.provider_record_id,
          title: item.title,
          authors: item.authors ?? [],
          publication_year: item.publication_year ?? null,
          doi: item.doi ?? null,
          abstract: item.abstract ?? "",
          publication_venue: item.publication_venue ?? "",
          record_url: item.record_url || item.landing_page_url || "",
          pdf_url: item.pdf_url || "",
          ...(idEjecucionSeleccionada ? { search_execution_id: idEjecucionSeleccionada } : {}),
        },
        tokenCsrf,
      )
      establecerAgregados((prev) => (prev.includes(clave) ? prev : [...prev, clave]))
      establecerAvisoLocal(`"${item.title}" agregado a la biblioteca del proyecto.`)
      await alAgregarFuente()
    } catch (causa) {
      establecerErrorLocal(causa instanceof Error ? causa.message : "No se pudo agregar la fuente a la biblioteca.")
    } finally {
      establecerAgregandoId(null)
    }
  }

  return (
    <div className="biblioteca-buscador-unificado" style={{ display: "grid", gap: "8px" }}>
      <form onSubmit={(e) => void manejarBuscar(e)} style={{ display: "grid", gap: "8px" }}>
        <div className="elicit-search-bar">
          <span className="material-symbols-outlined" style={{ fontSize: 19, color: "var(--ed-muted)" }}>
            search
          </span>
          <input
            type="text"
            value={consulta}
            onChange={(e) => establecerConsulta(e.target.value)}
            placeholder="Formula una pregunta de investigación, tema, autor o DOI (9 APIs abiertas)…"
          />
          <button type="submit" className="ed-btn ed-btn-primary" disabled={buscando}>
            {buscando ? <IndicadorCarga>Buscando…</IndicadorCarga> : "Buscar"}
          </button>
        </div>

        <div className="ed-chip-row">
          {PERFILES.map((perfil) => {
            const activo =
              perfil.proveedores.length === proveedores.length &&
              perfil.proveedores.every((p) => proveedores.includes(p))
            return (
              <button
                key={perfil.id}
                type="button"
                className={`ed-chip ${activo ? "activo" : ""}`}
                onClick={() => establecerProveedores(perfil.proveedores)}
              >
                {perfil.etiqueta}
              </button>
            )
          })}
          <button
            type="button"
            className={`ed-chip ${soloPdfAbierto ? "activo" : ""}`}
            onClick={() => establecerSoloPdfAbierto((v) => !v)}
          >
            <span className="material-symbols-outlined" style={{ fontSize: 14 }}>
              picture_as_pdf
            </span>
            Solo PDF abierto
          </button>
        </div>

        <details style={{ fontSize: "12px", color: "var(--ed-muted)" }}>
          <summary style={{ cursor: "pointer" }}>
            Personalizar fuentes ({proveedores.length}/9 APIs) y rango de años
          </summary>
          <div className="ed-config-inline" style={{ marginTop: "8px" }}>
            <div className="ed-chip-row">
              {PROVEEDORES_META.map((prov) => {
                const activo = proveedores.includes(prov.id)
                return (
                  <button
                    key={prov.id}
                    type="button"
                    className={`ed-chip ${activo ? "activo" : ""}`}
                    onClick={() => alternarProveedor(prov.id)}
                  >
                    {activo ? "✓ " : ""}
                    {prov.etiqueta} ({prov.tipo})
                  </button>
                )
              })}
            </div>
            <div style={{ display: "flex", gap: "10px", flexWrap: "wrap", alignItems: "center" }}>
              <label style={{ display: "flex", alignItems: "center", gap: "6px" }}>
                Desde año:
                <input
                  type="number"
                  min={1900}
                  max={2100}
                  className="ed-input"
                  value={anioDesde}
                  onChange={(e) => establecerAnioDesde(e.target.value)}
                  placeholder="2020"
                  style={{ width: "86px" }}
                />
              </label>
              <label style={{ display: "flex", alignItems: "center", gap: "6px" }}>
                Hasta año:
                <input
                  type="number"
                  min={1900}
                  max={2100}
                  className="ed-input"
                  value={anioHasta}
                  onChange={(e) => establecerAnioHasta(e.target.value)}
                  placeholder="2026"
                  style={{ width: "86px" }}
                />
              </label>
            </div>
          </div>
        </details>
      </form>

      {errorLocal && (
        <div className="aviso aviso-error" role="alert">
          {errorLocal}
        </div>
      )}
      {avisoLocal && (
        <div className="ed-badge ok" role="status">
          {avisoLocal}
        </div>
      )}

      {estadosProveedores.length > 0 && (
        <div className="ed-chip-row">
          {estadosProveedores.map((st) => (
            <span
              key={st.provider}
              className={`ed-badge ${st.ok ? "ok" : "warn"}`}
              title={st.error || undefined}
            >
              {st.provider}: {st.ok ? `${st.count} (${st.latency_ms} ms)` : "no disponible"}
            </span>
          ))}
        </div>
      )}

      {resultados.length > 0 && (
        <div className="elicit-table-wrap">
          <table className="elicit-table">
            <thead>
              <tr>
                <th style={{ width: "38%" }}>Fuente</th>
                <th>Año</th>
                <th style={{ width: "32%" }}>Síntesis / Abstract</th>
                <th>Acceso</th>
                <th style={{ textAlign: "right" }}>Biblioteca</th>
              </tr>
            </thead>
            <tbody>
              {resultados.map((item) => {
                const clave = `${item.provider}:${item.provider_record_id}`
                const yaAgregado = agregados.includes(clave)
                return (
                  <tr key={clave}>
                    <td>
                      <div className="elicit-paper-title">{item.title}</div>
                      <div className="elicit-paper-meta">
                        {item.authors.length > 0 ? item.authors.slice(0, 3).join(", ") : "Autor no informado"}
                        {" · "}
                        {item.provider}
                        {item.publication_venue ? ` · ${item.publication_venue}` : ""}
                      </div>
                    </td>
                    <td style={{ whiteSpace: "nowrap" }}>{item.publication_year || "S/F"}</td>
                    <td style={{ lineHeight: 1.5 }}>
                      {item.abstract
                        ? item.abstract.length > 180
                          ? `${item.abstract.slice(0, 180)}…`
                          : item.abstract
                        : "Sin resumen disponible"}
                    </td>
                    <td>
                      {item.open_access_pdf_available ? (
                        item.pdf_url ? (
                          <a href={item.pdf_url} target="_blank" rel="noreferrer" className="ed-badge ok" style={{ textDecoration: "none" }}>
                            PDF abierto ↗
                          </a>
                        ) : (
                          <span className="ed-badge ok">PDF abierto</span>
                        )
                      ) : (
                        <span className="ed-badge">Metadatos</span>
                      )}
                    </td>
                    <td style={{ textAlign: "right" }}>
                      <button
                        type="button"
                        className={`ed-btn ${yaAgregado ? "ed-btn-subtle-ok" : "ed-btn-ghost"}`}
                        disabled={agregandoId === clave || yaAgregado}
                        onClick={() => void manejarAgregar(item)}
                      >
                        <span className="material-symbols-outlined" style={{ fontSize: 15 }}>
                          {yaAgregado ? "check" : "add"}
                        </span>
                        {yaAgregado ? "Guardada" : agregandoId === clave ? "…" : "Agregar"}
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
  )
}
