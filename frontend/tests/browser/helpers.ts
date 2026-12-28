import { expect, type Page } from "@playwright/test"
import { BACKEND } from "../addresses.ts"
import samples from "../samples.json" with { type: "json" }
import type { Plan } from "../fake-backend.ts"

const post = (path: string, body: unknown) => fetch(BACKEND + path, { method: "POST", body: JSON.stringify(body) })

/** A question no other test asks, with the reply it will get. Give `question` to change a reply. */
export async function plan(reply: Plan, question = `Made-up question ${crypto.randomUUID()}`): Promise<string> {
  await post("/test/plan", { question, plan: reply })
  return question
}

export const go = (question: string) => post("/test/go", { question })

export async function timesAsked(question: string): Promise<number> {
  const asked: string[] = await (await fetch(`${BACKEND}/test/asked`)).json()
  return asked.filter((one) => one === question).length
}

/** The claims on the page, and which step of an answer it shows. */
export const claims = (page: Page) => page.getByTestId("claim")

export const isWorking = (page: Page) => expect(page.getByText(/^(Looking through the policies|Checking the next point)$/)).toBeVisible()

export const isFinished = (page: Page) => expect(page.getByText(samples.answers.answered.warning, { exact: true })).toBeVisible()

export async function ask(page: Page, question: string) {
  await expect(page.getByRole("status")).toHaveText("Ready")
  await page.getByLabel("Your question").fill(question)
  await page.getByRole("button", { name: "Ask", exact: true }).click()
}
