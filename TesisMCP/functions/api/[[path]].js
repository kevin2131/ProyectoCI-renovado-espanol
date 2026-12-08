const METODOS_PERMITIDOS = new Set(["GET", "HEAD", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"])

const ENCABEZADOS_SALTO = new Set([
  "connection",
  "keep-alive",
  "proxy-connection",
  "proxy-authenticate",
  "proxy-authorization",
  "te",
  "trailer",
  "transfer-encoding",
  "upgrade",
])

const CABECERAS_PRIVADAS_ENTRANTES = new Set([
  "forwarded",
  "x-real-ip",
  "true-client-ip",
  "cf-connecting-ip",
  "cf-ipcountry",
  "cf-ray",
  "cf-visitor",
])

function origenApiFijo(valor) {
  if (typeof valor !== "string" || !valor.trim()) return null

  try {
    const url = new URL(valor)
    const loopback = new Set(["localhost", "127.0.0.1", "[::1]"]).has(url.hostname.toLowerCase())
    if (
      url.username || url.password || url.search || url.hash ||
      (url.pathname !== "/" && url.pathname !== "") ||
      (url.protocol !== "https:" && !(url.protocol === "http:" && loopback))
    ) return null
    return url.origin
  } catch {
    return null
  }
}

function obtenerHostsBypassPermitidos(valor) {
  if (typeof valor !== "string") return new Set()
  return new Set(
    valor
      .split(",")
      .map((host) => host.trim().toLowerCase())
      .filter((host) => host && /^[a-z0-9.-]+$/.test(host) && !host.startsWith(".") && !host.endsWith(".")),
  )
}

function esCabeceraEntranteBloqueada(nombre) {
  const normalizado = nombre.toLowerCase()
  return ENCABEZADOS_SALTO.has(normalizado) ||
    CABECERAS_PRIVADAS_ENTRANTES.has(normalizado) ||
    normalizado === "host" ||
    normalizado === "content-length" ||
    normalizado === "accept-encoding" ||
    normalizado.startsWith("x-forwarded-") ||
    normalizado.startsWith("x-vercel-") ||
    normalizado.startsWith("cf-")
}

function esCabeceraSalto(nombre) {
  const normalizado = nombre.toLowerCase()
  return ENCABEZADOS_SALTO.has(normalizado) ||
    normalizado === "server" ||
    normalizado === "x-powered-by" ||
    normalizado.startsWith("x-vercel-") ||
    normalizado.startsWith("cf-")
}

function obtenerCabecerasNominadas(encabezados) {
  return new Set(
    (encabezados.get("connection") || "")
      .split(",")
      .map((nombre) => nombre.trim().toLowerCase())
      .filter((nombre) => /^[!#$%&'*+.^_`|~0-9a-z-]+$/.test(nombre)),
  )
}

function obtenerCookiesSeparadas(encabezados) {
  if (typeof encabezados.getAll === "function") return encabezados.getAll("Set-Cookie")
  if (typeof encabezados.getSetCookie === "function") return encabezados.getSetCookie()
  const unico = encabezados.get("Set-Cookie")
  return unico ? [unico] : []
}

function quitarDominio(cookie) {
  return cookie
    .split(";")
    .filter((atributo, indice) => indice === 0 || !/^\s*domain\s*=/i.test(atributo))
    .join(";")
}

function respuestaError(estado, detalle) {
  return new Response(JSON.stringify({ detail: detalle }), {
    status: estado,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Cache-Control": "private, no-store, max-age=0",
      Pragma: "no-cache",
      Vary: "Cookie",
      "X-Content-Type-Options": "nosniff",
    },
  })
}

function copiarEncabezadosRespuesta(encabezadosOrigen) {
  const encabezados = new Headers()
  const nominadas = obtenerCabecerasNominadas(encabezadosOrigen)
  for (const [nombre, valor] of encabezadosOrigen) {
    if (
      nombre.toLowerCase() === "set-cookie" ||
      esCabeceraSalto(nombre) ||
      nominadas.has(nombre.toLowerCase())
    ) continue
    encabezados.append(nombre, valor)
  }

  const variaciones = (encabezados.get("Vary") || "")
    .split(",")
    .map((valor) => valor.trim())
    .filter(Boolean)
  if (!variaciones.some((valor) => valor.toLowerCase() === "cookie") && !variaciones.includes("*")) {
    variaciones.push("Cookie")
  }
  encabezados.set("Vary", variaciones.includes("*") ? "*" : variaciones.join(", "))
  encabezados.set("Cache-Control", "private, no-store, max-age=0")
  encabezados.set("Pragma", "no-cache")
  encabezados.set("X-Content-Type-Options", "nosniff")

  if (!nominadas.has("set-cookie")) {
    for (const cookie of obtenerCookiesSeparadas(encabezadosOrigen)) {
      encabezados.append("Set-Cookie", quitarDominio(cookie))
    }
  }
  return encabezados
}

function destinoRedireccionValido(location, origenApi, urlApi) {
  if (!location) return null
  try {
    const destino = new URL(location, urlApi)
    if (
      destino.origin !== origenApi || destino.username || destino.password ||
      (destino.pathname !== "/api" && !destino.pathname.startsWith("/api/"))
    ) return null
    return destino
  } catch {
    return null
  }
}

export async function onRequest({ request, env }) {
  const origenApi = origenApiFijo(env?.TESISMCP_API_ORIGIN)
  if (!origenApi) return respuestaError(503, "El proxy de API no está disponible.")

  if (!METODOS_PERMITIDOS.has(request.method.toUpperCase())) {
    return respuestaError(405, "Método no permitido.")
  }

  let urlEntrante
  try {
    urlEntrante = new URL(request.url)
  } catch {
    return respuestaError(400, "Solicitud no válida.")
  }
  if (urlEntrante.pathname !== "/api" && !urlEntrante.pathname.startsWith("/api/")) {
    return respuestaError(404, "Ruta no disponible.")
  }

  const urlApi = new URL(`${urlEntrante.pathname}${urlEntrante.search}`, origenApi)
  const encabezadosSolicitud = new Headers()
  const nominadasSolicitud = obtenerCabecerasNominadas(request.headers)
  for (const [nombre, valor] of request.headers) {
    if (
      !esCabeceraEntranteBloqueada(nombre) &&
      !nominadasSolicitud.has(nombre.toLowerCase())
    ) encabezadosSolicitud.append(nombre, valor)
  }
  encabezadosSolicitud.set("Cache-Control", "no-cache, no-store")

  const tokenBypassVercel = env?.TESISMCP_VERCEL_PROTECTION_BYPASS
  const urlApiFija = new URL(origenApi)
  const hostApi = urlApiFija.hostname.toLowerCase()
  const hostsBypassPermitidos = obtenerHostsBypassPermitidos(
    env?.TESISMCP_VERCEL_PROTECTION_ALLOWED_HOSTS,
  )
  if (
    typeof tokenBypassVercel === "string" && tokenBypassVercel &&
    urlApiFija.port === "" && hostApi.endsWith(".vercel.app") &&
    hostsBypassPermitidos.has(hostApi)
  ) {
    encabezadosSolicitud.set("x-vercel-protection-bypass", tokenBypassVercel)
  }

  const opciones = {
    method: request.method,
    headers: encabezadosSolicitud,
    redirect: "manual",
    cache: "no-store",
    signal: request.signal,
  }
  if (request.method !== "GET" && request.method !== "HEAD" && request.body) {
    // Se conserva el stream entrante; el proxy no almacena el cuerpo completo en memoria.
    opciones.body = request.body
  }

  let respuestaApi
  try {
    respuestaApi = await fetch(urlApi, opciones)
  } catch {
    return respuestaError(502, "No se pudo contactar la API.")
  }

  const encabezadosRespuesta = copiarEncabezadosRespuesta(respuestaApi.headers)
  if ([301, 302, 303, 307, 308].includes(respuestaApi.status)) {
    if (obtenerCabecerasNominadas(respuestaApi.headers).has("location")) {
      return respuestaError(502, "La API devolvió una redirección no permitida.")
    }
    const locationCrudo = respuestaApi.headers.get("Location")
    let esOAuthZoteroPermitido = false
    if (urlEntrante.pathname === "/api/v1/integrations/zotero/connect" && locationCrudo) {
      try {
        const destinoZotero = new URL(locationCrudo)
        if (
          destinoZotero.protocol === "https:" &&
          destinoZotero.hostname === "www.zotero.org" &&
          destinoZotero.pathname === "/oauth/authorize"
        ) {
          encabezadosRespuesta.set("Location", destinoZotero.href)
          esOAuthZoteroPermitido = true
        }
      } catch {
        esOAuthZoteroPermitido = false
      }
    }
    if (!esOAuthZoteroPermitido) {
      const destino = destinoRedireccionValido(
        locationCrudo,
        origenApi,
        urlApi,
      )
      if (!destino) return respuestaError(502, "La API devolvió una redirección no permitida.")
      const urlFrontend = new URL(`${destino.pathname}${destino.search}${destino.hash}`, urlEntrante.origin)
      encabezadosRespuesta.set("Location", urlFrontend.href)
    }
  }

  return new Response(respuestaApi.body, {
    status: respuestaApi.status,
    statusText: respuestaApi.statusText,
    headers: encabezadosRespuesta,
  })
}
