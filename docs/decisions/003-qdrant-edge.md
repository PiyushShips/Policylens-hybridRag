# 003: Qdrant Edge, inside the app

**Date:** 2026-12-23
**Feature:** 004-hybrid, T1
**Approved by the user:** 2026-12-23 (spec 004, Change 1)

## Decision

1. The final database is Qdrant Edge, which runs inside our own program. The first plan was a free Qdrant Cloud database.
2. Our code merges the vector and keyword lists, not Qdrant Edge.

## 1. Where the search runs

| Option | Card needed? | Result |
|---|---|---|
| Qdrant Edge, inside the app (chosen) | No, and no account | Still Qdrant. No server, key or suspension. In beta, and shares the backend's memory |
| Qdrant Cloud, free plan | Yes, though Qdrant says it isn't charged | Rejected by the user because of the card. Also suspended after 1 week without use |
| Weaviate Cloud, free plan | No | Changes the locked stack. Suspended after 7 days without use |
| Zilliz Cloud, free plan | Not to sign up | Changes the locked stack. Suspended after 7 days without use |
| Qdrant server on the laptop | No | Fine for testing, but the live app would still need a database |

**Evidence:** each provider's documentation, read on 2026-12-23. In a trial with 766 made-up chunks, Edge's vector search matched the exact calculation for all 150 questions, and a small program that opened the index and searched peaked at 214 MB of memory.

**Reason:** the live demo has 406 chunks, which is small enough to search inside the app. A separate database would add an account, a key and a service that goes to sleep, with nothing measured in return.

## 2. Who merges the two lists

| Option | Questions with the same order after a rebuild |
|---|---|
| Qdrant Edge's own merge | 148 of 150 |
| Our code, same formula, with a fixed tie rule (chosen) | 150 of 150, across 4 builds |

**Evidence:** trials with made-up data on 2026-12-23.

**Checked on the real index (T2):** 25 builds, compared for all 150 questions. The keyword order and the merged results were the same every time.

**Reason:** a saved score must be repeatable. Edge returns equal scores in no fixed order, and its keyword scores differ by about 0.000002 between builds. Rounding, then sorting by a fixed rule, removes both effects.

## Limits

- Qdrant Edge is in beta, so its version is pinned to 0.10.0. An upgrade needs the full tests and a new scored run.
- Only one program can have an index open at a time.
- We haven't tested memory with the whole backend, or opening an index built on a Mac on Render's Linux servers. Both are checked in 006.
