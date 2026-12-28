import { expect, test, type Page } from "@playwright/test"
import { LABEL } from "../../src/words.ts"
import { sources, written } from "../fake-backend.ts"
import samples from "../samples.json" with { type: "json" }
import { ask, claims, go, isFinished, isWorking, plan } from "./helpers.ts"
import { checkPage, reaction } from "./page-checks.ts"

const { answered } = samples.answers
const PHONE = { width: 390, height: 844 }
const COMPUTER = { width: 1280, height: 800 }

const panel = (page: Page) => page.getByRole("dialog")
const citations = (page: Page) => page.getByRole("list", { name: "Sources" }).getByRole("button")
const close = (page: Page) => panel(page).getByRole("button", { name: "Close" })
const flat = (text: string) => text.replace(/[\s|]+/g, " ").trim()

async function start(page: Page) {
  await page.goto("/")
  await ask(page, await plan({ steps: [{ send: written("answer", answered) }] }))
  await isFinished(page)
  await expect(citations(page)).toHaveCount(3)
}

/** What the page must show for each field of the API's reply. */
const EXPECTED = [
  ["1. Rule 1", "Current", "Page 1", "Version 2.1", "Effective 1 Jan 2026"],
  ["2. Rule 2", "Current", "Pages 2 to 3", "Version 2.1", "Effective 1 Jan 2026"],
  ["3. Rule 3", "Superseded", "Page 1", "Version 1.0", "Effective 30 Nov 2023"],
]

for (const [name, viewport] of [["computer", COMPUTER], ["phone", PHONE]] as const) {
  test.describe(name, () => {
    test.use({ viewport })

    test("every citation opens with one click, and shows every field of the API's reply", async ({ page }) => {
      await start(page)
      for (const [index, citation] of answered.citations.entries()) {
        const source = sources[citation.chunk_id]!
        const asked = page.waitForResponse((response) => response.url().endsWith(encodeURIComponent(citation.chunk_id)))
        await citations(page).nth(index).click()
        expect(await (await asked).json()).toEqual(source) // so the values below are the API's own
        const [heading, ...details] = EXPECTED[index]!
        await expect(panel(page).getByRole("heading", { level: 2 })).toHaveText(heading!)
        await expect(panel(page).getByText(source.title, { exact: true })).toBeVisible()
        for (const detail of details) await expect(panel(page).getByText(detail, { exact: true })).toBeVisible()
        const body = source.text.replace(`${heading}\n\n`, "").replace(/^\|---.*$/gm, "")
        expect(flat(await panel(page).innerText())).toContain(flat(body))
        await expect(citations(page).nth(index)).toHaveAttribute("aria-expanded", "true")
        await close(page).click()
        await expect(panel(page)).toHaveCount(0)
        await expect(citations(page).nth(index)).toHaveAttribute("aria-expanded", "false")
      }
    })

    test("closing returns to the citation, with the answer in place", async ({ page }) => {
      await start(page)
      const before = await page.locator("main").innerText()
      for (const how of ["button", "Escape"]) {
        const citation = citations(page).nth(1)
        await citation.focus()
        await page.keyboard.press("Enter")
        await expect(panel(page)).toBeVisible()
        await expect(close(page)).toBeFocused()
        await expect(claims(page)).toHaveText(answered.claims.map((claim) => claim.text)) // still there while it is open
        if (how === "button") await close(page).click()
        else await page.keyboard.press("Escape")
        await expect(panel(page)).toHaveCount(0)
        await expect(citation).toBeFocused()
        expect(await page.locator("main").innerText()).toBe(before)
      }
    })

    test("a section that can't be fetched offers to try again, and the answer stays", async ({ page }) => {
      await start(page)
      let works = false
      let tries = 0
      await page.route("**/api/sources/**", (route) => (tries++, works ? route.continue() : route.abort()))
      await citations(page).nth(0).click()
      await expect(panel(page)).toContainText("This section couldn't be opened. Please try again.")
      await expect(claims(page)).toHaveCount(2)
      await checkPage(page, `source-failed-${name}`)
      await page.setViewportSize(viewport)
      expect(tries).toBe(1) // it never tries again by itself
      works = true
      await panel(page).getByRole("button", { name: "Try again" }).click()
      await expect(panel(page)).toContainText("You can claim up to £40 a day for meals.")
      await expect(close(page)).toBeFocused()
      await expect(panel(page).getByRole("button", { name: "Try again" })).toHaveCount(0)
    })

    test("a wide table scrolls inside the panel only", async ({ page }) => {
      await page.setViewportSize(name === "phone" ? { width: 320, height: 640 } : viewport)
      await start(page)
      await citations(page).nth(1).click()
      const table = panel(page).getByRole("group", { name: "Table" })
      await expect(table.getByRole("columnheader")).toHaveText(["Type", "Limit", "Approval", "Payment"])
      const room = (locator: typeof table) => locator.evaluate((element) => element.scrollWidth - element.clientWidth)
      if (name === "phone") {
        expect(await room(table)).toBeGreaterThan(0)
        await table.focus()
        await page.keyboard.press("ArrowRight")
        await expect.poll(() => table.evaluate((element) => element.scrollLeft)).toBeGreaterThan(0)
      }
      expect(await room(panel(page))).toBeLessThanOrEqual(0)
      expect(await room(page.locator("html"))).toBeLessThanOrEqual(0)
    })

    test("opening a section shows a change within 100 milliseconds, even if the section is slow", async ({ page }) => {
      await start(page)
      await page.route("**/api/sources/**", () => {})
      const citation = citations(page).nth(0)
      expect(await reaction(page, citation, () => citation.click())).toBeLessThanOrEqual(100)
      await expect(panel(page)).toContainText("Opening the section…")
      await expect(panel(page).getByRole("heading", { level: 2 })).toHaveText("1. Rule 1")
    })
  })
}

