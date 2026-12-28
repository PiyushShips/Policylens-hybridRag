import { expect, test, type Page } from "@playwright/test"
import { LABEL } from "../../src/words.ts"
import { LOST_TEXT, NO_ENDING_TEXT, UNKNOWN_TEXT } from "./texts.ts"
import { written, type Plan } from "../fake-backend.ts"
import samples from "../samples.json" with { type: "json" }
import { ask, claims, isFinished, isWorking, plan, timesAsked } from "./helpers.ts"
import { checkPage, reaction } from "./page-checks.ts"

const { refusals, stream_errors } = samples
const first = { send: written("claim", samples.claims[0]) }
const refused = ({ status, body }: { status: number; body: object }): Plan => ({ status, body })
const broken = (error: object): Plan => ({ steps: [first, { send: written("discard", {}) }, { send: written("error", error) }] })

const box = (page: Page) => page.getByLabel("Your question")
const retry = (page: Page) => page.getByRole("button", { name: "Try again" })

type Row = [name: string, reply: Plan, title: string, text: string, next: "retry" | number | "read"]
const ROWS: Row[] = [
  ["too_slow", broken(stream_errors.too_slow), "That took too long.", stream_errors.too_slow.message, "retry"],
  ["failed", broken(stream_errors.failed), "No answer this time.", stream_errors.failed.message, "retry"],
  ["a stream that stops halfway", { steps: [first, { drop: true }] }, "The connection was lost.", LOST_TEXT, "retry"],
  ["a stream that ends without an answer", { steps: [first] }, "The connection was lost.", LOST_TEXT, "retry"],
  ["visitor_per_minute", refused(refusals.visitor_per_minute), "A short break.", refusals.visitor_per_minute.body.message, 42],
  ["at_once", refused(refusals.at_once), "A busy moment.", refusals.at_once.body.message, 5],
  ["visitor_per_day", refused(refusals.visitor_per_day), "That's all for today.", refusals.visitor_per_day.body.message, "read"],
  ["everyone_per_day", refused(refusals.everyone_per_day), "That's all for today.", refusals.everyone_per_day.body.message, "read"],
  ["cost_per_day", refused(refusals.cost_per_day), "That's all for today.", refusals.cost_per_day.body.message, "read"],
  ["cost_per_day halfway", broken(stream_errors.cost_per_day), "That's all for today.", stream_errors.cost_per_day.message, "read"],
  ["question_length", refused(refusals.question_length), "A little shorter.", refusals.question_length.body.message, "read"],
  ["bad_request", refused(refusals.bad_request), "Please check your question.", refusals.bad_request.body.message, "read"],
  ["not_ready", refused(refusals.not_ready), "Waking up.", refusals.not_ready.body.message, "retry"],
  ["not_allowed", refused(refusals.not_allowed), "No answer this time.", refusals.not_allowed.body.message, "read"],
  ["a code nobody knows", refused({ status: 418, body: { code: "teapot", message: "I'm a teapot." } }), "No answer this time.", "I'm a teapot.", "read"],
  ["no message at all", refused({ status: 502, body: {} }), "No answer this time.", UNKNOWN_TEXT, "read"],
]

for (const [name, reply, title, text, next] of ROWS) {
  test(`${name}: the right message and choices, and the question is kept`, async ({ page }) => {
    await page.goto("/")
    const question = await plan(reply)
    await ask(page, question)
    await expect(page.getByRole("alert")).toHaveText(text)
    await expect(page.getByRole("heading", { level: 2 })).toHaveText(title)
    await expect(box(page)).toHaveValue(question)
    await expect(claims(page)).toHaveCount(0)
    await expect(page.getByText(LABEL, { exact: true })).toBeVisible()
    expect(await page.locator("body").innerText()).not.toMatch(/don.t know|undefined|null/i)
    if (next === "read") {
      await expect(retry(page)).toHaveCount(0)
      await expect(page.getByText(/Ask again in/)).toHaveCount(0)
    } else if (next !== "retry") await expect(page.getByRole("button", { name: `Ask again in ${next} s` })).toBeDisabled()
    else {
      // The fake backend answers a second try, once the test says so.
      await plan({ steps: [{ send: written("answer", samples.answers.answered) }] }, question)
      await retry(page).click()
      await isFinished(page)
      expect(await timesAsked(question)).toBe(2)
    }
  })
}

test("nothing is ever sent again without a click", async ({ page }) => {
  await page.clock.install()
  for (const [name, reply, title] of ROWS) {
    await page.goto("/")
    const question = await plan(reply)
    await ask(page, question)
    await expect(page.getByRole("heading", { level: 2 })).toHaveText(title)
    await page.clock.runFor(180_000)
    await page.waitForTimeout(50)
    expect(await timesAsked(question), name).toBe(1)
  }
})

