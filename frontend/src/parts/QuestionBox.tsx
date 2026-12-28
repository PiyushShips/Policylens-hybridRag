import { useId, useRef, type FormEvent, type KeyboardEvent } from "react"
import type { Health } from "../health.ts"
import { MOST_CHARACTERS, lengthOf } from "../words.ts"

interface Props {
  question: string
  onChange: (question: string) => void
  onAsk: (question: string) => void
  health: Health
  onRetry: () => void
  placeholder: string
}

export function QuestionBox({ question, onChange, onAsk, health, onRetry, placeholder }: Props) {
  const box = useRef<HTMLTextAreaElement>(null)
  const note = useId()
  const length = lengthOf(question)
  const tooLong = length > MOST_CHARACTERS
  const blocked = tooLong || health === "waking" || health === "unreachable"

  function submit(event: FormEvent) {
    event.preventDefault()
    if (length && !tooLong && health === "ready") onAsk(question)
    else box.current?.focus()
  }

  function pressed(event: KeyboardEvent<HTMLTextAreaElement>) {
    // While some alphabets are being typed, Enter picks a word and mustn't send the question.
    if (event.key !== "Enter" || event.shiftKey || event.nativeEvent.isComposing) return
    event.preventDefault()
    if (!event.repeat) event.currentTarget.form?.requestSubmit()
  }

  return (
    <form onSubmit={submit}>
      <div className="flex items-end rounded-[32px] bg-panel p-2 pl-7 sm:p-2.5 sm:pl-7 has-focus-visible:outline-3 has-focus-visible:outline-link">
        <textarea
          ref={box}
          rows={1}
          value={question}
          onChange={(event) => onChange(event.target.value)}
          onKeyDown={pressed}
          placeholder={placeholder}
          aria-label="Your question"
          aria-describedby={note}
          aria-invalid={tooLong}
          enterKeyHint="send"
          className="field-sizing-content max-h-48 min-w-0 flex-1 resize-none self-center text-[17px] leading-6 outline-none placeholder:text-quiet sm:text-[19px]"
        />
        <button
          aria-label="Ask"
          aria-disabled={blocked}
          className="ml-3 flex size-11 shrink-0 items-center justify-center rounded-full bg-action text-white hover:bg-link aria-disabled:cursor-default aria-disabled:bg-idle aria-disabled:text-quiet"
        >
          <svg aria-hidden viewBox="0 0 20 20" className="size-5 fill-none stroke-current stroke-2">
            <path d="M10 16V4.5M5 9l5-5 5 5" strokeLinecap="round" strokeLinejoin="round" />
          </svg>
        </button>
      </div>
      <div id={note} aria-live="polite" className="px-7 text-sm text-quiet sm:min-h-11 [&>p]:pt-2.5">
        {tooLong ? (
          <p>
            <strong className="font-semibold text-bad">
              {length} / {MOST_CHARACTERS}
            </strong>{" "}
            Your question is {length} characters long. Please shorten it to {MOST_CHARACTERS} or fewer.
          </p>
        ) : health === "waking" ? (
          <p>PolicyLens is starting. This can take a little while.</p>
        ) : health === "unreachable" ? (
          <p>
            PolicyLens can't be reached.{" "}
            <button type="button" onClick={onRetry} className="font-semibold text-link hover:underline">
              Try again
            </button>
          </p>
        ) : null}
      </div>
    </form>
  )
}
