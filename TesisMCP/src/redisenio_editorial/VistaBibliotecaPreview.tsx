import { useState } from "react"
import { useIndicadorPestanas } from "../aplicacion/useIndicadorPestanas"
import { DATOS_DEMO_EDITORIAL, type FuenteMatrizDemo } from "./mapaConexiones"

export function VistaBibliotecaPreview({
  mostrarConexiones,
  renderEtiqueta,
  fuentesEstado,
  fuenteActivaId,
  establecerFuenteActivaId,
  alternarEnBiblioteca,
}: {
  mostrarConexiones: boolean
  renderEtiqueta: (clave: string) => React.ReactNode
  fuentesEstado: FuenteMatrizDemo[]
  fuenteActivaId: string | null
  establecerFuenteActivaId: (id: string | null) => void
  alternarEnBiblioteca: (id: string) => void
}) {
  const [pestanaBib, establecerPestanaBib] = useState<"buscador" | "fuentes" | "subir" | "zotero">("buscador")
  const [perfilBuscador, establecerPerfilBuscador] = useState("Artículos / Papers")
  const [soloPdf, establecerSoloPdf] = useState(false)
  const refTabsBib = useIndicadorPestanas<HTMLDivElement>(pestanaBib)

  return (
    <>
      <div>
        <h1 className="editorial-page-title">Fuentes y Literatura</h1>
        <p className="editorial-page-sub">
          Busca en 9 bases académicas abiertas, sube tus propios PDFs, sincroniza Zotero y verifica extractos antes de citar.
        </p>
      </div>

      <div ref={refTabsBib} className="editorial-tabs">
        <button
          type="button"
          className={`editorial-tab-btn ${pestanaBib === "buscador" ? "activo" : ""}`}
          onClick={() => establecerPestanaBib("buscador")}
        >
          <span className="material-symbols-outlined" style={{ fontSize: 16 }}>
            travel_explore
          </span>
          Búsqueda abierta (9 APIs)
        </button>
        <button
          type="button"
          className={`editorial-tab-btn ${pestanaBib === "fuentes" ? "activo" : ""}`}
          onClick={() => establecerPestanaBib("fuentes")}
        >
          <span className="material-symbols-outlined" style={{ fontSize: 16 }}>
            library_books
          </span>
          Mi biblioteca ({fuentesEstado.filter((f) => f.enBiblioteca).length})
        </button>
        <button
          type="button"
          className={`editorial-tab-btn ${pestanaBib === "subir" ? "activo" : ""}`}
          onClick={() => establecerPestanaBib("subir")}
        >
          <span className="material-symbols-outlined" style={{ fontSize: 16 }}>
            upload_file
          </span>
          Subir PDF
        </button>
        <button
          type="button"
          className={`editorial-tab-btn ${pestanaBib === "zotero" ? "activo" : ""}`}
          onClick={() => establecerPestanaBib("zotero")}
        >
          <span className="material-symbols-outlined" style={{ fontSize: 16 }}>
            sync
          </span>
          Zotero
        </button>
      </div>

      {pestanaBib === "buscador" && (
        <>
          {mostrarConexiones && renderEtiqueta("biblioteca_unificada")}
          <div className="elicit-search-bar">
            <span className="material-symbols-outlined" style={{ fontSize: 19, color: "var(--ed-muted)" }}>
              search
            </span>
            <input
              type="text"
              defaultValue="verificación documental y seguimiento de tesis universitarias"
              placeholder="Formula una pregunta de investigación, tema, autor o DOI…"
            />
            <button type="button" className="ed-btn ed-btn-primary">
              Buscar
            </button>
          </div>

          <div className="ed-chip-row">
            {["Artículos / Papers", "Libros (Open Library)", "Tesis Perú (ALICIA)", "Salud y OA"].map((p) => (
              <button
                key={p}
                type="button"
                className={`ed-chip ${perfilBuscador === p ? "activo" : ""}`}
                onClick={() => establecerPerfilBuscador(p)}
              >
                {p}
              </button>
            ))}
            <button
              type="button"
              className={`ed-chip ${soloPdf ? "activo" : ""}`}
              onClick={() => establecerSoloPdf((v) => !v)}
            >
              <span className="material-symbols-outlined" style={{ fontSize: 14 }}>
                picture_as_pdf
              </span>
              Solo PDF abierto
            </button>
          </div>

          <div style={{ fontSize: "11.5px", color: "var(--ed-muted)" }}>
            Fuentes consultadas: {DATOS_DEMO_EDITORIAL.proveedoresAbiertos.join(" · ")}
          </div>

          <div className="elicit-table-wrap">
            <table className="elicit-table">
              <thead>
                <tr>
                  <th style={{ width: "36%" }}>Fuente</th>
                  <th>Año</th>
                  <th style={{ width: "34%" }}>Síntesis / Hallazgo</th>
                  <th>Acceso</th>
                  <th style={{ textAlign: "right" }}>Biblioteca</th>
                </tr>
              </thead>
              <tbody>
                {fuentesEstado.map((item) => (
                  <tr
                    key={item.id}
                    className={fuenteActivaId === item.id ? "seleccionada" : ""}
                    onClick={() => establecerFuenteActivaId(item.id)}
                  >
                    <td>
                      <div className="elicit-paper-title">{item.titulo}</div>
                      <div className="elicit-paper-meta">
                        {item.autores} · {item.proveedor}
                      </div>
                    </td>
                    <td style={{ whiteSpace: "nowrap" }}>{item.anio}</td>
                    <td style={{ lineHeight: 1.5 }}>{item.hallazgo}</td>
                    <td>
                      <span className={`ed-badge ${item.pdfAbierto ? "ok" : ""}`}>
                        {item.pdfAbierto ? `PDF · ${item.paginas}p` : "Metadatos"}
                      </span>
                    </td>
                    <td style={{ textAlign: "right" }}>
                      <button
                        type="button"
                        className={`ed-btn ${item.enBiblioteca ? "ed-btn-subtle-ok" : "ed-btn-ghost"}`}
                        onClick={(e) => {
                          e.stopPropagation()
                          alternarEnBiblioteca(item.id)
                        }}
                      >
                        <span className="material-symbols-outlined" style={{ fontSize: 15 }}>
                          {item.enBiblioteca ? "check" : "add"}
                        </span>
                        {item.enBiblioteca ? "Guardada" : "Agregar"}
                      </button>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </>
      )}

      {pestanaBib === "fuentes" && (
        <div className="linear-group">
          {mostrarConexiones && renderEtiqueta("biblioteca_fuentes")}
          <div className="linear-group-header">
            <span>Fuentes verificadas del proyecto</span>
            <span>{fuentesEstado.filter((f) => f.enBiblioteca).length} documentos</span>
          </div>
          {fuentesEstado
            .filter((f) => f.enBiblioteca)
            .map((f) => (
              <div
                key={f.id}
                className="linear-row"
                style={{ cursor: "pointer" }}
                onClick={() => establecerFuenteActivaId(f.id)}
              >
                <div className="linear-row-left">
                  <span className="linear-dot done" />
                  <div>
                    <div className="elicit-paper-title">{f.titulo}</div>
                    <div className="elicit-paper-meta">
                      {f.autores} · {f.paginas} páginas físicas · OCR {f.estadoOcr}
                    </div>
                  </div>
                </div>
                <span className="ed-badge ok">Texto verificado</span>
              </div>
            ))}
        </div>
      )}

      {pestanaBib === "subir" && (
        <div style={{ display: "grid", gap: "12px", maxWidth: "560px" }}>
          {mostrarConexiones && renderEtiqueta("biblioteca_subir_pdf")}
          <div className="ed-dropzone">
            <span className="material-symbols-outlined" style={{ fontSize: 28, color: "var(--ed-accent)" }}>
              upload_file
            </span>
            <strong style={{ fontSize: "14px" }}>Arrastra tu PDF aquí o selecciona un archivo</strong>
            <span style={{ fontSize: "12.5px", color: "var(--ed-muted)" }}>
              Se extrae texto literal, conteo físico de páginas, referencias internas y huella SHA-256 automáticamente.
            </span>
            <button type="button" className="ed-btn ed-btn-primary">
              Seleccionar PDF
            </button>
          </div>
        </div>
      )}

      {pestanaBib === "zotero" && (
        <div style={{ maxWidth: "460px", display: "grid", gap: "12px" }}>
          {mostrarConexiones && renderEtiqueta("biblioteca_zotero_key")}
          <strong style={{ fontSize: "15px" }}>Conectar cuenta personal de Zotero</strong>
          <p className="editorial-page-sub" style={{ margin: 0 }}>
            Autoriza vía OAuth o pega tu clave personal de lectura para sincronizar tus colecciones.
          </p>
          <div className="elicit-search-bar">
            <input type="password" placeholder="Pega tu API Key personal de Zotero…" />
            <button type="button" className="ed-btn ed-btn-primary">
              Conectar
            </button>
          </div>
        </div>
      )}
    </>
  )
}

export function DrawerBibliotecaSciSpace({
  fuenteActiva,
  cerrar,
  alternarEnBiblioteca,
}: {
  fuenteActiva: FuenteMatrizDemo
  cerrar: () => void
  alternarEnBiblioteca: (id: string) => void
}) {
  const [subTab, establecerSubTab] = useState<"evidencia" | "referencias">("evidencia")

  return (
    <aside className="scispace-drawer" aria-label="Inspector de fuente">
      <div className="scispace-drawer-header">
        <div style={{ display: "flex", gap: "6px", alignItems: "center" }}>
          <span className="ed-badge accent">{fuenteActiva.proveedor}</span>
          <span className="ed-badge ok">{fuenteActiva.estadoOcr}</span>
        </div>
        <button
          type="button"
          className="ed-btn ed-btn-ghost"
          style={{ height: "26px", padding: "0 6px" }}
          onClick={cerrar}
          aria-label="Cerrar inspector"
        >
          <span className="material-symbols-outlined" style={{ fontSize: 16 }}>
            close
          </span>
        </button>
      </div>

      <div>
        <h2 style={{ margin: "0 0 6px", fontSize: "15px", lineHeight: 1.4 }}>{fuenteActiva.titulo}</h2>
        <div className="elicit-paper-meta">
          {fuenteActiva.autores} · {fuenteActiva.anio} · {fuenteActiva.paginas} p.
        </div>
      </div>

      <div className="ed-segmented" style={{ width: "100%" }}>
        <button
          type="button"
          className={subTab === "evidencia" ? "activo" : ""}
          style={{ flex: 1 }}
          onClick={() => establecerSubTab("evidencia")}
        >
          Evidencia
        </button>
        <button
          type="button"
          className={subTab === "referencias" ? "activo" : ""}
          style={{ flex: 1 }}
          onClick={() => establecerSubTab("referencias")}
        >
          Referencias ({fuenteActiva.referenciasInternas.length})
        </button>
      </div>

      {subTab === "evidencia" ? (
        <>
          <div style={{ display: "grid", gap: "6px" }}>
            <span style={{ fontSize: "11px", fontWeight: 600, color: "var(--ed-muted)", textTransform: "uppercase" }}>
              Lectura estructurada (pasaje clave)
            </span>
            <div className="scispace-quote">“{fuenteActiva.extracto}”</div>
          </div>
          <details>
            <summary className="ed-summary-link">Ver texto literal exacto y huella SHA-256</summary>
            <div style={{ marginTop: "8px", fontFamily: "monospace", fontSize: "11px", wordBreak: "break-all", color: "var(--ed-text-secondary)" }}>
              SHA-256: {fuenteActiva.sha256}
            </div>
          </details>
        </>
      ) : (
        <div style={{ display: "grid", gap: "8px" }}>
          <span style={{ fontSize: "11px", fontWeight: 600, color: "var(--ed-muted)", textTransform: "uppercase" }}>
            Referencias citadas dentro del PDF
          </span>
          {fuenteActiva.referenciasInternas.map((r, idx) => (
            <div key={idx} className="ed-comment-card">
              <div style={{ fontSize: "12.5px", fontWeight: 500 }}>{r.cita}</div>
              <div style={{ fontSize: "11.5px", color: "var(--ed-muted)" }}>
                {r.anio} {r.doi ? `· DOI: ${r.doi}` : ""}
              </div>
            </div>
          ))}
        </div>
      )}

      <div style={{ display: "flex", gap: "8px", marginTop: "auto" }}>
        <button
          type="button"
          className={`ed-btn ${fuenteActiva.enBiblioteca ? "ed-btn-subtle-ok" : "ed-btn-primary"}`}
          style={{ flex: 1 }}
          onClick={() => alternarEnBiblioteca(fuenteActiva.id)}
        >
          {fuenteActiva.enBiblioteca ? "En mi biblioteca" : "Agregar a biblioteca"}
        </button>
      </div>
    </aside>
  )
}
