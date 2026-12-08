import { defineConfig, devices } from "@playwright/test"

const puerto = Number(process.env.TESISMCP_PUERTO_E2E ?? 4173)
const urlBase = `http://127.0.0.1:${puerto}`

export default defineConfig({
  testDir: "./tests/e2e",
  fullyParallel: true,
  forbidOnly: Boolean(process.env.CI),
  retries: process.env.CI ? 1 : 0,
  reporter: "list",
  use: {
    baseURL: urlBase,
    trace: "retain-on-failure",
    screenshot: "only-on-failure",
    ...devices["Desktop Chrome"],
    launchOptions: process.env.TESISMCP_CHROMIUM_EXECUTABLE
      ? { executablePath: process.env.TESISMCP_CHROMIUM_EXECUTABLE }
      : undefined,
  },
  projects: [
    {
      name: "chromium",
      use: { ...devices["Desktop Chrome"] },
    },
  ],
  webServer: {
    command: `pnpm dev --host 127.0.0.1 --port ${puerto} --strictPort`,
    url: urlBase,
    reuseExistingServer: !process.env.CI,
    timeout: 30_000,
  },
})
