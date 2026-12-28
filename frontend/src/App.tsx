import { useEffect, useReducer, useState, type FormEvent } from "react"
import { ask, isReady } from "./api.ts"
import { IDLE, next } from "./visit.ts"

/** A bare page that proves the stream works. The design starts in T3. */
export function App() {
  const [visit, change] = useReducer(next, IDLE)
  const [question, setQuestion] = useState("")
  const [ready, setReady] = useState(false)

  useEffect(() => {
    isReady().then(setReady)
  }, [])

  function submit(event: FormEvent) {
    event.preventDefault()
    if (visit.step === "working") return
    change({ type: "asked", question })
    ask(question, change)
  }

  const claims = visit.step === "working" ? visit.claims : visit.step === "finished" ? visit.answer.claims : []
  return (
    <main>
      <p role="status">{ready ? "Ready" : "Not ready"}</p>
      <form onSubmit={submit}>
        <input aria-label="Your question" value={question} onChange={(event) => setQuestion(event.target.value)} />
        <button>Ask</button>
      </form>
      <p data-testid="step">{visit.step}</p>
      <ul>
        {claims.map((claim, index) => (
          <li key={index}>{claim.text}</li>
        ))}
      </ul>
      {visit.step === "finished" && <p>{visit.answer.message}</p>}
      {visit.step === "failed" && <p role="alert">{visit.problem.message}</p>}
    </main>
  )
}
