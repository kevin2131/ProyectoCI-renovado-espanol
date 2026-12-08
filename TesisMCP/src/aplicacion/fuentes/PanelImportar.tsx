import { useState } from "react"
import { ErrorAPI } from "../../api/cliente"
import { importarArchivoBibliografico } from "../../api/fuentes"
import { Boton, IndicadorCarga } from "../base"

/** Resumen literal de la importación (backend/thesis/servicios/bibliografia.py). */
type ResumenImportacion = {
  provider: string
  filename: string
  file_sha256: string
  records_seen: number
  records_created: number
  records_already_imported: number
  imported: Array<{
    source_id: string
    created: boolean
    title: string
    provider_record_id: string
    possible_duplicates: unknown[]
  }>
}

const PROVEEDORES: Array<{ valor: string; etiqueta: string }> = [
  { valor: "SCOPUS", etiqueta: "Scopus (exportación de resultados)" },
  { valor: "WOS", etiqueta: "Web of Science (exportación de resultados)" },
  { valor: "OTHER", etiqueta: "Otro gestor (RIS/BibTeX/CSV)" },
]

/** Importación de bibliografía desde archivo de exportación (RIS/BibTeX/CSV,
 * hasta 5 MiB): crea fuentes con metadatos del archivo, sin verificación
 * contra portada (estado honesto IMPORTED_METADATA_UNVERIFIED). */
export function PanelImportar({
  idProyecto,
  tokenCsrf,
  puedeImportar,
  alNoAutorizado,
  alImportar,
}: {
  idProyecto: string
  tokenCsrf: string
  puedeImportar: boolean
  alNoAutorizado: () => void
  alImportar: () => void
}) {
  const [proveedor, establecerProveedor] = useState("OTHER")
  const [archivo, establecerArchivo] = useState<File | null>(null)
  const [importando, establecerImportando] = useState(false)
  const [errorLocal, establecerError] = useState<string | null>(null)
  const [resumen, establecerResumen] = useState<ResumenImportacion | null>(null)

  async function importar(evento: React.FormEvent) {
    evento.preventDefault()
    if (!archivo || !puedeImportar) return
    establecerImportando(true)
    establecerError(null)
    establecerResumen(null)
    try {
      const respuestaAuxiliar = (await importarArchivoBibliografico(idProyecto, proveedor, archivo, tokenCsrf)) as ResumenImportacion
      establecerResumen(respuestaAuxiliar)
      alImportar()
    } catch (causa) {
      if (causa instanceof ErrorAPI && causa.status === 401) {
        alNoAutorizado()
      } else {
        establecerError(causa instanceof Error ? causa.message : "No se pudo importar la bibliografía.")
      }
    } finally {
      establecerImportando(false)
    }
  }

  return (
    <section className="seccion-tarjeta import-panel">
      <div className="seccion-titulo">
        <div>
          <h2>Importar bibliografía desde archivo</h2>
          <p>
            Exportaciones .ris, .bib, .bibtex o .csv (hasta 5 MiB) de Scopus,
            Web of Science u otro gestor de referencias
          </p>
        </div>
      </div>
      {errorLocal && <div className="aviso aviso-error" role="alert">{errorLocal}</div>}
      <form className="pasajes-formulario" onSubmit={importar}>
        <label style={{ display: "inline-flex", gap: 6, alignItems: "center" }}>
          Origen
          <select value={proveedor} onChange={(evento) => establecerProveedor(evento.target.value)}>
            {PROVEEDORES.map((p) => (
              <option key={p.valor} value={p.valor}>{p.etiqueta}</option>
            ))}
          </select>
        </label>
        <label style={{ display: "inline-flex", gap: 6, alignItems: "center" }}>
          Archivo
          <input
            type="file"
            accept=".ris,.bib,.bibtex,.csv"
            disabled={!puedeImportar}
            onChange={(evento) => establecerArchivo(evento.target.files?.[0] ?? null)}
          />
        </label>
        <Boton deshabilitado={importando || !archivo || !puedeImportar}>
          {importando ? <IndicadorCarga>Importando…</IndicadorCarga> : "Importar registros"}
        </Boton>
        {!puedeImportar && (
          <small className="version-sha">Solo el propietario del proyecto puede importar.</small>
        )}
      </form>
      {resumen && (
        <div className="aviso" role="status">
          <b>
            {resumen.provider} · {resumen.filename}
          </b>{" "}
          — registros leídos: {resumen.records_seen}; creados: {resumen.records_created}; ya existentes:{" "}
          {resumen.records_already_imported}. Los registros importados quedan{" "}
          <b>sin verificación contra portada</b> (metadatos del archivo).
        </div>
      )}
    </section>
  )
}