for (const [name, seconds] of [["visitor_per_minute", 42], ["at_once", 5]] as const) {
  test(`${name}: the countdown ends at the right time`, async ({ page }) => {
    await page.clock.install()
    await page.goto("/")
    const question = await plan(refused(refusals[name]))
    await ask(page, question)
    await expect(page.getByText(`Ask again in ${seconds} s`)).toBeVisible()
    await page.clock.pauseAt(await page.evaluate(() => Date.now() + 1000))
    await page.clock.runFor((seconds - 3) * 1000)
    await expect(page.getByRole("button", { name: /^Ask again in [12] s$/ })).toBeDisabled()
    await page.clock.runFor(2_200)
    await expect(retry(page)).toBeEnabled()
    await plan({ steps: [{ wait: true }] }, question)
    await retry(page).click()
    await isWorking(page)
    // The page shows that it is working just before the request arrives, so this waits for it.
    await expect.poll(() => timesAsked(question)).toBe(2)
  })
}

test("no ending within the time limit offers to try again", async ({ page }) => {
  await page.clock.install()
  await page.goto("/")
  const question = await plan({ steps: [first, { wait: true }] })
  await ask(page, question)
  await expect(claims(page)).toHaveCount(1)
  await page.clock.runFor(36_000)
  await expect(page.getByRole("alert")).toHaveText(NO_ENDING_TEXT)
  await expect(retry(page)).toBeEnabled()
  await expect(box(page)).toHaveValue(question)
})

test("a backend that fell asleep: the page shows it, and waits until it is ready", async ({ page }) => {
  let ready = true
  await page.route("**/api/health", (route) => (ready ? route.continue() : route.abort()))
  await page.goto("/")
  const question = await plan(refused(refusals.not_ready))
  await expect(page.getByRole("status")).toHaveText("Ready")
  ready = false
  await ask(page, question)
  await expect(page.getByRole("status")).toHaveText("Waking up")
  await expect(page.getByRole("button", { name: "Getting ready" })).toBeDisabled()
  await expect(box(page)).toHaveValue(question)
  ready = true
  await expect(retry(page)).toBeEnabled({ timeout: 2_500 })
  await expect(page.getByRole("status")).toHaveText("Ready")
  expect(await timesAsked(question)).toBe(1)
})

test("a backend that can't be reached again offers one way to try", async ({ page }) => {
  await page.clock.install()
  let up = true
  await page.route("**/api/health", (route) => (up ? route.continue() : route.abort()))
  await page.goto("/")
  await expect(page.getByRole("status")).toHaveText("Ready")
  up = false
  await ask(page, await plan({ steps: [{ drop: true }] }))
  await expect(page.getByRole("alert")).toHaveText(LOST_TEXT)
  await page.clock.runFor(1_000)
  await expect(page.getByRole("status")).toHaveText("Waking up")
  await page.clock.runFor(121_000)
  await expect(page.getByRole("status")).toHaveText("Can't be reached")
  await expect(retry(page)).toHaveCount(1)
  up = true
  await retry(page).click()
  await expect(page.getByRole("status")).toHaveText("Ready")
  await expect(retry(page)).toBeEnabled()
})

test("a changed question can be sent after an error", async ({ page }) => {
  await page.goto("/")
  await ask(page, await plan(refused(refusals.question_length)))
  await expect(page.getByRole("alert")).toBeVisible()
  await ask(page, await plan({ steps: [{ send: written("answer", samples.answers.answered) }] }))
  await isFinished(page)
  await expect(page.getByRole("alert")).toHaveCount(0)
  await expect(box(page)).toHaveValue("")
})

for (const [name, reply] of [
  ["retry", broken(stream_errors.failed)],
  ["countdown", refused(refusals.visitor_per_minute)],
  ["daily-limit", refused(refusals.visitor_per_day)],
] as const) {
  test(`page checks: ${name}`, async ({ page }) => {
    await page.goto("/")
    await ask(page, await plan(reply))
    await expect(page.getByRole("alert")).toBeVisible()
    await checkPage(page, `message-${name}`)
  })
}

test("page checks: try again shows a change within 100 milliseconds", async ({ page }) => {
  await page.goto("/")
  const question = await plan(broken(stream_errors.failed))
  await ask(page, question)
  await expect(retry(page)).toBeEnabled()
  await plan({ steps: [{ wait: true }] }, question)
  expect(await reaction(page, retry(page), () => retry(page).click())).toBeLessThanOrEqual(100)
})
