import { expect, test, type Page } from "@playwright/test"
import { gzipSync } from "node:zlib"
import { EXAMPLES, LABEL } from "../../src/words.ts"
import { keep } from "../measured.ts"
import samples from "../samples.json" with { type: "json" }
import { written } from "../fake-backend.ts"
import { claims, isFinished, isWorking, plan, timesAsked } from "./helpers.ts"
import { checkPage, reaction } from "./page-checks.ts"

const box = (page: Page) => page.getByLabel("Your question")
const button = (page: Page) => page.getByRole("button", { name: "Ask", exact: true })
const status = (page: Page) => page.getByRole("status")
const example = (page: Page, name: string) => page.getByRole("button", { name })

/** Every question the page sends, seen from the browser. */
function asked(page: Page): string[] {
  const questions: string[] = []
  page.on("request", (request) => {
    if (request.url().endsWith("/api/ask") && request.method() === "POST") questions.push(request.postDataJSON().question)
  })
  return questions
}

/** The health check's replies, chosen by the test. `hang` never replies. */
async function health(page: Page, reply: () => "ready" | "not ready" | "hang" | "refuse" | Promise<"ready">) {
  await page.route("**/api/health", async (route) => {
    const kind = await reply()
    if (kind === "hang") return
    if (kind === "refuse") return route.abort("connectionrefused")
    const { status, body } = samples.health[kind]
    await route.fulfill({ status, json: body, headers: { "Access-Control-Allow-Origin": "*" } })
  })
}

test.describe("asking", () => {
  const never = { steps: [{ wait: true } as const] }

  test("Enter sends exactly one question, however often it is pressed", async ({ page }) => {
    const sent = asked(page)
    await page.goto("/")
    await expect(status(page)).toHaveText("Ready")
    const question = await plan(never)
    await box(page).fill(question)
    await box(page).evaluate((element) => {
      const press = (repeat = false) =>
        element.dispatchEvent(new KeyboardEvent("keydown", { key: "Enter", bubbles: true, cancelable: true, repeat }))
      press(), press(true), press(), press()
    })
    await isWorking(page)
    await page.keyboard.press("Enter")
    await page.waitForTimeout(200)
    expect(sent).toEqual([question])
    expect(await timesAsked(question)).toBe(1)
  })

  test("the button sends exactly one question, however often it is pressed", async ({ page }) => {
    const sent = asked(page)
    await page.goto("/")
    await expect(status(page)).toHaveText("Ready")
    const question = await plan(never)
    await box(page).fill(question)
    await button(page).evaluate((element: HTMLElement) => (element.click(), element.click(), element.click()))
    await isWorking(page)
    await expect(button(page)).toHaveCount(0)
    await page.waitForTimeout(200)
    expect(sent).toEqual([question])
  })

  test("each example sends itself, once", async ({ page }) => {
    const sent = asked(page)
    for (const one of EXAMPLES) {
      await page.goto("/")
      await expect(status(page)).toHaveText("Ready")
      await example(page, one).evaluate((element: HTMLElement) => (element.click(), element.click()))
      await isFinished(page)
      expect(sent.splice(0)).toEqual([one])
    }
  })

  test("a second question is sent by itself", async ({ page }) => {
    const sent = asked(page)
    await page.goto("/")
    await expect(status(page)).toHaveText("Ready")
    const [first, second] = [await plan({ steps: [{ send: written("answer", samples.answers.answered) }] }), await plan(never)]
    await box(page).fill(first)
    await page.keyboard.press("Enter")
    await isFinished(page)
    await expect(box(page)).toHaveValue("")
    await box(page).fill(second)
    await page.keyboard.press("Enter")
    await expect.poll(() => sent).toEqual([first, second])
    await expect(claims(page)).toHaveCount(0)
  })

  test("Shift with Enter starts a new line, and Enter while picking a word sends nothing", async ({ page }) => {
    const sent = asked(page)
    await page.goto("/")
    await expect(status(page)).toHaveText("Ready")
    await box(page).fill("One")
    await page.keyboard.press("Shift+Enter")
    await expect(box(page)).toHaveValue("One\n")
    await box(page).dispatchEvent("keydown", { key: "Enter", isComposing: true, bubbles: true })
    await page.waitForTimeout(200)
    expect(sent).toEqual([])
  })
})

test.describe("length", () => {
  for (const [about, question, sends] of [
    ["nothing", "", false],
    ["only spaces", "   ", false],
    ["500 characters", "x".repeat(500), true],
    ["501 characters", "x".repeat(501), false],
    ["500 emoji with spaces around them", ` ${"🦒".repeat(500)} `, true],
    ["501 emoji", "🦒".repeat(501), false],
  ] as const) {
    test(`${about} ${sends ? "can" : "can't"} be sent`, async ({ page }) => {
      const sent = asked(page)
      await page.goto("/")
      await expect(status(page)).toHaveText("Ready")
      await box(page).fill(question)
      await expect(page.getByText("501 / 500")).toHaveCount(question.length > 0 && question.trim() && !sends ? 1 : 0)
      await button(page).click({ force: true })
      if (!sends) await box(page).press("Enter")
      await page.waitForTimeout(200)
      expect(sent).toEqual(sends ? [question] : [])
    })
  }
})

