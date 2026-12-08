import assert from "node:assert/strict"
import { readFile } from "node:fs/promises"
import { onRequest } from "../functions/api/[[path]].js"

const tests = []

function test(name, run) {
  tests.push({ name, run })
}

const origenFrontend = "https://web.example.test"
const origenApi = "https://api.example.test"

test("el destino usa el origen fijo y descarta Host y cabeceras de proxy entrantes", async () => {
  const request = new Request(`${origenFrontend}/api/v1/projects?offset=4`, {
    headers: {
      "X-Forwarded-Host": "attacker.example",
      "X-Forwarded-Proto": "http",
      "X-Forwarded-For": "192.0.2.10",
      "CF-Connecting-IP": "192.0.2.11",
      "X-Real-IP": "192.0.2.12",
      "X-Vercel-Id": "caller-value",
      Connection: "X-Request-Hop, Proxy-Connection",
      "X-Request-Hop": "no-forward",
      "Proxy-Connection": "keep-alive",
      Cookie: "sessionid=synthetic",
      Origin: origenFrontend,
      Referer: `${origenFrontend}/acceso`,
      "X-CSRFToken": "csrf-synthetic",
    },
  })
  let destino
  let encabezados
  const fetchOriginal = globalThis.fetch
  globalThis.fetch = async (url, opciones) => {
    destino = url.toString()
    encabezados = opciones.headers
    return new Response('{"projects":[]}', { headers: { "Content-Type": "application/json" } })
  }
  try {
    const response = await onRequest({ request, env: { TESISMCP_API_ORIGIN: origenApi } })
    assert.equal(destino, `${origenApi}/api/v1/projects?offset=4`)
    assert.equal(encabezados.get("cookie"), "sessionid=synthetic")
    assert.equal(encabezados.get("origin"), origenFrontend)
    assert.equal(encabezados.get("referer"), `${origenFrontend}/acceso`)
    assert.equal(encabezados.get("x-csrftoken"), "csrf-synthetic")
    for (const header of ["host", "x-forwarded-host", "x-forwarded-proto", "x-forwarded-for", "cf-connecting-ip", "x-real-ip", "x-vercel-id", "connection", "x-request-hop", "proxy-connection"]) {
      assert.equal(encabezados.has(header), false, `${header} no debe llegar al origen`)
    }
    assert.equal(encabezados.get("cache-control"), "no-cache, no-store")
    assert.match(response.headers.get("cache-control"), /no-store/)
  } finally {
    globalThis.fetch = fetchOriginal
  }
})

test("reenvía el cuerpo como stream sin consumirlo ni copiarlo a memoria", async () => {
  const stream = new ReadableStream({
    start(controller) {
      controller.enqueue(new TextEncoder().encode('{"name":"prueba"}'))
      controller.close()
    },
  })
  const request = new Request(`${origenFrontend}/api/v1/projects`, {
    method: "POST",
    body: stream,
    duplex: "half",
    headers: { "Content-Type": "application/json", Origin: origenFrontend },
  })
  let cuerpoReenviado
  let cache
  const fetchOriginal = globalThis.fetch
  globalThis.fetch = async (_url, opciones) => {
    cuerpoReenviado = opciones.body
    cache = opciones.cache
    return new Response("{}", { status: 201 })
  }
  try {
    await onRequest({ request, env: { TESISMCP_API_ORIGIN: origenApi } })
    assert.strictEqual(cuerpoReenviado, request.body)
    assert.equal(cache, "no-store")
  } finally {
    globalThis.fetch = fetchOriginal
  }
})

