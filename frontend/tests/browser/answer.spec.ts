import { expect, test, type Page } from "@playwright/test"
import { LABEL, STARTED } from "../../src/words.ts"
import { written } from "../fake-backend.ts"
import samples from "../samples.json" with { type: "json" }
import { ask, claims, go, isFinished, isWorking, plan } from "./helpers.ts"
import { checkPage, reaction } from "./page-checks.ts"

const { answered, "partly answered": partly, "not covered": notCovered } = samples.answers
const [first, second] = samples.claims.map((claim) => ({ send: written("claim", claim) }))
const ending = (answer: object) => ({ send: written("answer", answer) })
const announced = (page: Page) => page.getByTestId("announced")
const cited = (page: Page) => page.getByRole("list", { name: "Sources" })

/** Text as a visitor reads it, whatever elements it is split over. */
const read = async (page: Page) => (await page.locator("main").innerText()).replace(/\s+/g, " ")

/** Asks, and waits for this answer. With a `question`, the page shows that text instead of a made-up one. */
async function answerWith(page: Page, answer: object, question?: string) {
  await page.goto("/")
  if (question) {
    await page.route("**/api/ask", (route) =>
      route.fulfill({ body: written("answer", answer), headers: { "Content-Type": "text/event-stream", "Access-Control-Allow-Origin": "*" } }),
    )
  }
  await ask(page, question ?? (await plan({ steps: [ending(answer)] })))
  await isFinished(page)
}

test("answered: the claims, each with its own citations", async ({ page }) => {
  await answerWith(page, answered)
  await expect(claims(page)).toHaveText(answered.claims.map((claim) => claim.text))
  await expect(cited(page).nth(0).getByRole("listitem")).toHaveText(["Made-up, section 1", "Made-up, section 2"])
  await expect(cited(page).nth(1).getByRole("listitem")).toHaveText(["Made-up, section 3Superseded"])
  expect(await read(page)).not.toMatch(/missing|didn't find|don't know/)
})

test("partly answered: the claims, then the API's exact line, set apart", async ({ page }) => {
  await answerWith(page, partly)
  await expect(claims(page)).toHaveText(partly.claims.map((claim) => claim.text))
  await expect(page.getByText(partly.message, { exact: true })).toBeVisible()
  await expect(page.getByRole("heading", { name: "Part of it is missing." })).toBeVisible()
})

test("not covered: the API's exact line, and no citation", async ({ page }) => {
  await answerWith(page, notCovered)
  expect(await read(page)).toContain(notCovered.message)
  await expect(claims(page)).toHaveCount(0)
  await expect(cited(page)).toHaveCount(0)
})

test("the label is there at every step, and the warning with every answer", async ({ page }) => {
  for (const answer of [answered, partly, notCovered]) {
    const question = await plan({ steps: [{ wait: true }, ending(answer)] })
    await page.goto("/")
    await ask(page, question)
    await isWorking(page)
    await expect(page.getByText(LABEL, { exact: true })).toBeVisible()
    await go(question)
    await expect(page.getByText(answer.warning, { exact: true })).toBeVisible()
    await expect(page.getByText(LABEL, { exact: true })).toBeVisible()
  }
})

test("claims arrive with their citations, and the end equals the finished answer", async ({ page }) => {
  // The finished answer has the claims in the other order, so the page must follow it.
  const turned = { ...answered, claims: [...answered.claims].reverse() }
  const question = await plan({ steps: [{ wait: true }, first!, second!, ending(turned)] })
  await page.goto("/")
  await ask(page, question)
  await expect(page.getByText("Looking through the policies")).toBeVisible()
  await expect(claims(page)).toHaveCount(0)
  await go(question)
  await isFinished(page)
  await expect(claims(page)).toHaveText(turned.claims.map((claim) => claim.text))
  await expect(cited(page).nth(0)).toContainText("Superseded")

  const waiting = await plan({ steps: [first!, second!, { wait: true }] })
  await ask(page, waiting)
  await expect(page.getByText("Checking the next point")).toBeVisible()
  await expect(claims(page)).toHaveText(answered.claims.map((claim) => claim.text))
  await expect(cited(page).nth(1)).toContainText("Superseded")
})

