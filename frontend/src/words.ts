/** Texts the page always shows, and the rule for a question's length. */

/** The same words the API sends with each answer. The page needs them before there is one. */
export const LABEL = "Synthetic policies for a fictional company. Not real HR, legal or security advice."

export const EXAMPLES = [
  "How fast must I report a lost laptop?",
  "Can I use a USB stick?",
  "When do shift workers call in sick?",
  "How do I raise a grievance?",
]

export const MOST_CHARACTERS = 500

/** What the backend trims from both ends. JavaScript's own `trim` removes slightly different characters. */
const SPACE = "[\\t-\\r\\x1c-\\x20\\x85\\xa0\\u1680\\u2000-\\u200a\\u2028\\u2029\\u202f\\u205f\\u3000]+"
const ENDS = new RegExp(`^${SPACE}|${SPACE}$`, "g")

/** How long the backend finds a question. An emoji can be one character here and two in JavaScript. */
export const lengthOf = (question: string) => [...question.replace(ENDS, "")].length

type Named = { title: string; section: string }

/** "Expenses and Travel Policy, section 6" or "Remote Work Policy, Appendix A". */
export const policyAndSection = ({ title, section }: Named) => `${title}, ${/^\d/.test(section) ? `section ${section}` : section}`

/** Shorter, for a citation: "Expenses and Travel, section 6". */
export const nameOf = ({ title, section }: Named) => policyAndSection({ title: title.replace(/ Policy$/, ""), section })

/** "Page 2", or "Pages 2 to 3". */
export const pagesOf = ({ first_page, last_page }: { first_page: number; last_page: number }) =>
  first_page === last_page ? `Page ${first_page}` : `Pages ${first_page} to ${last_page}`

const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]

/** "2026-01-01" as "1 Jan 2026". Anything else, such as "unknown", stays as it is. */
export function dateOf(date: string): string {
  const [, year, month, day] = /^(\d{4})-(\d\d)-(\d\d)$/.exec(date) ?? []
  const name = MONTHS[Number(month) - 1]
  return name ? `${Number(day)} ${name} ${year}` : date
}

/** What a screen reader says when an answer starts and ends. */
export const STARTED = "Looking for an answer."
export const finishedText = (points: number, message: string | null) =>
  [points && `Answer ready, with ${points} ${points === 1 ? "point" : "points"}.`, message].filter(Boolean).join(" ")
