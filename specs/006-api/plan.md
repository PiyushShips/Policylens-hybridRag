# 006-api: plan

**Status:** Approved 2026-12-27
**Spec:** `spec.md`, approved 2026-12-27, with Change 1

## Approach

A small FastAPI app wraps the 005 pipeline. When a question arrives, the app checks the usage limits, gets a vector for the question from OpenAI, finds 8 sections in Qdrant Edge, and asks `gpt-6-luna`. As the reply comes in, our code reads it piece by piece. Each time a claim is finished, its citations are checked and it is sent to the visitor. The finished answer follows, built by the same code as in 005.

The app reads one folder, `data/app/`, which holds only Set 1. A script on the laptop makes that folder. The same folder can later be uploaded to any host.

## How a question is answered

```text
question -> limits -> question vector (paid) -> vector search -> gpt-6-luna (paid), streamed
         -> each finished claim is checked and sent -> finished answer, or an error
```

**When is a claim finished?** When the next claim starts, or when the model moves on to "missing". Until then its list of sections could still grow, so it isn't sent.

**If a claim is bad or the reply breaks off,** the app sends "discard" if any claims were shown, then tries again. There are at most 2 retries, as in 005, and none starts with less than 5 seconds left.

**The 30-second limit** covers everything after the limits check. The work runs in its own thread and passes events to the visitor's connection, so a stuck OpenAI call can't hold up the error message. The work then stops at its next step, and its cost is still counted. The same happens if the visitor leaves.

## What we tried first

These were quick, free trials on the laptop on 2026-12-27, with a fake OpenAI. They guided the design and aren't results.

- **LangChain's fixed-format mode doesn't stream here.** The way 005 calls the model (`with_structured_output`) held the whole reply until the end. Passing the same format with `bind(text=...)` gave 14 pieces, the first one straight away. The request was identical to 005's, except for `stream`.
- **Memory looks comfortable.** The web server library, LangChain, the pipeline and the Set 1 index peaked at 236 MB, without FastAPI or real calls. Most of the growth comes from checking the index at startup.
- **The tests already run without private files.** A fresh copy of the repository gave 1,947 passed and 59 skipped, each with a reason.

## Components and files

```text
policylens/api/
  settings.py     # settings read from the environment
  package.py      # makes data/app/ from the Set 1 chunks, vectors and index
  stream.py       # the streamed OpenAI call, and claims checked one by one
  vectors.py      # a live vector for each question, with its cost and retries (added in T3)
  usage.py        # usage limits, and the replaceable store for the counts
  service.py      # question in, events out: vector, search, answer, time limit
  app.py          # the web addresses, and who may call them
  __main__.py     # starts the server
scripts/api/
  memory.py       # memory test with made-up replies, free
  trial.py        # first real check of question vectors and streaming, paid
  measure.py      # the 120-question run, paid
tests/api/
.github/workflows/tests.yml
eval/results/006-api/
```

Also changed:

- `policylens/answers/settings.py`: a third wording, `API_WORDING`. The 005 and 009 wordings stay
- `policylens/answers/model.py`: the settings of the OpenAI call move into one shared function, so that 005 and the API can't drift apart. 005 behaves as before
- `pyproject.toml`: the two libraries below, and the test folder
- `.gitignore`: `data/app/`
- `CLAUDE.md`: new commands, once each has been run

**Libraries, approved by the user on 2026-12-27:**

| Library | Why |
|---|---|
| `fastapi` 0.168.5 | In the locked stack, not installed yet. Includes streaming to the browser |
| `uvicorn` 0.58.0 | The server program that runs a FastAPI app. Already installed as part of Chroma, but Chroma won't be on the server |

## Data formats

**Ask:** `POST /api/ask` with `{"question": "How many days can I carry over?"}`. The reply is a stream of server-sent events, a standard way to send a page several messages over one connection. Made-up example:

```text
event: claim
data: {"text": "You can carry over up to 5 days.", "chunk_ids": ["HR-01:5:1"],
       "citations": [{"chunk_id": "HR-01:5:1", "title": "Annual Leave Policy", "section": "5", ...}]}

event: answer
data: {"outcome": "partly answered", "claims": [...], "citations": [...],
       "missing": "Whether carried-over days can be paid out.",
       "message": "I didn't find this part: Whether carried-over days can be paid out. The policies may still have a rule about it.",
       "sections_used": ["HR-01:5:1", ...],
       "sections": [{"rank": 1, "score": 0.61234, "chunk_id": "HR-01:5:1", "title": "Annual Leave Policy",
                     "section": "5", "heading": "Carrying leave over", "first_page": 2, "last_page": 2,
                     "status": "current"}, ...],
       "usage": {...}, "label": "Synthetic policies for ...", "warning": "This answer may leave out ..."}
```

| Event | Meaning |
|---|---|
| `claim` | One checked claim, with its citations |
| `discard` | Remove the claims shown so far |
| `answer` | The finished answer. Always last when it works |
| `error` | A code, a plain message and what to do next. Always last when it fails |

`message` is empty when everything was answered.