test("el bypass de Vercel se añade solo al host exacto autorizado por el servidor", async () => {
  const request = new Request(`${origenFrontend}/api/v1/projects`, {
    headers: { "x-vercel-protection-bypass": "valor-controlado-por-cliente" },
  })
  const fetchOriginal = globalThis.fetch
  let encabezados
  globalThis.fetch = async (_url, opciones) => {
    encabezados = opciones.headers
    return new Response("{}")
  }
  try {
    await onRequest({
      request,
      env: {
        TESISMCP_API_ORIGIN: "https://api-sintetica.vercel.app",
        TESISMCP_VERCEL_PROTECTION_BYPASS: "bypass-sintetico-del-servidor",
        TESISMCP_VERCEL_PROTECTION_ALLOWED_HOSTS: "api-sintetica.vercel.app",
      },
    })
    assert.equal(encabezados.get("x-vercel-protection-bypass"), "bypass-sintetico-del-servidor")

    await onRequest({
      request,
      env: {
        TESISMCP_API_ORIGIN: "https://otro-proyecto.vercel.app",
        TESISMCP_VERCEL_PROTECTION_BYPASS: "bypass-sintetico-del-servidor",
        TESISMCP_VERCEL_PROTECTION_ALLOWED_HOSTS: "api-sintetica.vercel.app",
      },
    })
    assert.equal(encabezados.has("x-vercel-protection-bypass"), false)

    await onRequest({
      request,
      env: {
        TESISMCP_API_ORIGIN: "https://api-sintetica.vercel.app",
        TESISMCP_VERCEL_PROTECTION_BYPASS: "bypass-sintetico-del-servidor",
      },
    })
    assert.equal(encabezados.has("x-vercel-protection-bypass"), false)

    await onRequest({
      request,
      env: {
        TESISMCP_API_ORIGIN: "https://api-sintetica.vercel.app:8443",
        TESISMCP_VERCEL_PROTECTION_BYPASS: "bypass-sintetico-del-servidor",
        TESISMCP_VERCEL_PROTECTION_ALLOWED_HOSTS: "api-sintetica.vercel.app",
      },
    })
    assert.equal(encabezados.has("x-vercel-protection-bypass"), false)

    await onRequest({
      request,
      env: {
        TESISMCP_API_ORIGIN: "https://otro-proyecto.vercel.app",
        TESISMCP_VERCEL_PROTECTION_BYPASS: "bypass-sintetico-del-servidor",
        TESISMCP_VERCEL_PROTECTION_ALLOWED_HOSTS: "*.vercel.app",
      },
    })
    assert.equal(encabezados.has("x-vercel-protection-bypass"), false)

    await onRequest({
      request,
      env: {
        TESISMCP_API_ORIGIN: "https://api-sintetica.vercel.app.evil.test",
        TESISMCP_VERCEL_PROTECTION_BYPASS: "bypass-sintetico-del-servidor",
        TESISMCP_VERCEL_PROTECTION_ALLOWED_HOSTS: "api-sintetica.vercel.app.evil.test",
      },
    })
    assert.equal(encabezados.has("x-vercel-protection-bypass"), false)
  } finally {
    globalThis.fetch = fetchOriginal
  }
})

test("conserva cookies Set-Cookie separadas, elimina Domain y no almacena sesión", async () => {
  const request = new Request(`${origenFrontend}/api/v1/auth/session/`)
  const fetchOriginal = globalThis.fetch
  globalThis.fetch = async () => {
    const headers = new Headers({
      "Content-Type": "application/json",
      "Vary": "Accept-Encoding",
      Server: "django-interno",
      "X-Powered-By": "servidor-interno",
    })
    headers.set("Connection", "X-Response-Hop, Proxy-Connection")
    headers.set("X-Response-Hop", "no-forward")
    headers.set("Proxy-Connection", "keep-alive")
    headers.append("Set-Cookie", "sessionid=synthetic; Expires=Wed, 10 Nov 2027 23:59:59 GMT; Domain=api.example.test; Path=/; HttpOnly; SameSite=Lax")
    headers.append("Set-Cookie", "csrftoken=csrf-synthetic; Domain=.example.test; Path=/; Secure; SameSite=Lax")
    return new Response('{"authenticated":false}', { headers })
  }
  try {
    const response = await onRequest({ request, env: { TESISMCP_API_ORIGIN: origenApi } })
    const cookies = response.headers.getSetCookie()
    assert.equal(cookies.length, 2)
    assert.match(cookies[0], /^sessionid=synthetic;/)
    assert.match(cookies[1], /^csrftoken=csrf-synthetic;/)
    assert.doesNotMatch(cookies.join("\n"), /Domain=/i)
    assert.equal(response.headers.get("cache-control"), "private, no-store, max-age=0")
    assert.equal(response.headers.get("pragma"), "no-cache")
    assert.match(response.headers.get("vary"), /Accept-Encoding/i)
    assert.match(response.headers.get("vary"), /Cookie/i)
    assert.equal(response.headers.has("server"), false)
    assert.equal(response.headers.has("x-powered-by"), false)
    assert.equal(response.headers.has("connection"), false)
    assert.equal(response.headers.has("x-response-hop"), false)
    assert.equal(response.headers.has("proxy-connection"), false)
  } finally {
    globalThis.fetch = fetchOriginal
  }
})

