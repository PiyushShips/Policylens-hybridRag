/**
 * Visits the built page in a real browser, for `scripts/ui/visit.py` (007 T9).
 *
 * It gets the backend's address, reads one question per line, and writes one result per line.
 * Asking is paid, so only visit.py starts this: it counts the cost and holds the key.
 */

import { execFileSync } from "node:child_process"
import { mkdtempSync } from "node:fs"
import { tmpdir } from "node:os"
import { join, resolve } from "node:path"
import { createInterface } from "node:readline"
import { chromium, type Page } from "@playwright/test"
import { preview } from "vite"
import type { Answer, Citation, ClaimEvent, Source } from "../src/api.ts"
import { dateOf, nameOf, pagesOf, policyAndSection } from "../src/words.ts"

interface Asked {
  question: string
  how: "example" | "typed"
  /** Where pictures go, without the end of the name. */
  picture: string
}

type Seen = { pieces: { at: number; text: string }[]; shown: number | null }

const FRONTEND = resolve(import.meta.dirname, "..")
const [backend = "", port = ""] = process.argv.slice(2)
const address = `http://localhost:${port}`
const say = (line: object) => process.stdout.write(JSON.stringify(line) + "\n")
const words = (text: string) => text.split(/\s+/).filter(Boolean)
const statusOf = (section: Citation) => (section.status === "superseded" ? "Superseded" : "Current")

/** Runs in the page before its own code: notes each piece of the stream, and when the ending is drawn. */
function watch() {
  const seen: Seen = { pieces: [], shown: null }
  Object.assign(window, { seen })
  const read = ReadableStreamDefaultReader.prototype.read
  const decoder = new TextDecoder()
  ReadableStreamDefaultReader.prototype.read = async function (this: ReadableStreamDefaultReader) {
    const result = await read.call(this)
    if (result.value) seen.pieces.push({ at: performance.now(), text: decoder.decode(result.value, { stream: true }) })
    return result
  } as typeof read
  new MutationObserver((_, observer) => {
    const link = [...document.querySelectorAll("main button")].some((one) => /^(How it was retrieved|See the .*it checked)$/.test(one.textContent!))
    if (!link) return
    observer.disconnect()
    requestAnimationFrame(() => setTimeout(() => (seen.shown = performance.now()))) // after it is drawn
  }).observe(document, { subtree: true, childList: true })
}

/** The stream as the API sent it, read separately from the page's own code. */
function eventsIn(text: string): { name: string; details: any }[] {
  return [...text.matchAll(/^event: (\w+)\ndata: (.*)$/gm)].map(([, name, data]) => ({ name: name!, details: JSON.parse(data!) }))
}

/** The policy text without its table and bullet symbols. */
function plain(text: string, heading: string): string[] {
  const lines = text.split("\n")
  if (lines[0] === heading) lines.shift()
  return words(
    lines
      .filter((line) => !/^[|-]{4,}$/.test(line))
      .map((line) => (line.startsWith("|") ? line.replaceAll("|", " ") : line.replace(/^- /, "")))
      .join(" "),
  )
}

