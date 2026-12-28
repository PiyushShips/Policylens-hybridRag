/** The backend's three addresses, and its stream (specs/006-api/plan.md). */

/** Public, and fixed when the page is built. Never put a secret in a VITE_ setting. */
const API_URL = (import.meta.env.VITE_API_URL || "http://127.0.0.1:8000").replace(/\/+$/, "")

/** The backend gives an answer or an error within 30 seconds. After this, none is coming. */
const MOST_SECONDS = 35

/** For a health check or a section. Shorter than waking up takes, so that checks left hanging don't pile up. */
const SHORT_SECONDS = 10

export type Status = "current" | "superseded"

export interface Citation {
  chunk_id: string
  doc_id: string
  title: string
  chapter: string
  section: string
  heading: string
  first_page: number
  last_page: number
  status: Status
}

export interface Claim {
  text: string
  chunk_ids: string[]
}

export interface ClaimEvent extends Claim {
  citations: Citation[]
}

export interface FoundSection extends Citation {
  rank: number
  score: number
}

export interface Answer {
  outcome: "answered" | "partly answered" | "not covered"
  claims: Claim[]
  citations: Citation[]
  missing: string | null
  message: string | null
  sections_used: string[]
  sections: FoundSection[]
  usage: {
    input_tokens: number
    output_tokens: number
    cost_usd: number
    attempts: number
    model: string
    seconds: number
  }
  label: string
  warning: string
}

export interface Source extends Citation {
  set: number
  doc_number: string
  version: string
  effective_date: string
  text: string
}

export interface Problem {
  code: string
  message: string
  /** Seconds, if waiting helps and the backend said how long. */
  retry_after?: number | null
}

export type VisitEvent =
  | { type: "claim"; claim: ClaimEvent }
  | { type: "discard" }
  | { type: "answer"; answer: Answer }
  | { type: "failed"; problem: Problem }

export const LOST: Problem = {
  code: "lost",
  message: "The connection to PolicyLens was lost, so there is no answer. Please try again.",
}
export const NO_ENDING: Problem = {
  code: "no_ending",
  message: "PolicyLens didn't finish this answer in time. Please try again.",
}
export const NO_SOURCE: Problem = {
  code: "no_source",
  message: "This section couldn't be opened. Please try again.",
}
export const UNKNOWN: Problem = {
  code: "unknown",
  message: "Something went wrong. Please try again in a minute.",
}

/** The messages in a stream. Pieces can be cut anywhere, even inside one character. */
export async function* readEvents(stream: ReadableStream<Uint8Array>): AsyncGenerator<{ name: string; data: string }> {
  const reader = stream.getReader()
  const decoder = new TextDecoder()
  let text = ""
  try {
    while (true) {
      const { done, value } = await reader.read()
      if (done) return // an unfinished message at the end is never used
      text += decoder.decode(value, { stream: true })
      const messages = text.split("\n\n")
      text = messages.pop()!
      for (const message of messages) {
        const [first = "", second = ""] = message.split("\n")
        yield { name: first.replace("event: ", ""), data: second.replace("data: ", "") }
      }
    }
  } finally {
    reader.cancel().catch(() => {}) // stops the backend if nobody is reading any more
  }
}

async function readProblem(response: Response): Promise<Problem> {
  const body = await response.json().catch(() => null)
  return typeof body?.code === "string" && typeof body?.message === "string" ? body : UNKNOWN
}

/** Ask one question. `send` gets what arrives, and always one `answer` or one `failed` at the end. */
export async function ask(question: string, send: (event: VisitEvent) => void, seconds = MOST_SECONDS): Promise<void> {
  const stop = new AbortController()
  const timer = setTimeout(() => stop.abort(), seconds * 1000)
  let last: VisitEvent = { type: "failed", problem: LOST }
  try {
    const response = await fetch(`${API_URL}/api/ask`, {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ question }),
      signal: stop.signal,
    })
    if (!response.ok || !response.body) {
      last = { type: "failed", problem: await readProblem(response) }
    } else {
      for await (const { name, data } of readEvents(response.body)) {
        const details = JSON.parse(data)
        if (name === "claim") send({ type: "claim", claim: details })
        else if (name === "discard") send({ type: "discard" })
        else if (name === "answer" || name === "error") {
          last = name === "answer" ? { type: "answer", answer: details } : { type: "failed", problem: details }
          break
        }
      }
    }
  } catch {
    last = { type: "failed", problem: stop.signal.aborted ? NO_ENDING : LOST }
  } finally {
    clearTimeout(timer)
  }
  send(last)
}

/** True only if the backend itself says "ready". */
export async function isReady(): Promise<boolean> {
  try {
    const response = await fetch(`${API_URL}/api/health`, { signal: AbortSignal.timeout(SHORT_SECONDS * 1000) })
    return response.ok && (await response.json()).status === "ready"
  } catch {
    return false
  }
}

/** The section behind a citation. Throws a Problem if it can't be fetched. */
export async function getSource(chunkId: string): Promise<Source> {
  let problem = NO_SOURCE
  try {
    const signal = AbortSignal.timeout(SHORT_SECONDS * 1000)
    const response = await fetch(`${API_URL}/api/sources/${encodeURIComponent(chunkId)}`, { signal })
    if (response.ok) return await response.json()
    problem = await readProblem(response)
  } catch {
    // Not reached, too slow or unreadable: the same message for all of them.
  }
  throw problem
}