test("reescribe redirecciones internas al origen del frontend y bloquea las externas", async () => {
  const request = new Request(`${origenFrontend}/api/v1/auth/login`)
  const fetchOriginal = globalThis.fetch
  try {
    globalThis.fetch = async () => new Response(null, {
      status: 302,
      headers: { Location: "/api/v1/auth/login/?continuar=1" },
    })
    const interna = await onRequest({ request, env: { TESISMCP_API_ORIGIN: origenApi } })
    assert.equal(interna.status, 302)
    assert.equal(interna.headers.get("location"), `${origenFrontend}/api/v1/auth/login/?continuar=1`)

    globalThis.fetch = async () => new Response(null, {
      status: 302,
      headers: { Location: "https://attacker.example/robar-cookie" },
    })
    const externa = await onRequest({ request, env: { TESISMCP_API_ORIGIN: origenApi } })
    assert.equal(externa.status, 502)
    assert.equal(externa.headers.has("location"), false)
    assert.doesNotMatch(await externa.text(), /attacker\.example/)

    globalThis.fetch = async () => new Response(null, {
      status: 302,
      headers: { Location: "https://api.example.test/admin/" },
    })
    const fueraDeApi = await onRequest({ request, env: { TESISMCP_API_ORIGIN: origenApi } })
    assert.equal(fueraDeApi.status, 502)

    globalThis.fetch = async () => {
      const headers = new Headers({ Location: "/api/v1/auth/login/?continuar=1" })
      headers.set("Connection", "Location")
      return new Response(null, { status: 302, headers })
    }
    const locationDeSalto = await onRequest({ request, env: { TESISMCP_API_ORIGIN: origenApi } })
    assert.equal(locationDeSalto.status, 502)
  } finally {
    globalThis.fetch = fetchOriginal
  }
})

test("falla cerrado para origen inválido, rutas fuera de API y métodos no permitidos", async () => {
  const fetchOriginal = globalThis.fetch
  globalThis.fetch = async () => { throw new Error("no debería invocarse") }
  try {
    const request = new Request(`${origenFrontend}/api/v1/projects`)
    for (const env of [
      {},
      { TESISMCP_API_ORIGIN: "http://api.example.test" },
      { TESISMCP_API_ORIGIN: "https://usuario:clave@api.example.test" },
      { TESISMCP_API_ORIGIN: "https://api.example.test/ruta" },
    ]) {
      assert.equal((await onRequest({ request, env })).status, 503)
    }
    assert.equal((await onRequest({
      request: new Request(`${origenFrontend}/admin/`),
      env: { TESISMCP_API_ORIGIN: origenApi },
    })).status, 404)
    assert.equal((await onRequest({
      request: {
        url: `${origenFrontend}/api/v1/projects`,
        method: "TRACE",
        headers: new Headers(),
        body: null,
        signal: new AbortController().signal,
      },
      env: { TESISMCP_API_ORIGIN: origenApi },
    })).status, 405)
  } finally {
    globalThis.fetch = fetchOriginal
  }
})

test("los fallos de origen producen 502 genérico sin detalles internos", async () => {
  const fetchOriginal = globalThis.fetch
  globalThis.fetch = async () => { throw new Error("postgres://secreto-interno") }
  try {
    const response = await onRequest({
      request: new Request(`${origenFrontend}/api/v1/projects`),
      env: { TESISMCP_API_ORIGIN: origenApi },
    })
    assert.equal(response.status, 502)
    assert.doesNotMatch(await response.text(), /secreto-interno/)
  } finally {
    globalThis.fetch = fetchOriginal
  }
})

test("_routes.json invoca Functions solo bajo /api/*", async () => {
  const routes = JSON.parse(await readFile(new URL("../public/_routes.json", import.meta.url), "utf8"))
  assert.equal(routes.version, 1)
  assert.deepEqual(routes.include, ["/api/*"])
  assert.deepEqual(routes.exclude, [])
})

test("permite redirección OAuth hacia www.zotero.org/oauth/authorize solo en /api/v1/integrations/zotero/connect", async () => {
  const fetchOriginal = globalThis.fetch
  globalThis.fetch = async (url) => {
    const destino = url.toString().includes("evil")
      ? "https://evil.example/oauth/authorize?oauth_token=bad"
      : "https://www.zotero.org/oauth/authorize?oauth_token=ok123"
    return new Response(null, {
      status: 302,
      headers: { Location: destino },
    })
  }
  try {
    const okResp = await onRequest({
      request: new Request(`${origenFrontend}/api/v1/integrations/zotero/connect`),
      env: { TESISMCP_API_ORIGIN: origenApi },
    })
    assert.equal(okResp.status, 302)
    assert.equal(okResp.headers.get("Location"), "https://www.zotero.org/oauth/authorize?oauth_token=ok123")

    const badResp = await onRequest({
      request: new Request(`${origenFrontend}/api/v1/integrations/zotero/connect?evil=1`),
      env: { TESISMCP_API_ORIGIN: origenApi },
    })
    assert.equal(badResp.status, 502)
  } finally {
    globalThis.fetch = fetchOriginal
  }
})

let errores = 0
for (const { name, run } of tests) {
  try {
    await run()
    console.log(`PASS ${name}`)
  } catch (error) {
    errores += 1
    console.error(`FAIL ${name}`)
    console.error(error)
  }
}
console.log(`Resultado de proxy: ${tests.length - errores}/${tests.length} pruebas; exit ${errores ? 1 : 0}`)
if (errores) process.exitCode = 1
