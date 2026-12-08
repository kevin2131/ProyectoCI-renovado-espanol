// Navegador real para el caso documental de scripts/qa_local.py.
import assert from "node:assert/strict"
import fs from "node:fs"
import { createRequire } from "node:module"

const require = createRequire(process.env.TESISMCP_QA_PACKAGE_JSON)
const { chromium } = require("@playwright/test")
const base = process.env.TESISMCP_QA_BROWSER_URL
const project = process.env.TESISMCP_QA_PROJECT_ID
const password = process.env.TESISMCP_QA_PASSWORD
const screenshots = process.env.TESISMCP_QA_SCREENSHOTS
assert(base && project && password && screenshots, "Falta configuración de QA navegador")
fs.mkdirSync(screenshots, { recursive: true })

const browser = await chromium.launch({
  executablePath: "/usr/bin/google-chrome",
  headless: true,
  args: ["--no-sandbox"],
})

async function visit(role, email, pages) {
  const context = await browser.newContext({ viewport: { width: 1440, height: 900 } })
  const page = await context.newPage()
  const errors = []
  page.on("pageerror", error => errors.push(error.message))
  page.on("console", message => {
    if (message.type() === "error") errors.push(message.text())
  })
  page.on("response", response => {
    if (response.url().includes("/api/") && response.status() >= 400) {
      errors.push(`HTTP ${response.status()} ${response.url()}`)
    }
  })
  await page.goto(`${base}/proyectos/${project}/${pages[0]}`, { waitUntil: "domcontentloaded" })
  await page.getByLabel("Correo electrónico").fill(email)
  await page.getByLabel("Contraseña").fill(password)
  await page.locator("form").getByRole("button", { name: "Iniciar sesión" }).click()
  await page.waitForURL(url => url.pathname.includes(`/proyectos/${project}`), { timeout: 20000 })
  for (const route of pages) {
    await page.goto(`${base}/proyectos/${project}/${route}`, { waitUntil: "domcontentloaded" })
    await page.getByText("Prueba local de trazabilidad documental", { exact: false }).first().waitFor({ timeout: 20000 })
    const text = await page.locator("body").innerText()
    assert(!text.includes("No se pudo mostrar esta vista"), `${role}/${route}: error de pantalla`)
    assert(!text.includes("Iniciar sesión"), `${role}/${route}: sesión perdida`)
    await page.screenshot({ path: `${screenshots}/${role}-${route}.png`, fullPage: true })
  }
  assert.deepEqual(errors, [], `${role}: errores del navegador/API`)
  console.log(`${role}: ${pages.join(", ")} OK`)
  await context.close()
}

try {
  await visit("owner", "qa.owner@local.test", ["fuentes", "editor", "asesor", "artefactos"])
  await visit("advisor", "qa.advisor@local.test", ["asesor", "revision"])
  console.log("BROWSER_OK")
} finally {
  await browser.close()
}
