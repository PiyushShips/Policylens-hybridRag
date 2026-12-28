import { existsSync, readFileSync } from "node:fs"
import { resolve } from "node:path"
import { renderToStaticMarkup } from "react-dom/server"
import { describe, expect, it } from "vitest"
import type { Source } from "../../src/api.ts"
import { PolicyText, headingOf, readPolicy } from "../../src/policy.tsx"

const FILE = resolve(import.meta.dirname, "../../../data/app/chunks.jsonl")

const html = (text: string, heading?: string) => renderToStaticMarkup(<PolicyText text={text} shownHeading={heading} />)

/** What a visitor reads: no tags, and the characters HTML writes in another way put back. */
const SPECIAL: Record<string, string> = { "&lt;": "<", "&gt;": ">", "&quot;": '"', "&#x27;": "'", "&amp;": "&" }
const seen = (page: string) => page.replace(/<[^>]+>/g, " ").replace(/&[#\w]+;/g, (one) => SPECIAL[one] ?? one)
const words = (text: string) => text.split(/\s+/).filter(Boolean)

/** The API's text without its table and bullet symbols, worked out separately from the page's code. */
function expected(text: string, heading: string) {
  const lines = text.split("\n")
  if (lines[0] === heading) lines.shift()
  return words(
    lines
      .filter((line) => !/^[|-]{4,}$/.test(line))
      .map((line) => (line.startsWith("|") ? line.replaceAll("|", " ") : line.replace(/^- /, "")))
      .join(" "),
  )
}

// GitHub doesn't have the policies' chunk file, so this one is skipped there. The tests below aren't.
describe.skipIf(!existsSync(FILE))("all Set 1 sections (needs data/app, which isn't in git)", () => {
  const sections: Source[] = existsSync(FILE)
    ? readFileSync(FILE, "utf8").trim().split("\n").map((line) => JSON.parse(line))
    : []

  it("keeps every word and number, in order", () => {
    expect(sections).toHaveLength(406)
    for (const section of sections) {
      const heading = headingOf(section)
      expect(words(seen(html(section.text, heading))), section.chunk_id).toEqual(expected(section.text, heading))
    }
  })

  it("leaves nothing out except a heading at the very start", () => {
    let left_out = 0
    for (const section of sections) {
      const heading = headingOf(section)
      const all = words(seen(html(section.text)))
      const shown = words(seen(html(section.text, heading)))
      if (shown.length === all.length) expect(shown).toEqual(all)
      else {
        left_out++
        expect([...words(heading), ...shown], section.chunk_id).toEqual(all)
      }
    }
    expect(left_out).toBe(366) // in the other 40, the policy's title and details come first
  })

  it("shows all 54 tables as tables, with no symbols left", () => {
    let tables = 0
    for (const section of sections) {
      const page = html(section.text)
      expect(seen(page), section.chunk_id).not.toMatch(/\||---/)
      const has = section.text.includes("|---")
      expect(page.includes("<table"), section.chunk_id).toBe(has)
      if (!has) continue
      tables++
      const lines = section.text.split("\n").filter((line) => line.startsWith("|") && !line.startsWith("|---"))
      expect(page.match(/<tr>/g)).toHaveLength(lines.length)
      expect(page.match(/<t[hd][ >]/g)).toHaveLength(lines.join("").split("|").length - 1 - lines.length)
    }
    expect(tables).toBe(54)
  })

  it("recognizes every pattern, so only plain lines are shown as plain text", () => {
    for (const section of sections) {
      for (const block of readPolicy(section.text)) {
        if (block.kind === "plain") expect(block.text, section.chunk_id).not.toMatch(/^(\||- |\d+\.|[A-Z]\.\d|Appendix )|\n/)
      }
    }
  })
})

describe("made-up sections", () => {
  it("shows every kind of block", () => {
    const text = [
      "6. Giraffes",
      "6.1 You may bring one giraffe.",
      "- Purple ones",
      "- Small ones",
      "A.2 Ask first.",
      "|Type|Limit|\n|---|---|\n|Small|2|\n|Large||",
      "A visit to the zoo",
      "Version: 2.0 Effective date: 2026-01-01",
      "Appendix B. Forms",
    ].join("\n\n")
    expect(readPolicy(text, "6. Giraffes")).toEqual([
      { kind: "numbered", number: "6.1", text: "You may bring one giraffe." },
      { kind: "bullets", items: ["Purple ones", "Small ones"] },
      { kind: "numbered", number: "A.2", text: "Ask first." },
      { kind: "table", head: ["Type", "Limit"], rows: [["Small", "2"], ["Large", ""]] },
      { kind: "label", text: "A visit to the zoo" },
      { kind: "plain", text: "Version: 2.0 Effective date: 2026-01-01" },
      { kind: "heading", text: "Appendix B. Forms" },
    ])
    const page = html(text, "6. Giraffes")
    expect(words(seen(page))).toEqual(expected(text, "6. Giraffes"))
    expect(page).toContain("<li>Purple ones</li><li>Small ones</li>")
    expect(page).toContain('<th scope="col">Limit</th>')
    expect(page).toContain("<td>Small</td><td>2</td>")
  })

  it("keeps the heading when something comes before it, or when it's a different one", () => {
    const text = "Made-up Policy\n\n1. Purpose\n\n1.1 Hello."
    expect(seen(html(text, "1. Purpose"))).toContain("1. Purpose")
    expect(seen(html("2. Rules\n\n2.1 Hello.", "1. Purpose"))).toContain("2. Rules")
  })

  it("shows a policy's details without calling the first row column names", () => {
    const page = html("|Policy number|HR-90|\n|---|---|\n|Version|1.0|")
    expect(page).not.toContain("<th")
    expect(page).toContain("<td>Policy number</td><td>HR-90</td>")
  })

  it.each([
    ["HTML", '<script>alert(1)</script> <img src=x onerror="alert(1)"> & more'],
    ["HTML in a paragraph", "6.1 <b>bold</b>"],
    ["HTML in a bullet", "- <b>bold</b>"],
    ["HTML in a table", "|<b>Type</b>|Limit|\n|---|---|\n|<script>alert(1)</script>|2|"],
  ])("shows %s as plain text", (_, text) => {
    const page = html(text)
    expect(page).not.toMatch(/<(script|img|b)[ >]/)
    const symbols = text.replace(/^- |^\|---.*\n/gm, "").replaceAll("|", " ")
    expect(words(seen(page).replace(/\s+/g, " "))).toEqual(words(symbols))
  })

  it.each([
    ["a table with no line under its first row", "|Type|Limit|\n|Small|2|"],
    ["a table row that is cut off", "|Type|Limit|\n|---|---|\n|Small"],
    ["text over several lines", "One line\nand another\n  and a third"],
    ["a code block", "```\nx | y\n```"],
    ["a bullet over two lines", "- One\n  more"],
    ["another alphabet and an emoji", "規則 🦒 £5"],
  ])("shows %s as it is, and drops nothing", (_, text) => {
    expect(words(seen(html(`1.1 Before.\n\n${text}\n\n1.2 After.`)))).toEqual(words(`1.1 Before. ${text} 1.2 After.`))
  })

  it("shows nothing for empty text", () => {
    expect(readPolicy("")).toEqual([])
    expect(readPolicy("\n\n  \n\n")).toEqual([])
  })
})
