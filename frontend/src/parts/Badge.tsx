import type { Status } from "../api.ts"

const SHOWN = {
  current: ["Current", "bg-now text-now-ink"],
  superseded: ["Superseded", "bg-old text-old-ink"],
} as const

/** Always in words, never only by a color. */
export function Badge({ status }: { status: Status }) {
  const [text, color] = SHOWN[status]
  return <span className={`rounded-full px-2.5 text-xs leading-[22px] font-semibold ${color}`}>{text}</span>
}
