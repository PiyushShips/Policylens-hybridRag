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
