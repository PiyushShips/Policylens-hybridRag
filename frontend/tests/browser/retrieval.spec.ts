import { expect, test, type Page } from "@playwright/test"
import { LABEL } from "../../src/words.ts"
import { written } from "../fake-backend.ts"
import samples from "../samples.json" with { type: "json" }
import { ask, claims, isFinished, plan } from "./helpers.ts"
import { checkPage, reaction } from "./page-checks.ts"

type Answer = typeof samples.answers.answered
const answers = samples.answers as unknown as Record<string, Answer>
const PHONE = { width: 390, height: 844 }
const NAMES: Record<string, string> = {
  answered: "How it was retrieved",
  "partly answered": "How it was retrieved",
  "not covered": "See the 8 sections it checked",
}

const title = (page: Page) => page.getByRole("heading", { level: 1, name: "How it was retrieved" })
const back = (page: Page) => page.getByRole("button", { name: "Back to answer" })
const rows = (page: Page) => page.getByRole("table").locator("tbody tr")
const link = (page: Page, name = NAMES.answered!) => page.getByRole("button", { name, exact: true })
const panel = (page: Page) => page.getByRole("dialog")

async function start(page: Page, answer: object) {
  await page.goto("/")
  const question = await plan({ steps: [{ send: written("answer", answer) }] })
  await ask(page, question)
  await isFinished(page)
  return question
}

/** An answer with this many sections, and values no other test has, so that none can be built into the page. */
function withSections(count: number, cited: number[]): Answer {
  const base = answers.answered!
  const sections = Array.from({ length: count }, (_, index) => ({
    ...base.sections[index % 8]!,
    chunk_id: `HR-91:${index + 1}:1`,
    title: index % 2 ? "Code of Conduct" : "Remote Work Policy",
    section: index % 3 ? `${index + 1}` : "Appendix B",
    heading: `Heading ${index + 1}`,
    first_page: index + 1,
    last_page: index + 1 + (index % 2),
    status: index % 4 === 1 ? "superseded" : "current",
    rank: index + 1,
    score: 0.91234 - index * 0.0519,
  }))
  const citations = cited.map((index) => sections[index]!)
  const all = citations.map((citation) => citation.chunk_id)
  return {
    ...base,
    sections,
    citations,
    sections_used: sections.map((section) => section.chunk_id),
    claims: [{ text: "One.", chunk_ids: all }, { text: "Two.", chunk_ids: all.slice(0, 1) }],
    usage: { ...base.usage, seconds: count + 0.456 },
  }
}

/** What a visitor sees in each row, in either layout. */
const visible = async (page: Page) =>
  (await rows(page).evaluateAll((all) => all.map((row) => (row as HTMLElement).innerText))).map((row) => row.split(/[\n\t]+/).map((one) => one.trim()).filter(Boolean))

function expected(answer: Answer, narrow: boolean) {
  const cited = new Set(answer.claims.flatMap((claim) => claim.chunk_ids))
  return answer.sections.map((one) => {
    const page = one.first_page === one.last_page ? `Page ${one.first_page}` : `Pages ${one.first_page} to ${one.last_page}`
    const status = one.status === "superseded" ? "Superseded" : "Current"
    const place = `${one.title}, ${one.section.startsWith("Appendix") ? "" : "section "}${one.section}`
    const used = cited.has(one.chunk_id) ? ["Cited"] : []
    const middle = narrow ? [status, page, ...used] : [page, status, ...used]
    return [`${one.rank}`, one.heading, place, ...middle, (Math.round(one.score * 1000) / 1000).toFixed(3)]
  })
}

for (const [name, answer, cited] of [
  ["answered", answers.answered!, 3],
  ["partly answered", answers["partly answered"]!, 2],
  ["not covered", answers["not covered"]!, 0],
  ["1 section", withSections(1, [0]), 1],
  ["5 sections", withSections(5, [4, 1]), 2],
  ["12 sections", withSections(12, [0, 3, 11]), 3],
] as const) {
  test(`every value is the answer's own: ${name}`, async ({ page }) => {
    const question = await start(page, answer)
    await link(page, NAMES[name]).click()
    await expect(title(page)).toBeFocused()
    await expect(page.getByText(question, { exact: true })).toBeVisible()
    await expect(page.getByText(LABEL, { exact: true })).toBeVisible()
    const facts = await page.locator("dl > div").evaluateAll((all) => all.map((one) => [one.querySelector("dd")!.textContent, one.querySelector("dt")!.textContent]))
    const count = answer.sections.length
    expect(facts).toEqual([
      [`${count}`, count === 1 ? "section read" : "sections read"],
      [`${cited}`, cited === 1 ? "section cited" : "sections cited"],
      [`${answer.usage.seconds.toFixed(2)} s`, "to answer"],
    ])
    expect(await visible(page)).toEqual(expected(answer, false))
    await page.setViewportSize(PHONE)
    expect(await visible(page)).toEqual(expected(answer, true))
  })
}

