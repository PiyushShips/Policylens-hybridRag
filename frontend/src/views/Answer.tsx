import { useEffect, useRef, type ReactNode } from "react"
import type { Citation as Cited, Claim } from "../api.ts"
import { Citation } from "../parts/Citation.tsx"
import type { Visit } from "../visit.ts"

/** Which citation is open, and how to open one. `key` tells apart two citations of the same section. */
export interface Sources {
  openKey: string | null
  open: (key: string, citation: Cited, button: HTMLElement) => void
}

type Shown = { text: string; citations: Cited[] }

/** The finished answer lists its citations once, so each claim's own are looked up. */
function withCitations(claims: Claim[], citations: Cited[]): Shown[] {
  const byId = new Map(citations.map((citation) => [citation.chunk_id, citation]))
  return claims.map(({ text, chunk_ids }) => ({ text, citations: chunk_ids.flatMap((id) => byId.get(id) ?? []) }))
}

function Claims({ claims, sources }: { claims: Shown[]; sources: Sources }) {
  return (
    <div className="space-y-8 sm:space-y-10">
      {claims.map((claim, index) => (
        <div key={index}>
          <p data-testid="claim" className="text-[19px] leading-[1.52] tracking-[-0.01em] wrap-anywhere sm:text-[21px] sm:leading-[1.5]">
            {claim.text}
          </p>
          <ul aria-label="Sources" className="mt-3 flex flex-wrap gap-2">
            {claim.citations.map((citation) => {
              const key = `${index} ${citation.chunk_id}`
              return (
                <li key={key} className="max-w-full">
                  <Citation
                    citation={citation}
                    open={sources.openKey === key}
                    onOpen={(button) => sources.open(key, citation, button)}
                  />
                </li>
              )
            })}
          </ul>
        </div>
      ))}
    </div>
  )
}

function Working({ started }: { started: boolean }) {
  return (
    <p className="flex items-center gap-2.5 text-[15px] text-quiet">
      <span aria-hidden className="flex gap-[5px]">
        {["", "[animation-delay:200ms]", "[animation-delay:400ms]"].map((delay) => (
          <span key={delay} className={`size-[7px] rounded-full bg-ink motion-safe:animate-pulse ${delay}`} />
        ))}
      </span>
      {started ? "Checking the next point" : "Looking through the policies"}
    </p>
  )
}

/** The API's line about what wasn't found. Its first sentence is the headline if nothing was. */
function NotCovered({ message }: { message: string }) {
  const end = message.indexOf(". ") + 1
  return (
    <div className="wrap-anywhere">
      <p className="text-[44px] leading-[1.1] font-semibold tracking-[-0.04em] sm:text-[64px]">{message.slice(0, end)}</p>{" "}
      <p className="mt-3 text-[19px] leading-[1.45] tracking-[-0.01em] sm:mt-4 sm:text-[23px]">{message.slice(end).trim()}</p>
    </div>
  )
}

interface Props {
  visit: Exclude<Visit, { step: "idle" }>
  box: ReactNode
  /** What went wrong, if there is no answer. */
  message: ReactNode
  sources: Sources
  onRetrieval: () => void
  /** True after "Back to answer", so that a keyboard continues from the link that was used. */
  cameBack: boolean
}

export function Answer({ visit, box, message, sources, onRetrieval, cameBack }: Props) {
  const link = useRef<HTMLButtonElement>(null)
  useEffect(() => {
    if (cameBack) link.current?.focus()
  }, [cameBack])

  const title = useRef<HTMLHeadingElement>(null)
  // The box that was used is gone, so keyboards and screen readers continue from the question.
  const working = visit.step === "working"
  useEffect(() => {
    if (working) title.current?.focus()
  }, [working])

  const answer = visit.step === "finished" ? visit.answer : null
  const claims = visit.step === "working" ? visit.claims : answer ? withCitations(answer.claims, answer.citations) : []
  const count = answer?.sections.length ?? 0
  const notCovered = answer?.outcome === "not covered"
  const size = notCovered
    ? "text-[19px] leading-[1.4] text-quiet sm:text-[21px]"
    : visit.question.length > 120
      ? "text-[22px] leading-[1.3] font-semibold tracking-[-0.02em] sm:text-[28px]"
      : "text-[32px] leading-[1.14] font-semibold tracking-[-0.035em] sm:text-[44px] sm:leading-[1.11]"

  return (
    <div className="mx-auto flex w-full max-w-[752px] min-w-0 flex-1 flex-col pt-8 sm:pt-[74px]">
      <h1 ref={title} tabIndex={-1} className={`whitespace-pre-line outline-none wrap-anywhere ${size}`}>
        {visit.question}
      </h1>
      <div className={notCovered ? "mt-10 sm:mt-12" : "mt-7 sm:mt-11"}>
        <Claims claims={claims} sources={sources} />
        {working && (
          <div className={claims.length ? "mt-8" : ""}>
            <Working started={claims.length > 0} />
          </div>
        )}
        {message}
        {answer && notCovered && <NotCovered message={answer.message ?? ""} />}
        {answer && !notCovered && answer.message && (
          <div className="mt-8 rounded-[28px] bg-panel p-6 wrap-anywhere">
            <h2 className="text-[21px] font-semibold tracking-[-0.02em]">Part of it is missing.</h2>
            <p className="mt-1.5 text-[17px] leading-[1.5] text-quiet">{answer.message}</p>
          </div>
        )}
        {answer && (
          <>
            <p className="mt-8 text-sm leading-[1.5] text-quiet sm:mt-10">{answer.warning}</p>
            <div className="mt-7 border-t border-line pt-4 sm:mt-9 sm:pt-5">
              <button ref={link} type="button" onClick={onRetrieval} className="flex items-center gap-2 py-1 text-left text-[17px] text-link hover:underline">
                {notCovered ? `See the ${count === 1 ? "section" : `${count} sections`} it checked` : "How it was retrieved"}
                <svg aria-hidden viewBox="0 0 12 12" className="size-3 shrink-0 fill-none stroke-current stroke-2">
                  <path d="M4 1.5L8.5 6 4 10.5" strokeLinecap="round" strokeLinejoin="round" />
                </svg>
              </button>
            </div>
          </>
        )}
      </div>
      {!working && <div className="mt-auto pt-10">{box}</div>}
    </div>
  )
}
