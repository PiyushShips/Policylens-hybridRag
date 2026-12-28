/** The states of one visit, from a question to its answer or error. */

import type { Answer, ClaimEvent, Problem, VisitEvent } from "./api.ts"

export type Visit =
  | { step: "idle" }
  | { step: "working"; question: string; claims: ClaimEvent[] }
  | { step: "finished"; question: string; answer: Answer }
  | { step: "failed"; question: string; problem: Problem }

export type Change = { type: "asked"; question: string } | VisitEvent

export const IDLE: Visit = { step: "idle" }

/** What the page shows next. Claims from an answer that failed are never kept. */
export function next(visit: Visit, change: Change): Visit {
  if (change.type === "asked") {
    return visit.step === "working" ? visit : { step: "working", question: change.question, claims: [] }
  }
  if (visit.step !== "working") return visit
  const { question, claims } = visit
  switch (change.type) {
    case "claim":
      return { ...visit, claims: [...claims, change.claim] }
    case "discard":
      return { ...visit, claims: [] }
    case "answer":
      return { step: "finished", question, answer: change.answer }
    case "failed":
      return { step: "failed", question, problem: change.problem }
  }
}