for (const viewport of [{ width: 1280, height: 800 }, PHONE]) {
  test(`each section opens, and closing returns to it, at ${viewport.width}`, async ({ page }) => {
    await page.setViewportSize(viewport)
    await start(page, answers.answered!)
    await link(page).click()
    for (const section of answers.answered!.sections) {
      const button = rows(page).nth(section.rank - 1).getByRole("button")
      await button.click()
      await expect(panel(page).getByRole("heading", { level: 2 })).toHaveText(`${section.section}. ${section.heading}`)
      await expect(panel(page)).toContainText("Effective")
      await expect(panel(page).getByText(section.status === "superseded" ? "Superseded" : "Current")).toBeVisible()
      await page.keyboard.press("Escape")
      await expect(panel(page)).toHaveCount(0)
      await expect(button).toBeFocused()
    }
  })
}

test("the link and the browser's own Back button both return to the same answer", async ({ page }) => {
  await start(page, answers["partly answered"]!)
  let requests = 0
  page.on("request", (request) => request.url().includes("/api/ask") && requests++)
  await page.getByLabel("Your question").fill("A half-written question")
  const [address, before] = [page.url(), await page.locator("main").innerText()]
  for (const how of ["link", "browser"]) {
    await link(page).click()
    await expect(title(page)).toBeVisible()
    await expect(claims(page)).toHaveCount(0)
    expect(page.url()).toBe(address)
    if (how === "link") await back(page).click()
    else await page.goBack()
    await expect(title(page)).toHaveCount(0)
    expect(await page.locator("main").innerText()).toBe(before)
    await expect(page.getByLabel("Your question")).toHaveValue("A half-written question")
    await expect(link(page)).toBeFocused()
  }
  await page.goForward()
  await expect(title(page)).toBeVisible()
  expect(requests).toBe(0)
})

test("going back also closes an open section", async ({ page }) => {
  await start(page, answers.answered!)
  await link(page).click()
  await rows(page).nth(0).getByRole("button").click()
  await expect(panel(page)).toBeVisible()
  await page.goBack()
  await expect(panel(page)).toHaveCount(0)
  await isFinished(page)
})

test("reloading starts again from the home page", async ({ page }) => {
  await start(page, answers.answered!)
  await link(page).click()
  await page.reload()
  await expect(page.getByRole("heading", { name: "Ask the policy." })).toBeVisible()
  await ask(page, await plan({ steps: [{ send: written("answer", answers.answered) }] }))
  await isFinished(page)
  await expect(title(page)).toHaveCount(0)
})

test("a new question after going back shows its own answer", async ({ page }) => {
  await start(page, answers.answered!)
  await link(page).click()
  await back(page).click()
  const other = withSections(5, [0])
  await ask(page, await plan({ steps: [{ send: written("answer", other) }] }))
  await expect(claims(page)).toHaveText(["One.", "Two."])
  await link(page).click()
  await expect(rows(page)).toHaveCount(5)
})

test.describe("page checks", () => {
  test("the view, with long names", async ({ page }) => {
    const answer = withSections(8, [0, 2])
    answer.sections[1]!.title = "Passwords and Multi-Factor Authentication Policy"
    answer.sections[1]!.heading = "Responsibilities of administrators and authentication"
    await start(page, answer)
    await link(page).click()
    await checkPage(page, "retrieval")
  })

  test("the view with a section open", async ({ page }) => {
    await start(page, answers.answered!)
    await link(page).click()
    await rows(page).nth(1).getByRole("button").click()
    await expect(panel(page)).toContainText("Effective")
    await checkPage(page, "retrieval-source")
  })

  test("opening the view and going back show a change within 100 milliseconds", async ({ page }) => {
    await start(page, answers.answered!)
    expect(await reaction(page, link(page), () => link(page).click())).toBeLessThanOrEqual(100)
    expect(await reaction(page, back(page), () => back(page).click())).toBeLessThanOrEqual(100)
  })
})
