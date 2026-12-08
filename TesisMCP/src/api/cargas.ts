import { sha256 } from "@noble/hashes/sha2.js"
import { ErrorAPI, solicitudAPI } from "./cliente"

export type PropositoCargaArchivo = "SOURCE" | "MANUSCRIPT" | "DATASET" | "DATASET_VERSION"

export type SesionCargaArchivo = {
  upload_id: string
  method: "PUT"
  upload_url: string
  headers: Record<string, string>
  upload_url_expires_at: string
  expires_at: string
}

export async function calcularSha256Archivo(archivo: File): Promise<string> {
  const hash = sha256.create()
  const lector = archivo.stream().getReader()
  try {
    while (true) {
      const { done, value } = await lector.read()
      if (done) break
      hash.update(value)
    }
  } finally {
    lector.releaseLock()
  }
  return Array.from(hash.digest(), (byte) => byte.toString(16).padStart(2, "0")).join("")
}

async function cargarViaMultipartLocal<T>(
  idProyecto: string,
  proposito: PropositoCargaArchivo,
  archivo: File,
  metadata: Record<string, unknown>,
  tokenCsrf: string,
): Promise<T> {
  const formData = new FormData()
  formData.append("file", archivo)
  const proyectoCodificado = encodeURIComponent(idProyecto)

  if (proposito === "SOURCE") {
    formData.append("label", String(metadata.label ?? archivo.name))
    if (typeof metadata.pdf_text_mode === "string" && metadata.pdf_text_mode) {
      formData.append("pdf_text_mode", metadata.pdf_text_mode)
    }
    if (typeof metadata.pdf_layout_pages === "string" && metadata.pdf_layout_pages) {
      formData.append("pdf_layout_pages", metadata.pdf_layout_pages)
    }
    return solicitudAPI<T>(`/projects/${proyectoCodificado}/sources/upload`, {
      method: "POST",
      tokenCsrf,
      body: formData,
    })
  }

  if (proposito === "MANUSCRIPT") {
    formData.append("label", String(metadata.label ?? archivo.name))
    return solicitudAPI<T>(`/projects/${proyectoCodificado}/manuscripts/upload`, {
      method: "POST",
      tokenCsrf,
      body: formData,
    })
  }

  if (proposito === "DATASET") {
    formData.append("name", String(metadata.name ?? archivo.name))
    formData.append("description", String(metadata.description ?? ""))
    formData.append("idempotency_key", String(metadata.idempotency_key ?? crypto.randomUUID()))
    if (typeof metadata.sheet_name === "string" && metadata.sheet_name) {
      formData.append("sheet_name", metadata.sheet_name)
    }
    return solicitudAPI<T>(`/projects/${proyectoCodificado}/datasets`, {
      method: "POST",
      tokenCsrf,
      body: formData,
    })
  }

  const idDataset = encodeURIComponent(String(metadata.dataset_id ?? ""))
  formData.append("expected_version", String(metadata.expected_version ?? ""))
  formData.append("idempotency_key", String(metadata.idempotency_key ?? crypto.randomUUID()))
  if (typeof metadata.sheet_name === "string" && metadata.sheet_name) {
    formData.append("sheet_name", metadata.sheet_name)
  }
  return solicitudAPI<T>(`/projects/${proyectoCodificado}/datasets/${idDataset}/versions`, {
    method: "POST",
    tokenCsrf,
    body: formData,
  })
}

let cargaDirectaS3Disponible: boolean | null = null

export function establecerCargaDirectaDisponible(disponible: boolean | undefined): void {
  if (typeof disponible === "boolean") {
    cargaDirectaS3Disponible = disponible
  }
}

export async function cargarArchivoDirecto<T>(
  idProyecto: string,
  proposito: PropositoCargaArchivo,
  archivo: File,
  metadata: Record<string, unknown>,
  tokenCsrf: string,
): Promise<T> {
  if (cargaDirectaS3Disponible === false) {
    return cargarViaMultipartLocal<T>(idProyecto, proposito, archivo, metadata, tokenCsrf)
  }
  const sha256Archivo = await calcularSha256Archivo(archivo)
  let sesion: SesionCargaArchivo
  try {
    sesion = await solicitudAPI<SesionCargaArchivo>(
      `/projects/${encodeURIComponent(idProyecto)}/uploads`,
      {
        method: "POST",
        tokenCsrf,
        body: JSON.stringify({
          purpose: proposito,
          filename: archivo.name,
          size_bytes: archivo.size,
          content_type: archivo.type || "application/octet-stream",
          metadata,
        }),
      },
    )
    cargaDirectaS3Disponible = true
  } catch (error) {
    if (
      error instanceof ErrorAPI
      && error.status === 503
      && (error.detail.includes("STORAGE_NOT_CONFIGURED") || error.message.includes("STORAGE_NOT_CONFIGURED"))
    ) {
      cargaDirectaS3Disponible = false
      // En modo local FileSystemStorage no existe endpoint S3 firmado; usar ruta multipart local.
      return cargarViaMultipartLocal<T>(idProyecto, proposito, archivo, metadata, tokenCsrf)
    }
    throw error
  }

  let respuestaPUT: Response | undefined
  for (let intento = 0; intento < 2; intento += 1) {
    try {
      respuestaPUT = await fetch(sesion.upload_url, {
        method: "PUT",
        headers: sesion.headers,
        body: archivo,
        credentials: "omit",
      })
    } catch (error) {
      if (intento === 1) throw error
    }
    if (respuestaPUT?.ok) break
    if (intento === 1 || (respuestaPUT && respuestaPUT.status !== 403 && respuestaPUT.status < 500)) {
      throw new Error(`El proveedor de archivos rechazó la carga (HTTP ${respuestaPUT?.status ?? "sin respuesta"}).`)
    }
    sesion = await solicitudAPI<SesionCargaArchivo>(
      `/projects/${encodeURIComponent(idProyecto)}/uploads/${encodeURIComponent(sesion.upload_id)}/refresh`,
      { method: "POST", tokenCsrf, body: JSON.stringify({}) },
    )
  }

  return solicitudAPI<T>(
    `/projects/${encodeURIComponent(idProyecto)}/uploads/${encodeURIComponent(sesion.upload_id)}/confirm`,
    { method: "POST", tokenCsrf, body: JSON.stringify({ sha256: sha256Archivo }) },
  )
}
