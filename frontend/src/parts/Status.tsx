import type { Health } from "../health.ts"

const SHOWN = {
  checking: null,
  ready: ["Ready", "bg-good"],
  waking: ["Waking up", "bg-wait"],
  unreachable: ["Can't be reached", "bg-bad"],
} as const

export function Status({ health }: { health: Health }) {
  const [text, color] = SHOWN[health] ?? []
  return (
    <p role="status" className="flex items-center gap-2 text-[13px] text-quiet">
      {text && (
        <>
          <span aria-hidden className={`size-[7px] rounded-full ${color}`} />
          {text}
        </>
      )}
    </p>
  )
}
