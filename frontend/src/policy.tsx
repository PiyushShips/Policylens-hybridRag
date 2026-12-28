/**
 * Policy text as paragraphs, lists and tables.
 *
 * The text uses five simple patterns, with an empty line between them: a heading, a numbered
 * paragraph, a bullet, a table and a plain line. Anything else is shown as it is, never dropped.
 * React writes all of it as text, so HTML in a policy can't run.
 */

import type { KeyboardEvent, ReactNode } from "react"
import type { Citation } from "./api.ts"

export type Block =
  | { kind: "heading" | "label" | "plain"; text: string }
  | { kind: "numbered"; number: string; text: string }
  | { kind: "bullets"; items: string[] }
  | { kind: "table"; head: string[] | null; rows: string[][] }

/** As it is written in the policies: "6. Hotels" or "Appendix A. Summary of limits". */
export const headingOf = ({ section, heading }: Pick<Citation, "section" | "heading">) => `${section}. ${heading}`

const cells = (line: string) => line.slice(1, -1).split("|")

function readTable(block: string): Block | null {
  const lines = block.split("\n")
  if (!lines.every((line) => /^\|.*\|$/.test(line)) || !/^\|(-{3,}\|)+$/.test(lines[1] ?? "")) return null
  const head = cells(lines[0]!)
  const rows = lines.slice(2).map(cells)
  // The details at the start of a policy are names and values, with no row of column names.
  return head[0] === "Policy number" ? { kind: "table", head: null, rows: [head, ...rows] } : { kind: "table", head, rows }
}

function readBlock(block: string): Block {
  const table = readTable(block)
  if (table) return table
  if (!block.includes("\n")) {
    const [, number, text] = /^((?:\d+|[A-Z])\.\d+) (.+)$/.exec(block) ?? []
    if (number && text) return { kind: "numbered", number, text }
    if (/^(\d+|Appendix [A-Z])\. /.test(block)) return { kind: "heading", text: block }
    if (block.startsWith("- ")) return { kind: "bullets", items: [block.slice(2)] }
    if (!/[.:;,?!]/.test(block)) return { kind: "label", text: block } // a small title, such as "A customer dinner"
  }
  return { kind: "plain", text: block }
}

/** `shownHeading` is left out if the text starts with it, because it is already shown above. */
export function readPolicy(text: string, shownHeading?: string): Block[] {
  const blocks: Block[] = []
  text.split(/\n{2,}/).forEach((part, index) => {
    if (!part.trim() || (index === 0 && part === shownHeading)) return
    const block = readBlock(part)
    const last = blocks.at(-1)
    if (block.kind === "bullets" && last?.kind === "bullets") last.items.push(...block.items)
    else blocks.push(block)
  })
  return blocks
}

/** WebKit, the engine behind Safari, didn't do this by itself in our tests. */
function scroll(event: KeyboardEvent<HTMLElement>) {
  const step = { ArrowLeft: -40, ArrowRight: 40 }[event.key]
  if (!step) return
  event.preventDefault()
  event.currentTarget.scrollBy({ left: step })
}

function show(block: Block): ReactNode {
  switch (block.kind) {
    case "heading":
      return <h3 className="font-semibold">{block.text}</h3>
    case "label":
      return <p className="font-semibold">{block.text}</p>
    case "plain":
      return <p className="whitespace-pre-line">{block.text}</p>
    case "numbered":
      return (
        <p className="flex">
          <span className="min-w-10 shrink-0 pr-2 text-quiet">{block.number}</span> <span>{block.text}</span>
        </p>
      )
    case "bullets":
      return (
        <ul className="list-disc space-y-1 pl-10 marker:text-quiet">
          {block.items.map((item, index) => (
            <li key={index}>{item}</li>
          ))}
        </ul>
      )
    case "table":
      return (
        // Named and in the Tab order, so that a wide table can be scrolled with a keyboard.
        <div role="group" aria-label="Table" tabIndex={0} onKeyDown={scroll} className="overflow-x-auto">
          <table className="w-full text-left text-[15px] wrap-normal [&_td]:border-t [&_td]:border-line [&_td]:py-2 [&_td]:pr-4 [&_td]:align-top [&_th]:py-2 [&_th]:pr-4 [&_th]:align-bottom [&_th]:font-semibold">
            {block.head && (
              <thead>
                <tr>
                  {block.head.map((cell, index) => (
                    <th key={index} scope="col">
                      {cell}
                    </th>
                  ))}
                </tr>
              </thead>
            )}
            <tbody>
              {block.rows.map((row, index) => (
                <tr key={index}>
                  {row.map((cell, column) => (
                    <td key={column}>{cell}</td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )
  }
}

export function PolicyText({ text, shownHeading }: { text: string; shownHeading?: string }) {
  return (
    <div className="space-y-4">
      {readPolicy(text, shownHeading).map((block, index) => (
        <div key={index}>{show(block)}</div>
      ))}
    </div>
  )
}
