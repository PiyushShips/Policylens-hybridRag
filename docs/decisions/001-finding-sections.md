# 001: How sections are found

**Date:** 2026-12-21
**Feature:** 001-ingestion, T3

## Decision

1. **Set 1:** a numbered heading or an appendix starts a section.
2. **GSA PDFs with a numbered outline (9 of 10):** the outline decides the sections and chapters. Numbered headings and paragraphs that it left out are added when their number fits between the sections around them.
3. **GSA PDFs without one (Rules of Behavior 2019):** top-level numbers that continue in order start a section.

## Options considered

| Option | Result |
|---|---|
| Headings labeled by the parser | Finds only 2 of the 11 numbered sections in the 2019 document. Misses headings labeled as list items, such as Telework 4.4 |
| The outline alone | Leaves out real sections, such as Telework 10 and 11 and Grievance Procedures 12. Their text would be cited as the section before |
| The outline, with gaps filled by number (chosen) | Finds every numbered outline entry, with no gaps between neighboring sections |
| A rule for each document | Rejected. It would be fitted to these files and break on new ones |

## Reading problems fixed

These are allowed by spec decision 3. No search or answer scores were used.

- **Missing outline entries:** added when the number fits. Numbered lists are kept as text because their numbers don't fit.
- **Paragraphs between headings:** in Time and Leave, 4.1.1 and 4.1.3 are headings but 4.1.2 is a paragraph. It becomes its own section, or its text would be cited as 4.1.1.
- **A chapter with only its title in the outline:** in Time and Leave, the sections of Chapter 14 are plain paragraphs. They are found by counting 1, 2, 3, as in rule 3.
- **Two documents in one PDF:** the IT Security Policy file also holds the GSA Cybersecurity Handbook, which restarts at 1. Its title is stored as the chapter.

## Limits

- Where the paragraphs of a section are all plain text, such as 3.4.1 to 3.4.5, they stay together in 3.4. Their numbers remain in the text.
- If a numbered paragraph has no short title of its own, its heading is "unknown".
- Lists inside an appendix aren't split, because their numbers restart.
