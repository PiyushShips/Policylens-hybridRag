import { afterEach, describe, expect, it, vi } from "vitest"
import { LOST, NO_ENDING, NO_SOURCE, UNKNOWN, ask, getSource, isReady, readEvents, type VisitEvent } from "../../src/api.ts"
import { IDLE, next, type Visit } from "../../src/visit.ts"
import samples from "../samples.json"

const written = (name: string, details: unknown) => `event: ${name}\ndata: ${JSON.stringify(details)}\n\n`
const [first, second] = samples.claims
const WHOLE = [
  written("claim", first),
  written("discard", {}),
  written("claim", first),
  written("claim", second),
  written("answer", samples.answers.answered),
].join("")
const BYTES = new TextEncoder().encode(WHOLE)

/** A reply that arrives in these pieces, then ends, breaks or stays open. */
function streamOf(pieces: Uint8Array[], end: "close" | "break" | "stay open" = "close", signal?: AbortSignal | null) {
  return new ReadableStream<Uint8Array>({
    start(controller) {
      signal?.addEventListener("abort", () => controller.error(new DOMException("stopped", "AbortError")))
      for (const piece of pieces) controller.enqueue(piece)
      if (end === "close") controller.close()
    },
    pull(controller) {
      if (end === "break") controller.error(new TypeError("network error"))
    },
  })
}

const text = (value: string) => [new TextEncoder().encode(value)]

function reply(make: (signal?: AbortSignal | null) => Response) {
  const fetch = vi.fn(async (_url: string, options?: RequestInit) => make(options?.signal))
  vi.stubGlobal("fetch", fetch)
  return fetch
}

/** Every event, and the page's state after them. */
async function visit(seconds?: number) {
  const events: VisitEvent[] = []
  let state: Visit = next(IDLE, { type: "asked", question: "How much?" })
  await ask("How much?", (event) => (events.push(event), (state = next(state, event))), seconds)
  return { events, state }
}

afterEach(() => vi.unstubAllGlobals())

describe("reading the stream", () => {
  async function read(pieces: Uint8Array[]) {
    const events = []
    for await (const { name, data } of readEvents(streamOf(pieces))) events.push([name, JSON.parse(data)])
    return events
  }
  const EXPECTED = [
    ["claim", first],
    ["discard", {}],
    ["claim", first],
    ["claim", second],
    ["answer", samples.answers.answered],
  ]

  it("has characters of more than one byte, so that cuts can fall inside them", () => {
    expect(BYTES.length).toBeGreaterThan(WHOLE.length)
  })

  it("gives the same events wherever the reply is cut in two", async () => {
    for (let cut = 0; cut <= BYTES.length; cut++) {
      expect(await read([BYTES.slice(0, cut), BYTES.slice(cut)]), `cut at ${cut}`).toEqual(EXPECTED)
    }
  })

  it("gives the same events one byte at a time", async () => {
    expect(await read([...BYTES].map((byte) => Uint8Array.of(byte)))).toEqual(EXPECTED)
  })

  it("never uses a message that was cut off at the end", async () => {
    expect(await read(text(written("claim", first) + written("claim", second).slice(0, -1)))).toEqual([["claim", first]])
  })
})

describe("asking", () => {
  it("sends the question once, and ends with the finished answer", async () => {
    const fetch = reply(() => new Response(streamOf([BYTES])))
    const { events, state } = await visit()
    expect(fetch).toHaveBeenCalledTimes(1)
    expect(JSON.parse(fetch.mock.calls[0]![1]!.body as string)).toEqual({ question: "How much?" })
    expect(events.map((event) => event.type)).toEqual(["claim", "discard", "claim", "claim", "answer"])
    expect(state).toEqual({ step: "finished", question: "How much?", answer: samples.answers.answered })
  })

  it("removes discarded claims at once", () => {
    let state = next(IDLE, { type: "asked", question: "q" })
    state = next(state, { type: "claim", claim: first as never })
    expect(state).toMatchObject({ claims: [first] })
    expect(next(state, { type: "discard" })).toEqual({ step: "working", question: "q", claims: [] })
  })

  it.each(Object.values(samples.stream_errors))("shows the API's own error: $code", async (problem) => {
    reply(() => new Response(streamOf(text(written("claim", first) + written("discard", {}) + written("error", problem)))))
    expect((await visit()).state).toEqual({ step: "failed", question: "How much?", problem })
  })

  it.each(Object.entries(samples.refusals))("shows the API's own refusal: %s", async (_, { status, body }) => {
    reply(() => Response.json(body, { status }))
    expect((await visit()).state).toEqual({ step: "failed", question: "How much?", problem: body })
  })

  it.each([
    ["breaks off", () => new Response(streamOf(text(written("claim", first)), "break"))],
    ["ends early", () => new Response(streamOf(text(written("claim", first))))],
    ["can't be read", () => new Response(streamOf(text(written("claim", first) + "event: claim\ndata: {oops\n\n")))],
  ])("keeps no claim if the reply %s", async (_, make) => {
    reply(make)
    const { events, state } = await visit()
    expect(events.map((event) => event.type)).toEqual(["claim", "failed"])
    expect(state).toEqual({ step: "failed", question: "How much?", problem: LOST })
  })

  it("gives an error if the backend can't be reached", async () => {
    vi.stubGlobal("fetch", async () => Promise.reject(new TypeError("Failed to fetch")))
    expect((await visit()).state).toMatchObject({ step: "failed", problem: LOST })
  })

  it("gives a general error if the refusal isn't the API's own", async () => {
    reply(() => new Response("<h1>Bad gateway</h1>", { status: 502 }))
    expect((await visit()).state).toMatchObject({ step: "failed", problem: UNKNOWN })
  })

  it("stops waiting at the time limit, and keeps no claim", async () => {
    reply((signal) => new Response(streamOf(text(written("claim", first)), "stay open", signal)))
    const { events, state } = await visit(0.05)
    expect(events.map((event) => event.type)).toEqual(["claim", "failed"])
    expect(state).toMatchObject({ step: "failed", problem: NO_ENDING })
  })

  it("ignores a second question, and anything that arrives after the end", () => {
    const working = next(IDLE, { type: "asked", question: "q" })
    expect(next(working, { type: "asked", question: "another" })).toBe(working)
    const failed = next(working, { type: "failed", problem: LOST })
    expect(next(failed, { type: "claim", claim: first as never })).toBe(failed)
  })
})

describe("health and sources", () => {
  it("is ready only when the backend says so", async () => {
    reply(() => Response.json(samples.health.ready.body))
    expect(await isReady()).toBe(true)
    reply(() => Response.json(samples.health["not ready"].body, { status: 503 }))
    expect(await isReady()).toBe(false)
    reply(() => new Response("<h1>Hello</h1>"))
    expect(await isReady()).toBe(false)
    vi.stubGlobal("fetch", async () => Promise.reject(new TypeError("Failed to fetch")))
    expect(await isReady()).toBe(false)
  })

  it("fetches a section, or says why it can't", async () => {
    const fetch = reply(() => Response.json(samples.source))
    expect(await getSource("HR-90:1:1")).toEqual(samples.source)
    expect(fetch.mock.calls[0]![0]).toMatch(/\/api\/sources\/HR-90%3A1%3A1$/)
    reply(() => Response.json(samples.refusals.not_found.body, { status: 404 }))
    await expect(getSource("no")).rejects.toEqual(samples.refusals.not_found.body)
    vi.stubGlobal("fetch", async () => Promise.reject(new TypeError("Failed to fetch")))
    await expect(getSource("no")).rejects.toEqual(NO_SOURCE)
  })
})
