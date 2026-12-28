/** Is the backend ready? Hosts that sleep can take a while to wake up. */

import { useEffect, useState } from "react"
import { isReady } from "./api.ts"

/** `checking` is the first moment, when nothing is known yet and nothing is shown. */
export type Health = "checking" | "ready" | "waking" | "unreachable"

const SHOW_WAKING_AFTER = 500
const ASK_AGAIN_EVERY = 2_000
const GIVE_UP_AFTER = 120_000

/** The backend's state, and a way to start asking again. */
export function useHealth(): [Health, () => void] {
  const [health, setHealth] = useState<Health>("checking")
  const [round, setRound] = useState(0)

  useEffect(() => {
    let over = false
    const end = (result: Health) => {
      if (over) return
      over = true
      timers.forEach(clearTimeout)
      setHealth(result)
    }
    // A new check doesn't wait for the last one, because a sleeping host may leave that one hanging.
    const check = () => isReady().then((ready) => ready && end("ready"))
    const timers = [
      setTimeout(() => setHealth("waking"), SHOW_WAKING_AFTER),
      setInterval(check, ASK_AGAIN_EVERY),
      setTimeout(() => end("unreachable"), GIVE_UP_AFTER),
    ]
    check()
    return () => {
      over = true
      timers.forEach(clearTimeout)
    }
  }, [round])

  return [
    health,
    () => {
      setHealth("checking")
      setRound((last) => last + 1)
    },
  ]
}
