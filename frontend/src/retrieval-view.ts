import { useEffect, useState } from "react"

const STATE = "retrieval"
const isShown = () => history.state === STATE

/**
 * Whether "How it was retrieved" is shown. It is a step in the browser's history, so the
 * Back button returns to the answer instead of leaving the page. The address never changes,
 * so it can't give the question away (R16).
 */
export function useRetrievalView(onMove: () => void) {
  const [shown, setShown] = useState(false)

  useEffect(() => {
    if (isShown()) history.replaceState(null, "") // the page was reloaded, so there is no answer to show
  }, [])

  useEffect(() => {
    const moved = () => {
      setShown(isShown())
      onMove()
    }
    addEventListener("popstate", moved)
    return () => removeEventListener("popstate", moved)
  })

  return {
    shown,
    show() {
      history.pushState(STATE, "")
      setShown(true)
      onMove()
    },
    back: () => history.back(),
  }
}