test("a second question replaces the first answer, and sends only itself", async ({ page }) => {
  await answerWith(page, answered)
  const sent: unknown[] = []
  page.on("request", (request) => request.url().endsWith("/api/ask") && request.method() === "POST" && sent.push(request.postDataJSON()))
  const question = await plan({ steps: [ending(notCovered)] })
  const before = await page.getByRole("heading", { level: 1 }).innerText()
  await ask(page, question)
  await expect(page.getByRole("heading", { level: 1 })).toHaveText(question)
  await isFinished(page)
  expect(sent).toEqual([{ question }])
  const now = await read(page)
  for (const old of [before, ...answered.claims.map((claim) => claim.text)]) expect(now).not.toContain(old)
})

test("screen readers hear the start and the end, and continue from the question", async ({ page }) => {
  await page.goto("/")
  await expect(announced(page)).toHaveAttribute("aria-live", "polite") // there before anything is said
  await expect(announced(page)).toHaveText("")
  for (const [answer, said] of [
    [answered, "Answer ready, with 2 points."],
    [partly, `Answer ready, with 1 point. ${partly.message}`],
    [notCovered, notCovered.message],
  ] as const) {
    const question = await plan({ steps: [{ wait: true }, ending(answer)] })
    await ask(page, question)
    await expect(announced(page)).toHaveText(STARTED)
    await expect(page.getByRole("heading", { level: 1 })).toBeFocused()
    await go(question)
    await expect(announced(page)).toHaveText(said)
  }
})

test("asking the same question again also continues from the question", async ({ page }) => {
  await page.goto("/")
  const question = await plan({ steps: [ending(answered)] })
  for (let time = 1; time <= 2; time++) {
    await ask(page, question)
    await isFinished(page)
    await expect(page.getByRole("heading", { level: 1 })).toBeFocused()
  }
})

test.describe("page checks", () => {
  const hotel = "What's the hotel limit per night for business trips in India?"
  const long = "Passwords and Multi-Factor Authentication Policy"

  test("answered", async ({ page }) => {
    await answerWith(page, answered, hotel)
    await checkPage(page, "answer")
  })

  test("partly answered", async ({ page }) => {
    await answerWith(page, partly, hotel)
    await checkPage(page, "answer-partly")
  })

  test("not covered", async ({ page }) => {
    await answerWith(page, notCovered, "Do I get paid time off if I'm called up for jury service?")
    await checkPage(page, "answer-not-covered")
  })

  test("while working", async ({ page }) => {
    await page.goto("/")
    await ask(page, await plan({ steps: [{ wait: true }] }))
    await isWorking(page)
    await checkPage(page, "answer-working")
  })

  test("between claims", async ({ page }) => {
    await page.goto("/")
    await ask(page, await plan({ steps: [first!, second!, { wait: true }] }))
    await expect(claims(page)).toHaveCount(2)
    await checkPage(page, "answer-streaming")
  })

  test("the longest question, a word that never ends, and long names", async ({ page }) => {
    const citations = answered.citations.map((citation) => ({ ...citation, title: long, section: "Appendix A" }))
    const answer = { ...answered, citations, claims: [{ ...answered.claims[0]!, text: `See ${"verylong".repeat(30)}.` }, answered.claims[1]!] }
    await answerWith(page, answer, "How many giraffes may I bring to work? ".repeat(12).trim())
    await checkPage(page, "answer-long")
    await answerWith(page, answer, "x".repeat(500))
    await checkPage(page, "answer-long-word")
  })

  test("a second question shows a change within 100 milliseconds", async ({ page }) => {
    await answerWith(page, answered)
    const box = page.getByLabel("Your question")
    await box.fill(await plan({ steps: [{ wait: true }] }))
    expect(await reaction(page, box, () => box.press("Enter"))).toBeLessThanOrEqual(100)
  })
})
