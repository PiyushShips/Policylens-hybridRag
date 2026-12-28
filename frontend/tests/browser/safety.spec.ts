import { expect, test, type Page } from "@playwright/test"
import { sources, written } from "../fake-backend.ts"
import { BACKEND } from "../addresses.ts"
import samples from "../samples.json" with { type: "json" }
import { ask, claims, isFinished, isWorking, plan } from "./helpers.ts"

const { answered, "partly answered": partly } = samples.answers
const citations = (page: Page) => page.getByRole("list", { name: "Sources" }).getByRole("button")
const panel = (page: Page) => page.getByRole("dialog")
const retrieval = (page: Page) => page.getByRole("button", { name: "How it was retrieved" })

test("HTML and script are shown as plain text everywhere, and nothing runs", async ({ page }) => {
  const evil = (where: string) => `<img src=x onerror="window.ran='${where}'"><script>window.ran='${where}'</script><b>${where}</b> javascript:alert(1)`
  const dialogs: string[] = []
  page.on("dialog", (dialog) => (dialogs.push(dialog.message()), dialog.dismiss()))
  const section = { ...partly.sections[0]!, title: evil("title"), heading: evil("heading") }
  const { rank: _, score: __, ...citation } = section
  const answer = {
    ...partly,
    claims: [{ text: evil("claim"), chunk_ids: [section.chunk_id] }],
    citations: [citation],
    message: `I didn't find this part: ${evil("missing")}`,
    sections: [section],
  }
  const headers = { "Access-Control-Allow-Origin": "*" }
  await page.route("**/api/ask", (route) =>
    route.fulfill({ body: written("answer", answer), headers: { ...headers, "Content-Type": "text/event-stream" } }),
  )
  const text = `${evil("plain")}\n\n1.1 ${evil("paragraph")}\n\n- ${evil("bullet")}\n\n|${evil("column")}|\n|---|\n|${evil("cell")}|`
  await page.route("**/api/sources/**", (route) => route.fulfill({ json: { ...samples.source, ...citation, text }, headers }))
  await page.goto("/")
  await ask(page, evil("question"))
  await isFinished(page)
  const seen = async (places: string[]) => {
    const shown = await page.locator("body").innerText()
    for (const place of places) expect(shown).toContain(evil(place))
    expect(await page.locator("#root :is(img, script, b, a)").count()).toBe(0)
  }
  await seen(["question", "claim", "missing", "title"])
  await citations(page).click()
  await expect(panel(page)).toContainText("cell")
  await seen(["title", "heading", "plain", "paragraph", "bullet", "column", "cell"])
  await page.keyboard.press("Escape")
  await retrieval(page).click()
  await seen(["question", "title", "heading"])

  await page.unrouteAll()
  await page.goto("/")
  await ask(page, await plan({ status: 500, body: { code: "failed", message: evil("error") } }))
  await expect(page.getByRole("alert")).toBeVisible()
  await seen(["error"])
  await page.waitForTimeout(200)
  expect(await page.evaluate(() => (window as any).ran)).toBeUndefined()
  expect(dialogs).toEqual([])
})

test("a whole visit contacts only the page and the backend, and leaves the question nowhere", async ({ page, context, baseURL }) => {
  const contacted = new Set<string>()
  const addresses: string[] = []
  page.on("request", (request) => {
    contacted.add(new URL(request.url()).origin)
    addresses.push(request.url(), request.headers()["referer"] ?? "")
  })
  page.on("websocket", (socket) => contacted.add(socket.url()))
  await page.goto("/")
  const question = await plan({ steps: [{ send: written("answer", answered) }] })
  await ask(page, question)
  await isFinished(page)
  await citations(page).nth(1).click()
  await expect(panel(page)).toContainText("Effective")
  await page.keyboard.press("Escape")
  await retrieval(page).click()
  await page.getByRole("button", { name: "Back to answer" }).click()
  await isFinished(page)
  expect([...contacted].sort()).toEqual([BACKEND, baseURL!].sort())

  const kept = await page.evaluate(async () => ({
    address: location.href,
    title: document.title,
    state: history.state,
    local: { ...localStorage },
    session: { ...sessionStorage },
    cookies: document.cookie,
    databases: await indexedDB.databases(),
    caches: "caches" in window ? await caches.keys() : [],
  }))
  expect(kept).toEqual({ address: `${baseURL}/`, title: "PolicyLens", state: null, local: {}, session: {}, cookies: "", databases: [], caches: [] })
  expect(await context.cookies()).toEqual([])
  const id = question.split(" ").at(-1)!
  expect(addresses.filter((address) => address.includes(id))).toEqual([])
})

test("a whole visit works with the keyboard only", async ({ page, browserName }) => {
  // On a Mac, Safari reaches buttons with Option and Tab unless a setting is changed.
  const tab = browserName === "webkit" && process.platform === "darwin" ? "Alt+Tab" : "Tab"
  const focused = page.locator(":focus")
  async function reach(name: string | RegExp) {
    for (let press = 0; press < 25; press++) {
      const label = (await focused.count()) ? ((await focused.getAttribute("aria-label")) ?? (await focused.innerText())) : ""
      if (typeof name === "string" ? label === name : name.test(label)) return
      await page.keyboard.press(tab)
    }
    throw new Error(`${name} can't be reached with the keyboard`)
  }
  await page.goto("/")
  await expect(page.getByRole("status")).toHaveText("Ready")
  const question = await plan({ steps: [{ send: written("answer", answered) }] })
  await reach("Your question")
  await page.keyboard.type(question)
  await page.keyboard.press("Enter")
  await isFinished(page)

  await reach("Made-up, section 2")
  await page.keyboard.press("Enter")
  await expect(panel(page)).toContainText(sources["HR-90:2:1"]!.heading)
  await reach("Close")
  await page.keyboard.press("Space")
  await expect(panel(page)).toHaveCount(0)
  await expect(focused).toHaveText("Made-up, section 2")

  await reach("How it was retrieved")
  await page.keyboard.press("Enter")
  await expect(page.getByRole("heading", { level: 1 })).toHaveText("How it was retrieved")
  await reach("Rule 4")
  await page.keyboard.press("Enter")
  await expect(panel(page)).toContainText("Rule 4")
  await page.keyboard.press("Escape")
  await expect(focused).toHaveText("Rule 4")
  for (let press = 0; press < 25 && !(await focused.innerText()).includes("Back to answer"); press++) await page.keyboard.press(`Shift+${tab}`)
  await page.keyboard.press("Enter")
  await isFinished(page)

  await reach("Your question")
  await page.keyboard.type(await plan({ status: 500, body: samples.stream_errors.failed }))
  await page.keyboard.press("Enter")
  await expect(page.getByRole("alert")).toBeVisible()
  await reach("Try again")
  await page.keyboard.press("Enter")
  await expect(page.getByRole("alert")).toBeVisible()
  await expect(claims(page)).toHaveCount(0)
})

test("animation stops for people who turned it off", async ({ page }) => {
  const running = () => page.evaluate(() => document.getAnimations().length)
  for (const [reducedMotion, moves] of [["no-preference", true], ["reduce", false]] as const) {
    await page.emulateMedia({ reducedMotion })
    await page.goto("/")
    await ask(page, await plan({ steps: [{ wait: true }] }))
    await isWorking(page)
    expect((await running()) > 0).toBe(moves)
  }
})
