import { expect, test } from "@playwright/test"
import { execFileSync, spawn } from "node:child_process"
import { cpSync, existsSync, mkdtempSync, readFileSync, readdirSync } from "node:fs"
import { createServer, type AddressInfo } from "node:net"
import { tmpdir } from "node:os"
import { join, resolve } from "node:path"
import { createServer as createVite, preview } from "vite"
import samples from "../samples.json" with { type: "json" }
import { start } from "../fake-backend.ts"
import { ask, isFinished } from "./helpers.ts"

const ROOT = resolve(import.meta.dirname, "../../..")
const KEY = "sk-made-up-1234567890"

async function freePort(): Promise<number> {
  const server = createServer().listen(0, "127.0.0.1")
  await new Promise((done) => server.once("listening", done))
  const { port } = server.address() as AddressInfo
  await new Promise((done) => server.close(done))
  return port
}

for (const name of ["one", "another"]) {
  test(`a build for ${name} backend address calls only that one, and holds no key`, async ({ page }) => {
    const port = await freePort()
    const backend = `http://127.0.0.1:${port}`
    const outDir = mkdtempSync(join(tmpdir(), "policylens-build-"))
    // Tests build at the same time. That is safe, because each build has its own folder.
    execFileSync("npx", ["vite", "build", "--bypass-lock", "--outDir", outDir], {
      env: { ...process.env, VITE_API_URL: `${backend}/`, OPENAI_API_KEY: KEY },
      stdio: "pipe",
    })
    const files = readdirSync(outDir, { recursive: true, withFileTypes: true }).filter((file) => file.isFile())
    expect(files.length).toBeGreaterThan(2)
    for (const file of files) {
      expect(readFileSync(join(file.parentPath, file.name), "utf8")).not.toMatch(/sk-[\w-]{8}|OPENAI/)
    }

    const fake = start(port)
    const site = await preview({ root: resolve(ROOT, "frontend"), build: { outDir }, preview: { port: await freePort() } })
    try {
      const called = new Set<string>()
      page.on("request", (request) => called.add(new URL(request.url()).origin))
      const address = new URL(site.resolvedUrls!.local[0]!).origin
      await page.goto(address)
      await expect(page.getByRole("status")).toHaveText("Ready")
      await ask(page, "Which backend is this?")
      await isFinished(page)
      expect([...called].sort()).toEqual([backend, address].sort())
    } finally {
      await site.close()
      fake.close()
    }
  })
}

/** Free: with no key, the real backend is ready and has every section, but can't pay for an answer. */
test("the page can use the real backend (needs data/app, which isn't in git)", async ({ page }) => {
  test.skip(!existsSync(join(ROOT, "data/app/manifest.json")), "data/app isn't in git")
  test.setTimeout(60_000)
  const [port, pagePort] = [await freePort(), await freePort()]
  const address = `http://localhost:${pagePort}`
  // A copy, because only one program can use an index at a time.
  const data = mkdtempSync(join(tmpdir(), "policylens-data-"))
  cpSync(join(ROOT, "data/app"), data, { recursive: true })
  const { OPENAI_API_KEY: _, ...environment } = process.env
  const backend = spawn("uv", ["run", "python", "-m", "policylens.api"], {
    cwd: ROOT,
    env: { ...environment, PORT: String(port), POLICYLENS_DATA: data, POLICYLENS_ALLOWED_ORIGINS: address },
    stdio: "ignore",
  })
  process.env.VITE_API_URL = `http://127.0.0.1:${port}`
  const site = await createVite({ root: resolve(ROOT, "frontend"), server: { port: pagePort }, logLevel: "error" })
  try {
    await site.listen()
    await expect
      .poll(() => fetch(`http://127.0.0.1:${port}/api/health`).then((reply) => reply.status, () => 0), { timeout: 40_000 })
      .toBe(200)
    await page.goto(address)
    await expect(page.getByRole("status")).toHaveText("Ready")

    const module = "/src/api.ts" // the page's own code, run in the page
    const source = await page.evaluate(async (path) => (await import(path)).getSource("HR-01:6:1"), module)
    expect(source).toMatchObject({ chunk_id: "HR-01:6:1", title: "Annual Leave Policy", section: "6" })
    expect(Object.keys(source).sort()).toEqual(Object.keys(samples.source).sort())

    await ask(page, "Is anyone there?")
    await expect(page.getByRole("alert")).toHaveText(samples.stream_errors.failed.message)
  } finally {
    delete process.env.VITE_API_URL
    await site.close()
    backend.kill()
  }
})
