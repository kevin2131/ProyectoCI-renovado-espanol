export type OpcionesSolicitudAPI = RequestInit & {
  tokenCsrf?: string
  claveIdempotencia?: string
  versionEsperada?: string
}

const API_PREFIX = "/api/v1"

export type TipoErrorAPI = "csrf" | "permission" | "unknown"

export class ErrorAPI extends Error {
  readonly status: number
  readonly detail: string
  readonly kind: TipoErrorAPI

  constructor(estado: number, detalle: string, clase: TipoErrorAPI = "unknown") {
    super(detalle)
    this.name = "ApiError"
    this.status = estado
    this.detail = detalle
    this.kind = clase
  }
}

function mensajePredeterminado(estado: number): string {
  if (estado === 400) return "La solicitud contiene datos no válidos."
  if (estado === 401) return "La sesión terminó o las credenciales no son válidas."
  if (estado === 403) return "El servidor rechazó la solicitud (HTTP 403)."
  if (estado === 404) return "El recurso ya no está disponible."
  if (estado === 409) return "El recurso cambió. Recarga los datos antes de continuar."
  if (estado === 429) return "Se superó el límite de intentos. Espera antes de volver a intentarlo."
  if (estado >= 500) return "El servidor no pudo completar la solicitud. Inténtalo más tarde."
  return `La solicitud no se completó (HTTP ${estado}).`
}

async function leerError(respuesta: Response): Promise<ErrorAPI> {
  const tipoContenido = respuesta.headers.get("content-type") ?? ""
  if (tipoContenido.includes("application/json")) {
    try {
      const cuerpo: unknown = await respuesta.json()
      if (cuerpo && typeof cuerpo === "object" && "detail" in cuerpo) {
        const detalleLocal = (cuerpo as { detail?: unknown }).detail
        if (typeof detalleLocal === "string" && detalleLocal.trim()) {
          const tipoLocal: TipoErrorAPI = respuesta.status === 403 && detalleLocal.startsWith("PERMISSION_DENIED:")
            ? "permission"
            : respuesta.status === 403 && detalleLocal.startsWith("CSRF_") ? "csrf" : "unknown"
          return new ErrorAPI(respuesta.status, detalleLocal, tipoLocal)
        }
      }
    } catch {
      // Si la respuesta contiene JSON malformado, se usa un mensaje específico para el estado recibido.
    }
  }
  if (respuesta.status === 403 && tipoContenido.includes("text/html")) {
    const htmlLocal = await respuesta.text()
    if (/\bcsrf\b/i.test(htmlLocal)) {
      return new ErrorAPI(403, "La protección CSRF rechazó la solicitud. Actualiza la sesión y vuelve a intentarlo.", "csrf")
    }
  }
  // No se muestra al usuario la página HTML de error CSRF de Django ni la página de error de un proxy.
  return new ErrorAPI(respuesta.status, mensajePredeterminado(respuesta.status))
}

export async function solicitudAPI<T>(
  ruta: string,
  opciones: OpcionesSolicitudAPI = {},
): Promise<T> {
  const { tokenCsrf, claveIdempotencia, versionEsperada, headers, ...request } = opciones
  const encabezadosSolicitud = new Headers(headers)
  encabezadosSolicitud.set("Accept", "application/json")

  const sonDatosFormulario = typeof FormData !== "undefined" && request.body instanceof FormData
  if (request.body && !sonDatosFormulario && !encabezadosSolicitud.has("Content-Type")) {
    encabezadosSolicitud.set("Content-Type", "application/json")
  }
  if (tokenCsrf) encabezadosSolicitud.set("X-CSRFToken", tokenCsrf)
  if (claveIdempotencia) encabezadosSolicitud.set("Idempotency-Key", claveIdempotencia)
  if (versionEsperada) encabezadosSolicitud.set("If-Match", versionEsperada)

  const respuesta = await fetch(`${API_PREFIX}${ruta}`, {
    ...request,
    credentials: "include",
    headers: encabezadosSolicitud,
  })

  if (!respuesta.ok) throw await leerError(respuesta)
  if (respuesta.status === 204) return undefined as T
  return respuesta.json() as Promise<T>
}

export async function descargarAPI(
  ruta: string,
  opciones: OpcionesSolicitudAPI = {},
): Promise<{ blob: Blob; filename?: string }> {
  const { tokenCsrf, claveIdempotencia, versionEsperada, headers, ...request } = opciones
  const encabezadosSolicitud = new Headers(headers)
  if (tokenCsrf) encabezadosSolicitud.set("X-CSRFToken", tokenCsrf)
  if (claveIdempotencia) encabezadosSolicitud.set("Idempotency-Key", claveIdempotencia)
  if (versionEsperada) encabezadosSolicitud.set("If-Match", versionEsperada)

  const respuesta = await fetch(`${API_PREFIX}${ruta}`, {
    ...request,
    credentials: "include",
    headers: encabezadosSolicitud,
  })

  if (!respuesta.ok) throw await leerError(respuesta)

  const disposicion = respuesta.headers.get("content-disposition")
  let nombreArchivo: string | undefined
  if (disposicion && disposicion.includes("filename=")) {
    const coincidencia = disposicion.match(/filename=["']?([^"';]+)["']?/)
    if (coincidencia) nombreArchivo = coincidencia[1]
  }
  const archivoBinario = await respuesta.blob()
  return { blob: archivoBinario, filename: nombreArchivo }
}
