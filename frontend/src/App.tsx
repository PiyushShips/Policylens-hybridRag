import { useEffect, useReducer, useRef, useState } from "react"
import { ask, type Citation, type VisitEvent } from "./api.ts"
import { useHealth } from "./health.ts"
import { Message } from "./parts/Message.tsx"
import { QuestionBox } from "./parts/QuestionBox.tsx"
import { SourcePanel } from "./parts/SourcePanel.tsx"
import { Status } from "./parts/Status.tsx"
import { Answer } from "./views/Answer.tsx"
import { useRetrievalView } from "./retrieval-view.ts"
import { Home } from "./views/Home.tsx"
import { Retrieval } from "./views/Retrieval.tsx"
import { IDLE, next } from "./visit.ts"
import { LABEL, STARTED, finishedText } from "./words.ts"

/** The same width at which the layout changes. */
const isPhone = () => !matchMedia("(min-width: 40rem)").matches

export function App() {
  const [visit, change] = useReducer(next, IDLE)
  const [question, setQuestion] = useState("")
  const [health, checkHealth] = useHealth()
  const asking = useRef(false) // set at once, so that two quick presses can't both send

  const [opened, setOpened] = useState<{ key: string; citation: Citation; button: HTMLElement } | null>(null)

  const [cameBack, setCameBack] = useState(false)
  const retrieval = useRetrievalView(() => {
    setOpened(null)
    setCameBack(true)
  })
  const returnTo = useRef<HTMLElement>(null)

  function close() {
    returnTo.current = opened?.button ?? null
    setOpened(null)
  }

  // Closing returns to the citation that opened the panel. It has to wait until the panel is
  // gone, because nothing behind a panel that covers the page can be focused.
  useEffect(() => {
    if (opened) return
    returnTo.current?.focus({ preventScroll: true })
    returnTo.current = null
  }, [opened])

  function open(key: string, citation: Citation, button: HTMLElement) {
    if (opened?.key === key) close()
    else setOpened({ key, citation, button })
  }

  function arrived(event: VisitEvent) {
    if (event.type === "discard" || event.type === "failed") setOpened(null) // its citation is gone
    change(event)
  }

  // After an error the question goes back in the box, so that it can be changed or sent again.
  // It is never sent again by itself, because each one is paid for.
  useEffect(() => {
    if (visit.step !== "failed") return
    setQuestion(visit.question)
    if (["lost", "no_ending", "not_ready"].includes(visit.problem.code)) checkHealth()
  }, [visit])

  function send(asked: string) {
    if (health !== "ready") return setQuestion(asked) // kept, so it can be sent once the backend is ready
    if (asking.current) return
    asking.current = true
    change({ type: "asked", question: asked })
    setQuestion("")
    setOpened(null)
    setCameBack(false)
    ask(asked, arrived).finally(() => (asking.current = false))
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

  const announced =
    visit.step === "working" ? STARTED : visit.step === "finished" ? finishedText(visit.answer.claims.length, visit.answer.message) : ""
  const sources = { openKey: opened?.key ?? null, open }
  return (
    <div className="flex min-h-dvh flex-col px-5 sm:px-10">
      <header className="flex items-center justify-between pt-3.5 pb-4">
        <p className="text-[19px] font-semibold tracking-[-0.03em]">PolicyLens</p>
        <Status health={health} />
      </header>
      <main className={`flex flex-1 flex-col ${opened ? "lg:grid lg:grid-cols-[minmax(0,1fr)_480px] lg:gap-16" : ""}`}>
        {visit.step === "idle" ? (
          <Home box={box(isPhone() ? "Ask a question" : "Ask about leave, laptops, expenses…")} onExample={send} />
        ) : retrieval.shown && visit.step === "finished" ? (
          <Retrieval question={visit.question} answer={visit.answer} sources={sources} onBack={retrieval.back} />
        ) : (
          <Answer
            visit={visit}
            box={box("Ask another question")}
            message={
              visit.step === "failed" && <Message problem={visit.problem} health={health} onRetry={() => send(visit.question)} />
            }
            sources={sources}
            onRetrieval={retrieval.show}
            cameBack={cameBack}
          />
        )}
        {opened && <SourcePanel key={opened.key} citation={opened.citation} onClose={close} />}
      </main>
      <p aria-live="polite" data-testid="announced" className="sr-only">
        {announced}
      </p>
      <footer className="pt-5 pb-6 text-center text-xs leading-[18px] text-quiet">{LABEL}</footer>
    </div>
  )
}
