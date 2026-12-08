import { descargarAPI } from "./cliente"

export type EstiloExportacion = "APA_7" | "IEEE"
export type PerfilExportacion = "UTP_SISTEMAS" | "TRABAJO"

export function iniciarDescargaBlob(archivoBinario: Blob, nombreArchivo: string): void {
  const urlLocal = window.URL.createObjectURL(archivoBinario)
  const anclaLocal = document.createElement("a")
  anclaLocal.href = urlLocal
  anclaLocal.download = nombreArchivo
  document.body.appendChild(anclaLocal)
  anclaLocal.click()
  document.body.removeChild(anclaLocal)
  window.URL.revokeObjectURL(urlLocal)
}

export async function descargarBorradorDOCX(
  idProyecto: string,
  estilo: EstiloExportacion = "APA_7",
  perfil: PerfilExportacion = "UTP_SISTEMAS",
): Promise<string> {
  const { blob, filename } = await descargarAPI(
    `/projects/${idProyecto}/export/draft.docx?style=${estilo}&format_profile=${perfil}`,
  )
  const prefijo = perfil === "UTP_SISTEMAS" ? "tesis-utp" : "tesis-borrador"
  const nombreDestino = filename || `${prefijo}-${estilo.toLowerCase()}.docx`
  iniciarDescargaBlob(blob, nombreDestino)
  return nombreDestino
}

export async function descargarBorradorCapituloDOCX(
  idProyecto: string,
  numeroCapitulo: number,
  estilo: EstiloExportacion,
): Promise<string> {
  const { blob, filename } = await descargarAPI(
    `/projects/${encodeURIComponent(idProyecto)}/chapters/${numeroCapitulo}/export/draft.docx?style=${estilo}`,
  )
  const nombreDestino = filename || `capitulo-${numeroCapitulo}-${estilo.toLowerCase()}.docx`
  iniciarDescargaBlob(blob, nombreDestino)
  return nombreDestino
}

export async function descargarCapituloAprobadoDOCX(
  idProyecto: string,
  numeroCapitulo: number,
  estilo: EstiloExportacion = "APA_7",
): Promise<string> {
  const { blob, filename } = await descargarAPI(
    `/projects/${idProyecto}/chapters/${numeroCapitulo}/export/approved.docx?style=${estilo}`,
  )
  const nombreDestino = filename || `capitulo-${numeroCapitulo}-aprobado-${estilo.toLowerCase()}.docx`
  iniciarDescargaBlob(blob, nombreDestino)
  return nombreDestino
}
