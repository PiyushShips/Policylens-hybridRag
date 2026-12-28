import AxeBuilder from "@axe-core/playwright"
import { expect, type Locator, type Page } from "@playwright/test"
import { keep } from "../measured.ts"

const SIZES = [
  { width: 320, height: 640 },
  { width: 390, height: 844 },
  { width: 768, height: 1024 },
  { width: 1280, height: 800 },
]

/** Everything wrong with where things are: sideways scrolling, cut-off text and overlaps. */
function layoutProblems(): string[] {
  const problems: string[] = []
  const wide = document.documentElement.scrollWidth
  if (wide > innerWidth) problems.push(`the page is ${wide} wide in a window of ${innerWidth}`)

  const texts: { text: string; box: DOMRect; element: Element }[] = []
  const walker = document.createTreeWalker(document.body, NodeFilter.SHOW_TEXT)
  while (walker.nextNode()) {
    const node = walker.currentNode
    const element = node.parentElement!
    const text = node.textContent!.trim()
    if (!text || element.closest("script, style, .sr-only") || !element.checkVisibility()) continue
    const range = document.createRange()
    range.selectNodeContents(node)
    // Something behind an open dialog is meant to be covered.
    const dialog = document.querySelector("dialog:modal")
    if (dialog && !dialog.contains(element)) continue
    const scrolls = element.closest(".overflow-x-auto")
    for (const box of range.getClientRects()) {
      if (box.width < 1) continue
      if (!scrolls && (box.left < -0.5 || box.right > innerWidth + 0.5)) problems.push(`outside the window: ${text}`)
      // Lines of a long section that are scrolled out of sight inside the panel.
      const panel = element.closest("dialog")?.getBoundingClientRect()
      if (panel && (box.bottom > panel.bottom || box.top < panel.top)) continue
      if (!scrolls) texts.push({ text, box, element })
    }
    for (let parent: Element | null = element; parent && parent !== document.body; parent = parent.parentElement) {
      const style = getComputedStyle(parent)
      // Only a table may scroll sideways, inside its own area.
      const cut = parent.scrollWidth > parent.clientWidth + 1 && style.overflowX !== "visible" && !parent.matches(".overflow-x-auto")
      if (cut) problems.push(`cut off: ${text}`)
    }
  }
  for (const input of document.querySelectorAll("textarea")) {
    if (input.scrollWidth > input.clientWidth + 1) problems.push("the question box cuts its text off")
  }
  texts.forEach((one, index) => {
    for (const other of texts.slice(index + 1)) {
      const across = Math.min(one.box.right, other.box.right) - Math.max(one.box.left, other.box.left)
      const down = Math.min(one.box.bottom, other.box.bottom) - Math.max(one.box.top, other.box.top)
      // Lines of one paragraph may touch, because letters are given a little more height than the line.
      if (across > 1 && down > 5) problems.push(`"${one.text}" overlaps "${other.text}"`)
    }
  })
  return problems
}

/** The checks every view must pass (specs/007-react-ui/tasks.md). Saves a picture at each size in build/screens. */
export async function checkPage(page: Page, name: string) {
  const before = page.viewportSize()
  const browser = page.context().browser()!.browserType().name()
  for (const size of SIZES) {
    await page.setViewportSize(size)
    await page.waitForTimeout(100) // the panel moves beside or over the answer
    expect(await page.evaluate(layoutProblems), `${name} at ${size.width}`).toEqual([])
    const { violations } = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
      .analyze()
    const found = violations.map((one) => `${one.id}: ${one.nodes.map((node) => node.html).join(" ")}`)
    keep("accessibility_failures", found.length)
    expect(found, `${name} at ${size.width}`).toEqual([])
    await page.screenshot({ path: `build/screens/${name}-${size.width}-${browser}.png` })
  }
  if (before) await page.setViewportSize(before)
}

/** Milliseconds from a click or key to the first change that is drawn. */
export async function reaction(page: Page, target: Locator, act: () => Promise<void>): Promise<number> {
  await target.evaluate((element) => {
    const state = window as unknown as { reaction: Promise<number> }
    state.reaction = new Promise((done) => {
      const pressed = () => {
        const started = performance.now()
        const observer = new MutationObserver(() => {
          observer.disconnect()
          requestAnimationFrame(() => setTimeout(() => done(performance.now() - started)))
        })
        observer.observe(document.body, { subtree: true, childList: true, characterData: true, attributes: true })
      }
      for (const name of ["click", "keydown"]) element.addEventListener(name, pressed, { capture: true, once: true })
    })
  })
  await act()
  const time = await page.evaluate(() => (window as unknown as { reaction: Promise<number> }).reaction)
  keep("reaction_ms", time)
  return time
}
