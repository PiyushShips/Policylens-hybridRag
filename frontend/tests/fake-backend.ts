/**
 * A made-up backend for the page tests. Each test says beforehand what its own question gets,
 * so tests can run at the same time. `wait` holds the stream open until the test says go.
 *
 * It is started by playwright.config.ts: node tests/fake-backend.ts
 */
import { createServer, type IncomingMessage, type ServerResponse } from "node:http"
import { pathToFileURL } from "node:url"
import samples from "./samples.json" with { type: "json" }
import { BACKEND } from "./addresses.ts"

export type Step = { send: string } | { bytes: number[] } | { wait: true } | { drop: true }
export type Plan = { status?: number; body?: unknown; steps?: Step[] }

export const written = (name: string, details: unknown) => `event: ${name}\ndata: ${JSON.stringify(details)}\n\n`

export function start(port: number) {
  const plans = new Map<string, Plan>()
  const gates = new Map<string, { open: Promise<void>; go: () => void }>()
  const asked: string[] = []

  function gate(question: string) {
    let one = gates.get(question)
    if (!one) {
      let go = () => {}
      one = { open: new Promise((resolve) => (go = resolve)), go: () => go() }
      gates.set(question, one)
    }
    return one
  }

  async function handle(request: IncomingMessage, response: ServerResponse) {
    const json = (status: number, body: unknown) => {
      response.writeHead(status, { "Content-Type": "application/json" })
      response.end(JSON.stringify(body))
    }
    response.setHeader("Access-Control-Allow-Origin", request.headers.origin ?? "*")
    response.setHeader("Access-Control-Allow-Headers", "Content-Type")
    if (request.method === "OPTIONS") return void response.writeHead(200).end()

    let text = ""
    for await (const piece of request) text += piece
    const path = decodeURIComponent(new URL(request.url!, BACKEND).pathname)

    if (path === "/api/health") return json(200, samples.health.ready.body)
    if (path === `/api/sources/${samples.source.chunk_id}`) return json(200, samples.source)
    if (path.startsWith("/api/sources/")) return json(404, samples.refusals.not_found.body)
    if (path === "/test/asked") return json(200, asked)
    if (path === "/test/plan") {
      const { question, plan } = JSON.parse(text)
      plans.set(question, plan)
      return json(200, {})
    }
    if (path === "/test/go") {
      gate(JSON.parse(text).question).go()
      return json(200, {})
    }
    if (path !== "/api/ask") return json(404, {})

    const { question } = JSON.parse(text)
    asked.push(question)
    const plan = plans.get(question) ?? { steps: [{ send: written("answer", samples.answers.answered) }] }
    if (plan.status) return json(plan.status, plan.body)
    response.writeHead(200, { "Content-Type": "text/event-stream", "Cache-Control": "no-store" })
    response.flushHeaders()
    for (const step of plan.steps ?? []) {
      if ("wait" in step) await gate(question).open
      else if ("drop" in step) return void response.destroy()
      else {
        response.write("send" in step ? step.send : Buffer.from(step.bytes))
        await new Promise((resolve) => setTimeout(resolve, 15)) // so that each piece arrives by itself
      }
    }
    response.end()
  }

  const server = createServer((request, response) => {
    handle(request, response).catch((error) => {
      console.error(error)
      response.destroy()
    })
  })
  return server.listen(port, "127.0.0.1")
}

if (import.meta.url === pathToFileURL(process.argv[1] ?? "").href) start(Number(new URL(BACKEND).port))
