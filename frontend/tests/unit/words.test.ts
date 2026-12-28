import { expect, it } from "vitest"
import { LABEL, lengthOf } from "../../src/words.ts"
import lengths from "../lengths.json"
import samples from "../samples.json"

// tests/ui/test_samples.py checks both files against the real API.
it.each(lengths)("counts a question as the API does: $about", ({ text, times, characters }) => {
  expect(lengthOf(text.repeat(times))).toBe(characters)
})

it("has the API's own label", () => {
  for (const answer of Object.values(samples.answers)) expect(LABEL).toBe(answer.label)
})
