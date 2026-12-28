import { defineConfig, devices } from "@playwright/test"
import { BACKEND, PAGE } from "./tests/addresses.ts"

export default defineConfig({
  testDir: "tests/browser",
  fullyParallel: true,
  forbidOnly: !!process.env.CI,
  reporter: [["list"]],
  use: { baseURL: PAGE },
  projects: [
    { name: "chromium", use: devices["Desktop Chrome"] },
    { name: "webkit", use: devices["Desktop Safari"] },
  ],
  webServer: [
    { command: "node tests/fake-backend.ts", url: `${BACKEND}/api/health` },
    {
      command: `npx vite build --outDir build/test && npx vite preview --outDir build/test --port ${new URL(PAGE).port} --strictPort`,
      url: PAGE,
      env: { VITE_API_URL: BACKEND },
    },
  ],
})
