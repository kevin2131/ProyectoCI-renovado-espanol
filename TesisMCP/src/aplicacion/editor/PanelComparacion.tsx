import type { DocumentoCapitulo, ArbolContenidoCapitulo } from "../../api/tipos"
import { vistaPreviaTextoBorrador } from "../documento_editor"
import type { CapituloCargado } from "./tipos"

/** Comparación ante conflicto: versión vigente del servidor frente al
 * borrador local, para que el tesista decida con evidencia qué conservar. */
export function PanelComparacion({
  documentoServidor,
  cargado,
  borrador,
}: {
  documentoServidor: DocumentoCapitulo
  cargado: CapituloCargado
  borrador: ArbolContenidoCapitulo | null
}) {
  return (
    <section className="capitulo-comparar" aria-label="Comparación de versiones">
      <div>
        <h2>Versión vigente del servidor</h2>
        <small>
          Versión {documentoServidor.document_version} · {documentoServidor.citations?.length ?? 0} grupos de citas
        </small>
        <pre>{documentoServidor.content_md}</pre>
      </div>
      <div>
        <h2>Tu borrador local</h2>
        <small>
          {cargado.documento.citations?.length ?? 0} grupos de citas heredados del borrador
        </small>
        <pre>{borrador ? vistaPreviaTextoBorrador(borrador) : ""}</pre>
      </div>
    </section>
  )
}