async function visit(page: Page, { question, how, picture }: Asked) {
  const wrong: string[] = []
  const same = (what: string, shown: unknown, sent: unknown) => {
    if (JSON.stringify(shown) !== JSON.stringify(sent)) wrong.push(what)
  }
  let refused: { code: string; message: string } | null = null
  const contacted = new Set<string>()
  page.on("request", (request) => contacted.add(new URL(request.url()).origin))
  page.on("response", async (response) => {
    if (response.url().endsWith("/api/ask") && !response.ok()) refused = await response.json().catch(() => null)
  })
  page.on("pageerror", (error) => wrong.push(`an error in the page: ${error.message}`))

  await page.goto(address)
  await page.getByText("Ready", { exact: true }).waitFor({ timeout: 15_000 })
  if (how === "example") await page.getByRole("button", { name: question, exact: true }).click()
  else {
    await page.getByLabel("Your question").fill(question)
    await page.keyboard.press("Enter")
  }
  const alert = page.getByRole("alert")
  await page.waitForFunction(() => (window as any).seen.shown !== null || document.querySelector("[role=alert]"), undefined, { timeout: 45_000 })

  const seen: Seen = await page.evaluate(() => (window as any).seen)
  const events = eventsIn(seen.pieces.map((piece) => piece.text).join(""))
  const last = events.at(-1)
  same("the question", await page.getByRole("heading", { level: 1 }).innerText(), question)
  if (last?.name !== "answer") {
    const problem = last?.name === "error" ? last.details : refused
    const shown = await alert.innerText()
    if (problem) same("the error's text", shown, problem.message)
    await page.screenshot({ path: `${picture}-error.png` })
    return { error: problem?.code ?? "lost", error_shown: shown, differences: wrong }
  }

  const answer: Answer = last.details
  const claims = page.getByTestId("claim")
  same("the claims", await claims.allInnerTexts(), answer.claims.map((claim) => claim.text))
  const sent: ClaimEvent[] = events.slice(events.findLastIndex((event) => event.name === "discard") + 1, -1).map((event) => event.details)
  same("the claims sent one by one", sent.map(({ text, chunk_ids }) => ({ text, chunk_ids })), answer.claims)

  // Each claim's citations, in order.
  const byId = new Map(answer.citations.map((citation) => [citation.chunk_id, citation]))
  const cited = answer.claims.flatMap((claim) => claim.chunk_ids.map((id) => byId.get(id)!))
  const buttons = page.getByRole("list", { name: "Sources" }).getByRole("button")
  const names = cited.map((one) => nameOf(one) + (one.status === "superseded" ? " Superseded" : ""))
  same("the citations", (await buttons.allInnerTexts()).map((text) => words(text).join(" ")), names)
  const all = words(await page.locator("main").innerText()).join(" ")
  if (!all.includes(answer.warning)) wrong.push("the warning")
  if (answer.message && !all.includes(words(answer.message).join(" "))) wrong.push("the line about what wasn't found")
  if (answer.outcome === "not covered" && cited.length) wrong.push("citations under \"I don't know\"")
  await page.screenshot({ path: `${picture}-answer.png`, fullPage: true })

  let opened = 0
  const panel = page.getByRole("dialog")
  for (const [index, citation] of cited.entries()) {
    try {
      await buttons.nth(index).click()
      await panel.getByText(/^Version /).waitFor()
      const source: Source = await (await fetch(`${backend}/api/sources/${citation.chunk_id}`)).json()
      const heading = `${source.section}. ${source.heading}`
      const details = [statusOf(source), pagesOf(source), `Version ${source.version}`, `Effective ${dateOf(source.effective_date)}`]
      const expected = [source.title, heading, ...details].flatMap(words).concat(plain(source.text, heading))
      if (JSON.stringify(words(await panel.innerText())) === JSON.stringify(expected)) opened++
      else wrong.push(`the text of ${citation.chunk_id}`)
      if (index === 0) await page.screenshot({ path: `${picture}-source.png` })
      await panel.getByRole("button", { name: "Close" }).click()
      await panel.waitFor({ state: "detached" })
      if ((await claims.count()) !== answer.claims.length) wrong.push("the answer after closing a section")
    } catch {
      wrong.push(`${citation.chunk_id} didn't open`)
      break
    }
  }

  await page.getByRole("button", { name: /^(How it was retrieved|See the .*it checked)$/ }).click()
  await page.getByRole("heading", { level: 1, name: "How it was retrieved" }).waitFor()
  const rows = await page.locator("tbody tr").evaluateAll((all) => all.map((row) => (row as HTMLElement).innerText.split(/\s+/).filter(Boolean).join(" ")))
  const used = new Set(answer.citations.map((citation) => citation.chunk_id))
  const expected = answer.sections.map((one) =>
    words([one.rank, one.heading, policyAndSection(one), pagesOf(one), statusOf(one), used.has(one.chunk_id) ? "Cited" : "", one.score.toFixed(3)].join(" ")).join(" "),
  )
  same("the table of sections", rows, expected)
  same("the numbers above the table", await page.locator("dd").allInnerTexts(), [`${answer.sections.length}`, `${used.size}`, `${answer.usage.seconds.toFixed(2)} s`])
  await page.screenshot({ path: `${picture}-retrieval.png`, fullPage: true })
  const outside = [...contacted].filter((origin) => origin !== address && origin !== backend)
  if (outside.length) wrong.push(`other addresses contacted: ${outside.join(", ")}`)

  return {
    outcome: answer.outcome,
    claims: answer.claims.length,
    cited: cited.map((one) => one.chunk_id),
    citations: cited.length,
    citations_opened: opened,
    differences: wrong,
    milliseconds_added: Math.round((seen.shown! - seen.pieces.at(-1)!.at) * 10) / 10,
    seconds: answer.usage.seconds,
    attempts: answer.usage.attempts,
    cost_usd: answer.usage.cost_usd,
  }
}

const outDir = mkdtempSync(join(tmpdir(), "policylens-visit-"))
execFileSync("npx", ["vite", "build", "--bypass-lock", "--outDir", outDir], { cwd: FRONTEND, env: { ...process.env, VITE_API_URL: backend }, stdio: ["ignore", "ignore", "inherit"] })
const site = await preview({ root: FRONTEND, build: { outDir }, preview: { port: Number(port), strictPort: true }, logLevel: "error" })
const browser = await chromium.launch()
say({ browser: `Chromium ${browser.version()}` })
for await (const line of createInterface({ input: process.stdin })) {
  const page = await browser.newPage({ viewport: { width: 1280, height: 800 } })
  page.setDefaultTimeout(10_000)
  await page.addInitScript(watch)
  try {
    say(await visit(page, JSON.parse(line)))
  } catch (error) {
    // The page got stuck, or this script did. Either way it isn't a complete visit.
    say({ error: "visit_failed", error_shown: String(error).split("\n")[0], differences: ["the visit couldn't be finished"] })
  }
  await page.close()
}
await browser.close()
await site.close()
