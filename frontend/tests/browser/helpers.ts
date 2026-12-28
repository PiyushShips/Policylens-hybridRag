import { expect, type Page } from "@playwright/test"
import { BACKEND } from "../addresses.ts"
import type { Plan } from "../fake-backend.ts"

const post = (path: string, body: unknown) => fetch(BACKEND + path, { method: "POST", body: JSON.stringify(body) })

/** A question no other test asks, with the reply it will get. */
export async function plan(reply: Plan): Promise<string> {
  const question = `Made-up question ${crypto.randomUUID()}`
  await post("/test/plan", { question, plan: reply })
  return question
}

export const go = (question: string) => post("/test/go", { question })

export async function timesAsked(question: string): Promise<number> {
  const asked: string[] = await (await fetch(`${BACKEND}/test/asked`)).json()
  return asked.filter((one) => one === question).length
}

export async function ask(page: Page, question: string) {
  await expect(page.getByRole("status")).toHaveText("Ready")
  await page.getByLabel("Your question").fill(question)
  await page.getByRole("button", { name: "Ask", exact: true }).click()
}
