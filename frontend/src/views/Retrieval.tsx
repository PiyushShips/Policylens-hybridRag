import { useEffect, useRef } from "react"
import type { Answer } from "../api.ts"
import { Badge } from "../parts/Badge.tsx"
import { pagesOf, policyAndSection } from "../words.ts"
import type { Sources } from "./Answer.tsx"

interface Props {
  question: string
  answer: Answer
  sources: Sources
  onBack: () => void
}

/** The sections the search found, in order. When there is little room, three columns move under the section's name. */
export function Retrieval({ question, answer, sources, onBack }: Props) {
  const title = useRef<HTMLHeadingElement>(null)
  useEffect(() => {
    scrollTo(0, 0)
    title.current?.focus()
  }, [])

  const cited = new Set(answer.citations.map((citation) => citation.chunk_id))
  const facts = [
    [answer.sections.length, answer.sections.length === 1 ? "section read" : "sections read"],
    [cited.size, cited.size === 1 ? "section cited" : "sections cited"],
    [`${answer.usage.seconds.toFixed(2)} s`, "to answer"],
  ]

  return (
    <div className="@container mx-auto w-full max-w-[912px] min-w-0 pt-8 pb-10 sm:pt-[66px]">
      <button type="button" onClick={onBack} className="py-1 text-[17px] text-link hover:underline">
        Back to answer
      </button>
      <h1
        ref={title}
        tabIndex={-1}
        className="mt-5 text-[34px] leading-[1.1] font-semibold tracking-[-0.035em] outline-none sm:text-[48px]"
      >
        How it was retrieved
      </h1>
      <p className="mt-3 text-[17px] leading-[1.4] whitespace-pre-line text-quiet wrap-anywhere sm:text-[19px]">{question}</p>

      <dl className="mt-8 grid grid-cols-3 gap-2 @min-[640px]:gap-4">
        {facts.map(([value, name]) => (
          <div key={name} className="flex flex-col-reverse justify-end rounded-[20px] bg-panel p-3.5 @min-[640px]:rounded-[28px] @min-[640px]:p-7">
            <dt className="mt-1 text-[13px] leading-[1.3] text-quiet @min-[640px]:text-[15px]">{name}</dt>
            <dd className="text-[24px] leading-[1.15] font-semibold tracking-[-0.03em] whitespace-nowrap @min-[640px]:text-[38px]">{value}</dd>
          </div>
        ))}
      </dl>

      <table className="mt-8 w-full text-left text-[15px]">
        <thead className="text-[13px] text-quiet [&_th]:pb-3 [&_th]:font-medium">
          <tr>
            <th scope="col" className="w-12 pr-2">
              Rank
            </th>
            <th scope="col">Section</th>
            <th scope="col" className="hidden pl-4 @min-[640px]:table-cell">
              Page
            </th>
            <th scope="col" className="hidden pl-4 @min-[640px]:table-cell">
              Status
            </th>
            <th scope="col" className="hidden pl-4 @min-[640px]:table-cell">
              Used
            </th>
            <th scope="col" className="pl-3 text-right">
              Match score
            </th>
          </tr>
        </thead>
        <tbody className="[&_td]:border-t [&_td]:border-line [&_td]:py-4">
          {answer.sections.map((section) => {
            const key = `found ${section.chunk_id}`
            const used = cited.has(section.chunk_id) && "Cited"
            return (
              <tr key={key}>
                <td className="text-quiet">{section.rank}</td>
                <td className="wrap-anywhere">
                  <button
                    type="button"
                    aria-haspopup="dialog"
                    aria-expanded={sources.openKey === key}
                    onClick={(event) => sources.open(key, section, event.currentTarget)}
                    className="min-h-6 text-left text-base font-semibold text-link hover:underline aria-expanded:underline"
                  >
                    {section.heading}
                  </button>
                  <div className="mt-0.5 text-sm text-quiet">{policyAndSection(section)}</div>
                  <div className="mt-2 flex flex-wrap items-center gap-x-3 gap-y-1 text-sm @min-[640px]:hidden">
                    <Badge status={section.status} />
                    <span className="text-quiet">{pagesOf(section)}</span>
                    {used && <span>{used}</span>}
                  </div>
                </td>
                <td className="hidden pl-4 whitespace-nowrap text-quiet @min-[640px]:table-cell">{pagesOf(section)}</td>
                <td className="hidden pl-4 @min-[640px]:table-cell">
                  <Badge status={section.status} />
                </td>
                <td className="hidden pl-4 @min-[640px]:table-cell">{used}</td>
                <td className="pl-3 text-right tabular-nums">{section.score.toFixed(3)}</td>
              </tr>
            )
          })}
        </tbody>
      </table>
    </div>
  )
}
