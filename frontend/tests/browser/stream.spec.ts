import { expect, test } from "@playwright/test"
import { written, type Step } from "../fake-backend.ts"
import samples from "../samples.json" with { type: "json" }
import { ask, go, plan, timesAsked } from "./helpers.ts"

const [first, second] = samples.claims.map((claim) => ({ send: written("claim", claim), text: claim.text }))
const answer = { send: written("answer", samples.answers.answered) }

test.beforeEach(({ page }) => page.goto("/").then(() => {}))

test("the first claim is shown while the reply is still being written", async ({ page }) => {
  const question = await plan({ steps: [first!, { wait: true }, second!, answer] })
  await ask(page, question)
  await expect(page.getByRole("listitem")).toHaveText([first!.text])
  await expect(page.getByTestId("step")).toHaveText("working") // the stream is open until `go`
  await go(question)
  await expect(page.getByTestId("step")).toHaveText("finished")
  await expect(page.getByRole("listitem")).toHaveText([first!.text, second!.text])
  expect(await timesAsked(question)).toBe(1)
})

test("a reply cut inside messages and characters is read correctly", async ({ page }) => {
  const bytes = [...Buffer.from(first!.send + second!.send + answer.send)]
  const pound = Buffer.from(first!.send).indexOf(Buffer.from("£"))
  const emoji = Buffer.from(first!.send).indexOf(Buffer.from("🍽"))
  const cuts = [0, 3, pound + 1, emoji + 2, first!.send.length - 1, first!.send.length + 9, bytes.length]
  const steps: Step[] = cuts.slice(1).map((end, index) => ({ bytes: bytes.slice(cuts[index], end) }))
  await ask(page, await plan({ steps }))
  await expect(page.getByTestId("step")).toHaveText("finished")
  await expect(page.getByRole("listitem")).toHaveText([first!.text, second!.text])
})

test("discarded claims are removed at once", async ({ page }) => {
  const steps = [first!, { wait: true } as const, { send: written("discard", {}) }]
  const question = await plan({ steps: [...steps, { wait: true }] })
  await ask(page, question)
  await expect(page.getByRole("listitem")).toHaveCount(1)
  await go(question)
  await expect(page.getByRole("listitem")).toHaveCount(0)
})

test("a lost connection leaves no claim", async ({ page }) => {
  const question = await plan({ steps: [first!, { wait: true }, { drop: true }] })
  await ask(page, question)
  await expect(page.getByRole("listitem")).toHaveCount(1)
  await go(question)
  await expect(page.getByRole("alert")).toContainText("connection to PolicyLens was lost")
  await expect(page.getByRole("listitem")).toHaveCount(0)
})

test("no ending within the time limit leaves no claim", async ({ page }) => {
  await page.clock.install()
  await page.reload()
  const question = await plan({ steps: [first!, { wait: true }] })
  await ask(page, question)
  await expect(page.getByRole("listitem")).toHaveCount(1)
  await page.clock.runFor(34_000)
  await expect(page.getByTestId("step")).toHaveText("working")
  await page.clock.runFor(1_500)
  await expect(page.getByRole("alert")).toContainText("didn't finish this answer in time")
  await expect(page.getByRole("listitem")).toHaveCount(0)
  expect(await timesAsked(question)).toBe(1)
})
