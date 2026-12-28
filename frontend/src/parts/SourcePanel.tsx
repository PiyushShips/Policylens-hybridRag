import { useEffect, useId, useRef, useState, useSyncExternalStore, type MouseEvent } from "react"
import { getSource, type Citation, type Problem, type Source } from "../api.ts"
import { PolicyText, headingOf } from "../policy.tsx"
import { dateOf, pagesOf } from "../words.ts"
import { Badge } from "./Badge.tsx"

/** Sections already opened, kept until the page closes, so that opening one again is immediate. */
const opened = new Map<string, Source>()

/** Wide enough to show the panel beside the answer. The same width as `lg` in the layout. */
const wide = matchMedia("(min-width: 64rem)")
const watchWidth = (changed: () => void) => {
  wide.addEventListener("change", changed)
  return () => wide.removeEventListener("change", changed)
}

/** The section behind a citation: beside the answer on a computer, over it on a phone. */
export function SourcePanel({ citation, onClose }: { citation: Citation; onClose: () => void }) {
  const id = citation.chunk_id
  const panel = useRef<HTMLDialogElement>(null)
  const title = useId()
  const beside = useSyncExternalStore(watchWidth, () => wide.matches)
  const [source, setSource] = useState(opened.get(id))
  const [problem, setProblem] = useState<Problem | null>(null)
  const [round, setRound] = useState(0)

  useEffect(() => {
    if (beside) panel.current?.show()
    else panel.current?.showModal()
    const dialog = panel.current
    return () => dialog?.close()
  }, [beside])

  useEffect(() => {
    if (opened.has(id)) return
    let left = false
    getSource(id).then(
      (found) => {
        opened.set(id, found)
        if (!left) setSource(found)
      },
      (reason: Problem) => left || setProblem(reason),
    )
    return () => void (left = true)
  }, [id, round])

  function retry() {
    setProblem(null)
    setRound((last) => last + 1)
    panel.current?.querySelector("button")?.focus() // "Try again" is about to disappear
  }

  // On a phone, a tap beside the panel closes it. The dialog itself is hit only outside its content.
  const tapped = (event: MouseEvent) => !beside && event.target === panel.current && onClose()

  return (
    <dialog
      ref={panel}
      aria-labelledby={title}
      onClick={tapped}
      onCancel={(event) => (event.preventDefault(), onClose())}
      onKeyDown={(event) => event.key === "Escape" && (event.preventDefault(), onClose())}
      className="m-0 mt-auto max-h-[85dvh] w-full max-w-none overflow-y-auto overscroll-contain rounded-t-[32px] bg-white text-ink backdrop:bg-black/40 lg:sticky lg:top-7 lg:mt-14 lg:h-[calc(100dvh-190px)] lg:max-h-none lg:min-h-80 lg:rounded-[32px] lg:bg-panel"
    >
      <div className="p-5 pt-7 pb-10 lg:p-8">
        <div className="flex items-start justify-between gap-4">
          <div className="min-w-0 pt-0.5 wrap-anywhere">
            <p className="text-sm leading-5 text-quiet">{citation.title}</p>
            <h2 id={title} className="mt-1 text-[26px] leading-[1.2] font-semibold tracking-[-0.02em]">
              {headingOf(citation)}
            </h2>
          </div>
          <button
            type="button"
            aria-label="Close"
            onClick={onClose}
            className="flex size-11 shrink-0 items-center justify-center rounded-full bg-idle hover:bg-line"
          >
            <svg aria-hidden viewBox="0 0 20 20" className="size-5 stroke-current stroke-2">
              <path d="M5 5l10 10M15 5L5 15" strokeLinecap="round" />
            </svg>
          </button>
        </div>
        <div className="mt-5 flex flex-wrap items-center gap-x-3.5 gap-y-1.5 text-[13px] leading-[22px] text-quiet">
          <Badge status={citation.status} />
          <span>{pagesOf(citation)}</span>
          {source && <span>Version {source.version}</span>}
          {source && <span>Effective {dateOf(source.effective_date)}</span>}
        </div>
        <div aria-live="polite" className="mt-5 text-base leading-6 wrap-anywhere">
          {source ? (
            <PolicyText text={source.text} shownHeading={headingOf(citation)} />
          ) : problem ? (
            <>
              <p>{problem.message}</p>
              <button type="button" onClick={retry} className="mt-4 rounded-full bg-action px-5 py-2.5 text-[15px] text-white hover:bg-link">
                Try again
              </button>
            </>
          ) : (
            <p className="text-quiet">Opening the section…</p>
          )}
        </div>
      </div>
    </dialog>
  )
}