**Source:** `GET /api/sources/{chunk_id}` returns the chunk as it is in the chunk file, or 404.

**Health:** `GET /api/health` returns `{"status": "ready"}`, or 503 with `{"status": "not ready"}`. The reason goes to the log only.

**Refused before any paid call:**

| Status | When |
|---|---|
| 422 | The question is empty or longer than 500 characters |
| 403 | The request comes from a web address that isn't approved |
| 429 | A visitor or daily limit was reached. Says which one, and when to try again |
| 503 | 3 answers are already being written, or the app isn't ready |

**Settings,** all from the environment:

| Setting | Default |
|---|---|
| `OPENAI_API_KEY` | None. Without it the app starts, but asking gives an error |
| `POLICYLENS_DATA` | `data/app` |
| `POLICYLENS_HOST`, `PORT` | `127.0.0.1`, `8000` |
| `POLICYLENS_ALLOWED_ORIGINS` | `http://localhost:5173`, where Vite runs in 007 |
| `POLICYLENS_TRUSTED_PROXIES` | `0`. How many of the host's own servers pass the request on, so a visitor can't fake their address |
| One for each limit in R12 | The values in the spec |

**`data/app/`:** `chunks.jsonl`, `vectors.npz` (Set 1 chunks only), `index/`, and `manifest.json` with the checksums. At startup the chunks and vectors are checked by checksum. The index is checked by its contents, because Qdrant Edge may rewrite its own bookkeeping files (found in T1).

**Result files:** `<date>-<commit>-memory.json`, `-trial.json` and `-laptop.json`, plus `spending.json`. Each has the details R15 asks for.

## Usage limits

- **Visitors** are told apart by network address, kept in memory only. Old entries are removed as they expire.
- **A day** runs from midnight to midnight UTC. "A minute" is the last 60 seconds.
- **Cost** works as in 005: the highest possible cost is set aside before each call and corrected afterwards. A call that doesn't report its tokens counts at its highest cost.
- **Every accepted question counts,** also when it ends in an error. A refused one doesn't.
- **The first try is paid for in advance:** when a question is accepted, the most its first try can cost is set aside in the same step, about $0.004. So a question is refused before any paid call, never halfway through its first try (added in T4).
- **The store** has a few actions: accept a question, set more cost aside, give back what wasn't spent, and free a place. The first version keeps counts in memory. 010 can add a database version without changing the rest.

## Choices and tradeoffs

| Choice | Alternatives | Why |
|---|---|---|
| Server-sent events over a normal request | WebSockets | Traffic goes one way only, and it is built into FastAPI |
| Read the unfinished reply ourselves | LangChain's fixed-format mode | That mode didn't stream in our trial |
| Send a claim when the next one starts | Send it as soon as its text ends | Its citations could still change |
| One finished answer at the end, with everything | Only the claims, with no summary | The page can replace what it showed, so both always match |
| A separate folder with only Set 1 | Point the app at `data/` | Set 2 can't be uploaded by accident |
| Counts in memory | A database now | Simplest that meets the spec. The host decides whether it's enough |
| Ordinary code in threads | Rewrite the pipeline as async | At most 3 answers at once, so a rewrite gains nothing |
| Search one question at a time | Several at once | The index isn't known to be safe with several, and a search is short |

## Risks

| Risk | How we find out early |
|---|---|
| Real OpenAI streaming behaves differently from the fake | T3 tries it on real questions before the API is built |
| A live question vector differs slightly from the saved one, so other sections are found | T3 compares the 8 sections for all 35 tuning questions |
| Streaming helps little, because the model thinks first and many answers have one claim | T3 and T8 record the time to the first claim. Reported, not hidden |
| The new "didn't find" line reads awkwardly, because 005 writes a full sentence there, such as "The sections do not specify a deadline" | Seen in saved answers. The meaning stays clear. A better fit would need new model instructions, which is out of scope |
| Memory on a Linux server differs from the Mac | Not answered here. 010 measures it |
| Several visitors share one address and hit the limit together | Accepted in the spec. The limits are settings |

## Expected cost

Estimates, not results: T3 about $0.01 and T8 about $0.03. The limit is $1 for the whole feature. Before each question, the highest possible cost of all its attempts is set aside.

## Coverage

| Requirement | Tasks |
|---|---|
| R1 memory | T1, T8 |
| R2 not tied to a host | T1, T4, T5 |
| R3 same answers, new wording | T2, T3 |
| R4 one checked claim at a time | T2, T3, T5 |
| R5 clear ending | T2, T5 |
| R6 how it was retrieved | T5 |
| R7 failures and 30 seconds | T2, T5 |
| R8 sources | T6 |
| R9 only Set 1 | T1, T6 |
| R10 health | T6 |
| R11 label and warning | T5 |
| R12 usage limits | T4, T5 |
| R13 secrets and visitors | T5 |
| R14 speed and cost | T8 |
| R15 traceable, spending stop | T1, T3, T8 |
| R16 tests offline | T1-T6, T8 |
| R17 GitHub Actions | T7 |
