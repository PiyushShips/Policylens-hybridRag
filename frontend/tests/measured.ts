import { appendFileSync } from "node:fs"

/** Keeps a measured number for `scripts/ui/visit.py`, which names the file. Otherwise it does nothing. */
export function keep(what: "reaction_ms" | "first_view_bytes" | "accessibility_failures", value: number) {
  const file = process.env.POLICYLENS_MEASURED
  if (file) appendFileSync(file, JSON.stringify({ what, value }) + "\n")
}