test("the panel is beside the answer on a computer, and over it on a phone", async ({ page }) => {
  await start(page)
  await citations(page).nth(0).click()
  const covers = () => panel(page).evaluate((dialog) => dialog.matches(":modal"))
  const answer = () => claims(page).nth(0).boundingBox()
  for (const [size, over] of [[COMPUTER, false], [PHONE, true], [COMPUTER, false]] as const) {
    await page.setViewportSize(size) // also while it is open, such as when a tablet is turned
    await expect.poll(covers).toBe(over)
    const [text, side] = [(await answer())!, (await panel(page).boundingBox())!]
    if (over) expect([Math.round(side.x), Math.round(side.width), Math.round(side.y + side.height)]).toEqual([0, 390, 844])
    else expect(text.x + text.width).toBeLessThan(side.x)
  }
})

test("the panel doesn't push the label off the screen, with a short answer as in mockup 03", async ({ page }) => {
  await page.goto("/")
  const short = { ...answered, claims: answered.claims.slice(0, 1), citations: answered.citations.slice(0, 2) }
  await ask(page, await plan({ steps: [{ send: written("answer", short) }] }))
  await isFinished(page)
  const label = page.getByText(LABEL, { exact: true })
  await expect(label).toBeInViewport({ ratio: 1 })
  await citations(page).nth(0).click()
  await expect(panel(page)).toContainText("Effective")
  await expect(label).toBeInViewport({ ratio: 1 })
})

test("on a phone, a tap beside the panel closes it", async ({ page }) => {
  await page.setViewportSize(PHONE)
  await start(page)
  await citations(page).nth(0).click()
  await panel(page).getByRole("heading", { level: 2 }).click()
  await expect(panel(page)).toBeVisible()
  await page.mouse.click(200, 60)
  await expect(panel(page)).toHaveCount(0)
})

test("another citation takes over the panel, and the same one closes it", async ({ page }) => {
  await start(page)
  await citations(page).nth(0).click()
  await citations(page).nth(2).click()
  await expect(panel(page)).toHaveCount(1)
  await expect(panel(page).getByRole("heading", { level: 2 })).toHaveText("3. Rule 3")
  await expect(citations(page).nth(0)).toHaveAttribute("aria-expanded", "false")
  await citations(page).nth(2).click()
  await expect(panel(page)).toHaveCount(0)
})

test("a slow section never appears in the panel of another one", async ({ page }) => {
  await start(page)
  let release = () => {}
  const held = new Promise<void>((resolve) => (release = resolve))
  await page.route("**/api/sources/HR-90%3A1%3A1", async (route) => (await held, route.continue()))
  await citations(page).nth(0).click()
  await citations(page).nth(1).click()
  await expect(panel(page)).toContainText("2.1 See the table.")
  const late = page.waitForResponse("**/api/sources/HR-90%3A1%3A1")
  release()
  await late
  await page.waitForTimeout(100)
  await expect(panel(page)).toContainText("2.1 See the table.")
  await expect(panel(page)).not.toContainText("£40")
})

test("a section opened before is not fetched again", async ({ page }) => {
  await start(page)
  let fetched = 0
  page.on("request", (request) => request.url().includes("/api/sources/") && fetched++)
  for (let time = 1; time <= 2; time++) {
    await citations(page).nth(0).click()
    await expect(panel(page)).toContainText("£40 a day")
    await close(page).click()
  }
  expect(fetched).toBe(1)
})

test("the API's own reason is shown", async ({ page }) => {
  await start(page)
  const { status, body } = samples.refusals.not_found
  await page.route("**/api/sources/**", (route) =>
    route.fulfill({ status, json: body, headers: { "Access-Control-Allow-Origin": "*" } }),
  )
  await citations(page).nth(0).click()
  await expect(panel(page)).toContainText(body.message)
})

test("the panel closes when its claim is discarded, or a new question is asked", async ({ page }) => {
  await page.goto("/")
  const [first] = samples.claims.map((claim) => ({ send: written("claim", claim) }))
  const question = await plan({ steps: [first!, { wait: true }, { send: written("discard", {}) }, { send: written("answer", answered) }] })
  await ask(page, question)
  await citations(page).nth(0).click()
  await expect(panel(page)).toBeVisible()
  await isWorking(page)
  await go(question)
  await isFinished(page)
  await expect(panel(page)).toHaveCount(0)

  await citations(page).nth(0).click()
  await expect(panel(page)).toBeVisible()
  await ask(page, await plan({ steps: [{ wait: true }] }))
  await isWorking(page)
  await expect(panel(page)).toHaveCount(0)
})

test("the panel stays open while the rest of the answer arrives", async ({ page }) => {
  await page.goto("/")
  const [first] = samples.claims.map((claim) => ({ send: written("claim", claim) }))
  const question = await plan({ steps: [first!, { wait: true }, { send: written("answer", answered) }] })
  await ask(page, question)
  await citations(page).nth(1).click()
  await go(question)
  await isFinished(page)
  await expect(panel(page).getByRole("heading", { level: 2 })).toHaveText("2. Rule 2")
  await close(page).click()
  await expect(citations(page).nth(1)).toBeFocused()
})

for (const [index, name] of ["short", "table", "old-and-long"].entries()) {
  test(`page checks: ${name} section`, async ({ page }) => {
    await start(page)
    await citations(page).nth(index).click()
    await expect(panel(page)).toContainText("Effective")
    await checkPage(page, `source-${name}`)
  })
}
