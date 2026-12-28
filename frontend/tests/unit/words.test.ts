import { expect, it } from "vitest"
import { LABEL, dateOf, finishedText, lengthOf, nameOf, pagesOf } from "../../src/words.ts"
import lengths from "../lengths.json"
import samples from "../samples.json"

// tests/ui/test_samples.py checks both files against the real API.
it.each(lengths)("counts a question as the API does: $about", ({ text, times, characters }) => {
  expect(lengthOf(text.repeat(times))).toBe(characters)
})

it("has the API's own label", () => {
  for (const answer of Object.values(samples.answers)) expect(LABEL).toBe(answer.label)
})

it.each([
  [{ title: "Expenses and Travel Policy", section: "6" }, "Expenses and Travel, section 6"],
  [{ title: "Expenses and Travel Policy", section: "Appendix A" }, "Expenses and Travel, Appendix A"],
  [{ title: "Code of Conduct", section: "12" }, "Code of Conduct, section 12"],
])("names a citation: %o", (citation, name) => expect(nameOf(citation)).toBe(name))

it("says how an answer ended", () => {
  expect(finishedText(1, null)).toBe("Answer ready, with 1 point.")
  expect(finishedText(2, "A part is missing.")).toBe("Answer ready, with 2 points. A part is missing.")
  expect(finishedText(0, "I don't know.")).toBe("I don't know.")
})

it("writes pages and dates", () => {
  expect(pagesOf({ first_page: 2, last_page: 2 })).toBe("Page 2")
  expect(pagesOf({ first_page: 2, last_page: 3 })).toBe("Pages 2 to 3")
  expect(dateOf("2026-01-01")).toBe("1 Jan 2026")
  expect(dateOf("2023-12-31")).toBe("31 Dec 2023")
  for (const other of ["unknown", "2026-13-01", ""]) expect(dateOf(other)).toBe(other)
})
