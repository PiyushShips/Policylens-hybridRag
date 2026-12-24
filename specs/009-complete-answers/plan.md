# 009-complete-answers: plan

**Status:** Approved 2026-12-24
**Spec:** `spec.md`, approved 2026-12-23

## Approach

Three things change in the answer pipeline. The model gets more of the right sections, its instructions tell it to include every condition the person needs, and our code says "I didn't find this" instead of "not covered by the policy documents". Everything else from 005 stays: the reply format, the checks on citations, the spending limits and the error handling.

The scoring changes too. Each expected answer becomes a list of needed points and a list of extras. The judge says whether each needed point is stated, left out or contradicted, and code works out whether the answer is complete.

The 005 version stays in the code and is measured again on the same new questions. It remains the default until the results are in.

## How an answer is made

```text
question -> search -> sections -> gpt-6-luna -> our checks -> cited answer
              |
              two ways to find more, tried in tuning:
              A. take more sections from the same search
              B. gpt-6-luna splits the question into up to 3 searches, and the results are merged
```

**A is tried first because it is simpler.** Set 1 sections are short, with a median of 77 words, so more of them cost little. B adds a second model call, and so more cost and time. It is used only if it clearly earns its place.

**In B,** the original question is always searched too. The lists are merged by taking the best result from each in turn, without repeats, up to a fixed number of sections. If splitting fails, the app uses the original question alone. The split searches are embedded with OpenAI, as a live question would be.

**New instructions, in general terms.** They don't mention any topic from the questions:

1. Include every condition, limit, deadline, exception and next step in the sections that the person needs to act correctly.
2. If the question assumes something the sections forbid, say so.
3. Answer each part of a question that has several parts.
4. In "missing", name only the information that wasn't found. Never say that a policy, rule, limit or deadline doesn't exist, unless a section says so.

**New wording, written by code:**

| Outcome | 005 | 009 |
|---|---|---|
| Not covered | "I don't know. The policy documents I have don't cover this." | "I don't know. I didn't find an answer in the policy documents. Please check with the team responsible for this policy." |
| Partly answered | "Not covered by the policy documents: ..." | "I didn't find this part: ... The policies may still have a rule about it, so please check with the team responsible." |

## Settings

| Setting | Before (005) | May change in tuning? |
|---|---|---|
| Sections given | 8 | Yes: 8, 12 or 16 |
| Split the question | No | Yes: no or yes |
| Instructions | 005 | Yes |
| Reasoning | Medium | No |
| Model, retries, time limit, reply limit | As in 005 | No |
| Judge | - | No, fixed in T3 |

**Tuning order, at most 6 rounds:**

1. The 005 version, to see where it stands on these questions
2. New instructions and wording, 8 sections
3. The same with 16 sections
4. Splitting the question, with the better number of sections so far
5. and 6. Only if the best round misses a target. 12 sections or a fix to the instructions

**How the winner is picked, fixed now:**

1. A round is out if faithfulness or citation accuracy is below 90%, or an old rule is given as current
2. Fewest answers that wrongly say there is no rule
3. Then most questions handled: complete answers plus correct refusals
4. A round that costs over 10% more per answer must win step 2, or win step 3 by at least 2 questions
5. Then highest faithfulness, then lowest cost

## Components and files

```text
policylens/answers/
  settings.py             # adds the 009 settings. The 005 ones stay as they are
  answer.py               # wording chosen by version
  split.py                # splitting a question, and merging the search results
scripts/complete/
  questions.py            # load and check the new questions
  judge.py                # verdicts on claims and needed points, and the judge's own test
  inputs.py               # the frozen questions and saved runs, shared by the steps below
  run.py                  # answer the tuning or final questions with either version
  score.py                # the metrics, the winner rule, and before against after
  grade.py                # the grading page, and saving the user's grades
eval/complete/
  questions.jsonl         # the new questions
  old-tuning-points.jsonl # needed and extra points for the 30 answerable tuning questions from 1.1
  review.csv              # the policy sentence behind each point, and the user's review
  changelog.md            # every change after freezing
  probes.json             # made-up cases where a needed section is missing
  judge-cases.json        # 16 made-up answers with known faults
  hand-sample.json        # the 30 questions picked for grading
tests/complete/
docs/decisions/006-complete-answers.md
eval/results/009-complete-answers/
```

