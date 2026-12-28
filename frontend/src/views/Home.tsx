import type { ReactNode } from "react"
import { EXAMPLES } from "../words.ts"

/** On a phone the question box moves to the bottom, in easy reach. */
export function Home({ box, onExample }: { box: ReactNode; onExample: (question: string) => void }) {
  return (
    <div className="flex flex-1 flex-col sm:justify-center sm:pb-9 sm:text-center">
      <div className="mt-auto pt-10 sm:mt-0 sm:pt-0">
        <h1 className="text-[52px] leading-[1.05] font-semibold tracking-[-0.04em] max-[359px]:text-[44px] sm:text-[80px]">
          Ask the policy.
        </h1>
        <p className="mt-3 text-[19px] leading-[1.37] text-quiet sm:mt-4 sm:text-[22px]">
          Clear answers on HR and IT rules, each linked to its source.
        </p>
      </div>
      <div className="order-last mt-auto pt-8 sm:order-none sm:mx-auto sm:mt-12 sm:w-full sm:max-w-[680px] sm:pt-0 sm:text-left">
        {box}
      </div>
      <ul
        aria-label="Example questions"
        className="mt-8 divide-y divide-line border-t border-line sm:mx-auto sm:mt-0 sm:flex sm:max-w-[560px] sm:flex-wrap sm:justify-center sm:gap-2.5 sm:divide-y-0 sm:border-0"
      >
        {EXAMPLES.map((example) => (
          <li key={example}>
            <button
              onClick={() => onExample(example)}
              className="w-full py-3.5 text-left text-[17px] text-link sm:rounded-full sm:border sm:border-line sm:px-[19px] sm:py-[11px] sm:text-[15px] sm:leading-5 sm:text-ink sm:hover:bg-panel"
            >
              {example}
            </button>
          </li>
        ))}
      </ul>
    </div>
  )
}