test.describe("ready status", () => {
  test("ready appears without ever showing that it is waking up", async ({ page }) => {
    await page.addInitScript(() => {
      const seen: string[] = ((window as any).seen = [])
      new MutationObserver(() => seen.push(document.body.innerText)).observe(document, { subtree: true, childList: true, characterData: true })
    })
    await health(page, async () => (await new Promise((go) => setTimeout(go, 300)), "ready" as const))
    await page.goto("/")
    await expect(status(page)).toHaveText("Ready")
    await page.waitForTimeout(500)
    expect((await page.evaluate(() => (window as any).seen)).join()).not.toMatch(/waking|starting/i)
  })

  for (const before of ["hang", "not ready", "refuse"] as const) {
    test(`a question is kept until the backend is ready, after "${before}"`, async ({ page }) => {
      const sent = asked(page)
      let ready = false
      await health(page, () => (ready ? "ready" : before))
      await page.goto("/")
      await box(page).fill("Kept question") // typing never has to wait
      expect(await status(page).textContent()).not.toBe("Ready")
      await expect(status(page)).toHaveText("Waking up")
      await expect(page.getByText("PolicyLens is starting. This can take a little while.")).toBeVisible()
      await expect(button(page)).toHaveAttribute("aria-disabled", "true")
      await button(page).click({ force: true })
      await box(page).press("Enter")
      await page.waitForTimeout(2_200) // over one more check
      await expect(status(page)).toHaveText("Waking up")
      expect(sent).toEqual([])

      ready = true
      await expect(status(page)).toHaveText("Ready", { timeout: 2_500 })
      await expect(box(page)).toHaveValue("Kept question")
      expect(sent).toEqual([]) // never sent without a press
      await box(page).press("Enter")
      await expect.poll(() => sent).toEqual(["Kept question"])
    })
  }

  test("an example chosen too early waits in the box", async ({ page }) => {
    const sent = asked(page)
    await health(page, () => "not ready")
    await page.goto("/")
    await example(page, EXAMPLES[1]!).click()
    await expect(box(page)).toHaveValue(EXAMPLES[1]!)
    expect(sent).toEqual([])
  })

  test("it gives up after 2 minutes, and can try again", async ({ page }) => {
    await page.clock.install()
    let ready = false
    let checks = 0
    await health(page, () => (checks++, ready ? "ready" : "refuse"))
    await page.goto("/")
    await expect.poll(() => checks).toBe(1) // the page's own 2 minutes have started
    await page.clock.runFor(119_000)
    await expect(status(page)).toHaveText("Waking up")
    await page.clock.runFor(1_500)
    await expect(status(page)).toHaveText("Can't be reached")
    await expect(page.getByText("PolicyLens can't be reached.")).toBeVisible()
    const stopped = checks
    await page.clock.runFor(10_000)
    expect(checks).toBe(stopped)
    ready = true
    await page.getByRole("button", { name: "Try again" }).click()
    await expect(status(page)).toHaveText("Ready")
  })
})

test.describe("page checks", () => {
  test("home", async ({ page }) => {
    await page.goto("/")
    await expect(status(page)).toHaveText("Ready")
    await expect(page.getByText(LABEL, { exact: true })).toBeVisible()
    await checkPage(page, "home")
  })

  test("home while waking up, with a question that is too long", async ({ page, browserName }) => {
    await health(page, () => "not ready")
    await page.goto("/")
    await expect(status(page)).toHaveText("Waking up")
    await expect(page.getByText(LABEL, { exact: true })).toBeVisible()
    await checkPage(page, "home-waking")
    await box(page).fill("How many giraffes can I bring? ".repeat(18))
    // Playwright's WebKit can crash on this macOS if the page is resized with the cursor in a long text.
    if (browserName === "webkit") await box(page).blur()
    await checkPage(page, "home-too-long")
  })

  test("home when the backend can't be reached", async ({ page }) => {
    await page.clock.install()
    let checks = 0
    await health(page, () => (checks++, "refuse"))
    await page.goto("/")
    await expect.poll(() => checks).toBe(1)
    await page.clock.runFor(121_000)
    await expect(status(page)).toHaveText("Can't be reached")
    await checkPage(page, "home-unreachable")
  })

  test("a click or key shows a change within 100 milliseconds", async ({ page }) => {
    for (const how of ["button", "Enter", "example"]) {
      await page.goto("/")
      await expect(status(page)).toHaveText("Ready")
      await box(page).fill(await plan({ steps: [{ wait: true }] }))
      const target = how === "button" ? button(page) : how === "Enter" ? box(page) : example(page, EXAMPLES[0]!)
      const time = await reaction(page, target, () => (how === "Enter" ? target.press("Enter") : target.click()))
      expect(time, how).toBeLessThanOrEqual(100)
    }
  })

  test("the first view is at most 300 KB, all from the page's own address", async ({ page, baseURL }) => {
    const sizes: Record<string, number> = {}
    page.on("response", async (response) => {
      if (!response.url().includes("/api/")) sizes[response.url()] = gzipSync(await response.body()).length
    })
    await page.goto("/", { waitUntil: "networkidle" })
    await expect.poll(() => Object.keys(sizes).length).toBeGreaterThan(2)
    expect(Object.keys(sizes).filter((url) => !url.startsWith(baseURL!))).toEqual([])
    const total = Object.values(sizes).reduce((sum, size) => sum + size, 0)
    keep("first_view_bytes", total)
    console.log(`first view: ${(total / 1000).toFixed(1)} KB compressed`)
    expect(total).toBeLessThanOrEqual(300_000)
  })
})
