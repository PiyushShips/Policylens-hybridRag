import { useReducer, useRef, useState } from "react"
import { ask } from "./api.ts"
import { useHealth } from "./health.ts"
import { QuestionBox } from "./parts/QuestionBox.tsx"
import { Status } from "./parts/Status.tsx"
import { Home } from "./views/Home.tsx"
import { IDLE, next } from "./visit.ts"
import { LABEL } from "./words.ts"

/** The same width at which the layout changes. */
const isPhone = () => !matchMedia("(min-width: 40rem)").matches

export function App() {
  const [visit, change] = useReducer(next, IDLE)
  const [question, setQuestion] = useState("")
  const [health, checkHealth] = useHealth()
  const asking = useRef(false) // set at once, so that two quick presses can't both send

  function send(asked: string) {
    if (health !== "ready") return setQuestion(asked) // kept, so it can be sent once the backend is ready
    if (asking.current) return
    asking.current = true
    change({ type: "asked", question: asked })
    setQuestion("")
    ask(asked, change).finally(() => (asking.current = false))
  }

  const box = (placeholder: string) => (
    <QuestionBox
      question={question}
      onChange={setQuestion}
      onAsk={send}
      health={health}
      onRetry={checkHealth}
      placeholder={placeholder}
    />
  )

  // The answer has no design yet. That is T4.
  const claims = visit.step === "working" ? visit.claims : visit.step === "finished" ? visit.answer.claims : []
  return (
    <div className="flex min-h-dvh flex-col px-5 sm:px-10">
      <header className="flex items-center justify-between pt-3.5 pb-4">
        <p className="text-[19px] font-semibold tracking-[-0.03em]">PolicyLens</p>
        <Status health={health} />
      </header>
      <main className="flex flex-1 flex-col">
        {visit.step === "idle" ? (
          <Home box={box(isPhone() ? "Ask a question" : "Ask about leave, laptops, expenses…")} onExample={send} />
        ) : (
          <>
            <p data-testid="step">{visit.step}</p>
            <h1>{visit.question}</h1>
            <ul>
              {claims.map((claim, index) => (
                <li key={index}>{claim.text}</li>
              ))}
            </ul>
            {visit.step === "finished" && <p>{visit.answer.message}</p>}
            {visit.step === "failed" && <p role="alert">{visit.problem.message}</p>}
            {visit.step !== "working" && box("Ask another question")}
          </>
        )}
      </main>
      <footer className="pt-5 pb-6 text-center text-xs leading-[18px] text-quiet">{LABEL}</footer>
    </div>
  )
}
