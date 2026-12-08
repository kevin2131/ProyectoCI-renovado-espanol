import { expect, test } from "@playwright/test"

const csrfSintetico = "token-csrf-de-prueba"

test.beforeEach(async ({ page }) => {
  await page.route("**/api/v1/auth/session/", async (ruta) => {
    await ruta.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        authenticated: false,
        user: null,
        csrf_token: csrfSintetico,
      }),
    })
  })

  await page.goto("/")
  await expect(
    page.getByRole("heading", { name: "Iniciar sesión" }),
  ).toBeVisible()
})

test("muestra el formulario de acceso y sus campos", async ({ page }) => {
  await expect(page.getByLabel("Correo electrónico")).toHaveAttribute(
    "type",
    "email",
  )
  await expect(page.getByRole("textbox", { name: "Contraseña" })).toHaveAttribute(
    "type",
    "password",
  )
  await expect(
    page.locator("form").getByRole("button", { name: "Iniciar sesión" }),
  ).toBeEnabled()
})

test("adapta el acceso a móvil y permite mostrar la contraseña", async ({
  page,
}) => {
  await page.setViewportSize({ width: 390, height: 844 })

  await expect(
    page.locator(".ed-auth-mobile-brand").getByText("TesIA", { exact: true }),
  ).toBeVisible()
  await expect(
    page.getByText("Tu tesis, organizada y acompañada."),
  ).toBeVisible()
  await expect(page.locator(".ed-auth-card")).toHaveCSS("border-radius", "20px")

  await page.getByRole("button", { name: "Mostrar contraseña" }).click()
  await expect(
    page.getByRole("textbox", { name: "Contraseña" }),
  ).toHaveAttribute("type", "text")
  await page.getByRole("button", { name: "Ocultar contraseña" }).click()
  await expect(
    page.getByRole("textbox", { name: "Contraseña" }),
  ).toHaveAttribute("type", "password")

  await page.getByRole("button", { name: "Registrarse" }).click()
  await expect(page.getByLabel("Nombre completo")).toBeVisible()
  await expect(page.getByLabel("Confirmar contraseña")).toBeVisible()
})

test("envía credenciales con CSRF y presenta el rechazo del servidor", async ({
  page,
}) => {
  let solicitudRecibida: object | null = null

  await page.route("**/api/v1/auth/login/", async (ruta) => {
    solicitudRecibida = {
      csrf: await ruta.request().headerValue("x-csrftoken"),
      carga: ruta.request().postDataJSON(),
    }
    await ruta.fulfill({
      status: 401,
      contentType: "application/json",
      body: JSON.stringify({ detail: "Correo o contraseña incorrectos" }),
    })
  })

  await page.getByLabel("Correo electrónico").fill("tesista@ejemplo.test")
  await page.getByRole("textbox", { name: "Contraseña" }).fill("clave-sintetica")
  await page.locator("form").getByRole("button", { name: "Iniciar sesión" }).click()

  await expect(page.getByRole("alert")).toContainText(
    "Correo o contraseña incorrectos",
  )
  expect(solicitudRecibida).toEqual({
    csrf: csrfSintetico,
    carga: { email: "tesista@ejemplo.test", password: "clave-sintetica" },
  })
})

test("conserva el enlace de invitación al cerrar otra sesión", async ({ page }) => {
  await page.unroute("**/api/v1/auth/session/")
  let autenticado = true
  await page.route("**/api/v1/auth/session/", async (ruta) => {
    await ruta.fulfill({
      status: 200,
      contentType: "application/json",
      body: JSON.stringify({
        authenticated: autenticado,
        user: autenticado ? { id: "1", email: "actual@ejemplo.test", display_name: "Actual" } : null,
        csrf_token: csrfSintetico,
      }),
    })
  })
  await page.route("**/api/v1/auth/invitaciones/verificar/", async (ruta) => {
    await ruta.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ valida: true, correo: "invitado@ejemplo.test" }) })
  })
  await page.route("**/api/v1/auth/logout/", async (ruta) => {
    autenticado = false
    await ruta.fulfill({ status: 200, contentType: "application/json", body: JSON.stringify({ authenticated: false }) })
  })

  await page.goto("/cuenta/aceptar-invitacion#token=token-sintetico")
  await page.getByRole("button", { name: "Cerrar sesión y continuar" }).click()

  await expect(page).toHaveURL(/\/cuenta\/aceptar-invitacion#token=token-sintetico$/)
  await expect(page.getByLabel("Correo invitado")).toHaveValue("invitado@ejemplo.test")
  await expect(page.getByRole("button", { name: "Crear cuenta" })).toBeVisible()
})
