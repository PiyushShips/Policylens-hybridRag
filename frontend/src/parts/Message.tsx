import { useEffect, useState } from "react"
import type { Problem } from "../api.ts"
import type { Health } from "../health.ts"

type Next = "retry" | "countdown" | "read"

/** A headline for each error, and what the visitor can do. The text below it is the API's own (R11). */
const SHOWN: Record<string, [string, Next]> = {
  too_slow: ["That took too long.", "retry"],
  no_ending: ["That took too long.", "retry"],
  failed: ["No answer this time.", "retry"],
  lost: ["The connection was lost.", "retry"],
  not_ready: ["Waking up.", "retry"],
  visitor_per_minute: ["A short break.", "countdown"],
  at_once: ["A busy moment.", "countdown"],
  visitor_per_day: ["That's all for today.", "read"],
  everyone_per_day: ["That's all for today.", "read"],
  cost_per_day: ["That's all for today.", "read"],
  question_length: ["A little shorter.", "read"],
  bad_request: ["Please check your question.", "read"],
}

/** Seconds until `retry_after` is over. Uses the clock, so it's right even if the tab was asleep. */
function useCountdown(seconds: number): number {
  const [end] = useState(() => Date.now() + seconds * 1000)
  const [left, setLeft] = useState(seconds)
  const over = left <= 0
  useEffect(() => {
    if (over) return
    const timer = setInterval(() => setLeft(Math.ceil((end - Date.now()) / 1000)), 200)
    return () => clearInterval(timer)
  }, [end, over])
  return left
}

export function Message({ problem, health, onRetry }: { problem: Problem; health: Health; onRetry: () => void }) {
  const [title, next] = SHOWN[problem.code] ?? ["No answer this time.", "read"]
  const left = useCountdown(next === "countdown" ? (problem.retry_after ?? 0) : 0)
  // When the backend can't be reached, the question box offers to look for it again.
  const button = next !== "read" && health !== "unreachable"
  const label = health === "waking" ? "Getting ready" : left > 0 ? `Ask again in ${left} s` : "Try again"

  return (
    <div className="rounded-[28px] bg-panel p-6 wrap-anywhere sm:p-8">
      <h2 className="text-[24px] leading-[1.2] font-semibold tracking-[-0.03em] sm:text-[28px]">{title}</h2>
      <p role="alert" className="mt-2 text-[17px] leading-[1.5] text-quiet">
        {problem.message}
      </p>
      {button && (
        <button
          type="button"
          onClick={onRetry}
          disabled={left > 0 || health !== "ready"}
          className="mt-6 min-h-11 rounded-full bg-action px-[22px] text-base text-white tabular-nums hover:bg-link disabled:bg-idle disabled:text-quiet"
        >
          {label}
        </button>
      )}
    </div>
  )
}
