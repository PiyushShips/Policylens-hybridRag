import type { Citation as Cited } from "../api.ts"
import { nameOf } from "../words.ts"
import { Badge } from "./Badge.tsx"

/** Names the section behind a claim, and opens it. */
export function Citation({ citation, open, onOpen }: { citation: Cited; open: boolean; onOpen: (button: HTMLElement) => void }) {
  return (
    <button
      type="button"
      aria-haspopup="dialog"
      aria-expanded={open}
      onClick={(event) => onOpen(event.currentTarget)}
      className="inline-flex min-h-8 max-w-full flex-wrap items-center gap-x-2 rounded-2xl bg-panel px-3.5 py-1 text-left text-sm font-medium text-link hover:bg-idle aria-expanded:bg-action aria-expanded:text-white"
    >
      {nameOf(citation)}
      {citation.status === "superseded" && <Badge status="superseded" />}
    </button>
  )
}