`scripts/answers/` isn't changed, so the 005 results can still be reproduced. Its functions are reused where they fit. `policylens.search.build` also embeds the new questions. **No new libraries.**

## Data formats

**A question,** with made-up content:

```json
{
  "id": "C1-001", "set": 1, "part": "final", "answerable": true, "version": "2.0",
  "question": "I lent my pass to a colleague and now it's gone. What do I do?",
  "needed": [
    {"text": "Report the lost pass within 1 hour", "doc_id": "XX-01", "chapter": "none", "section": "4", "paragraph": "4.1"},
    {"text": "Passes must not be lent to anyone", "doc_id": "XX-01", "chapter": "none", "section": "2", "paragraph": "2.3"}
  ],
  "extra": [{"text": "A new pass takes 2 days", "doc_id": "XX-01", "chapter": "none", "section": "4", "paragraph": "4.5"}],
  "gap": ""
}
```

The needed sections are the ones named in the needed points. An unanswerable question has no points, and `gap` says why it isn't covered.

**The judge's verdict on an answer:**

| Verdict | Used for |
|---|---|
| Each claim: supported by the sections given, and by the ones it cites | Faithfulness |
| Each citation: supports the claim | Citation accuracy |
| Each needed point: stated, left out or contradicted | Complete answers |
| Any extra contradicted | Complete answers |
| Says there is no rule when the expected answer has one | Wrongly says there is no rule |
| Gives an old rule as current | Old rule given as current |

**An answer is complete** when every needed point is stated and nothing is contradicted. Code decides this, not the judge. A wrong refusal is never complete.

## Spending

Same limits and code as 005, with a separate record: $1 a run and $3 in total.

**Estimate, not a result:** about $0.50 in total. A final run in 005 cost about $0.03 for 115 questions, and judging it about $0.04. Here there are 60 final questions, answered 4 times.

## Choices and tradeoffs

| Choice | Alternatives | Why |
|---|---|---|
| Needed points, judged one by one | One verdict for the whole answer, as in 005 | In 005 the judge gave different verdicts to nearly identical answers. Smaller questions should be steadier, and T3 tests that |
| Try more sections before splitting | Split from the start | Simpler, cheaper and faster (constitution 5) |
| Keep the 005 version runnable | Compare with the saved 005 scores | The questions and scoring differ, so only a new run is fair |
| A separate questions file | Add to test set 1.1 | 1.1 stays frozen, and every earlier result can be traced |
| Reuse the 35 old tuning questions | Use only new ones | More tuning questions without more to write. They were never final questions |
| Fixed wording for "not found" | Let the model write it | It can be tested, and is the same every time |

## Risks

| Risk | How we find out early |
|---|---|
| **Main risk: longer answers bring in unsupported claims,** so completeness goes up and faithfulness goes down | Every tuning round measures both, and a round below 90% faithfulness is out |
| The judge is no steadier than in 005 | T3 runs its test twice. The same case must get the same verdicts at least 15 times in 16 |
| Claude writes the questions and the instructions, and has seen the 005 results | The user reviews every question. Final questions are frozen before tuning starts, and the instructions name no topic |
| "Needed" is a matter of opinion | The rule in the spec (R3) is applied in batches, and the user can move any point |
| More sections confuse the model, and it uses old policies or related rules | The 12 made-up cases from 005 are run again. Old rules are checked in every round |
| Small sets: 32 and 16 answerable final questions | Counts are always shown, and "clearly better" needs the sign test |

## Coverage

| Requirement | Tasks |
|---|---|
| R1 About 80 new questions | T1, T2, T6 |
| R2 Half need two or more sections | T1, T2, T6 |
| R3 Needed and extra points | T1, T2, T6 |
| R4 Checked and reviewed | T1, T2, T6 |
| R5 Every needed section given | T5, T7, T8, T10 |
| R6 Every needed point stated | T3, T4, T8, T10 |
| R7 Never suggests there is no rule | T3, T4, T8, T10 |
| R8 005 behavior still holds | T4, T5, T8 |
| R9 Fair comparison | T7, T9, T10 |
| R10 Tuning questions only, 6 rounds | T7, T8 |
| R11 Judge tested first | T3 |
| R12 The user grades 30 | T7, T9, T10 |
| R13 Final questions twice with each version | T7, T9, T10 |
| R14 Spending limits | T3, T7 |
| R15 Protections still apply | T3, T4, T7, T9 |
