# 004-hybrid: tasks

**Status:** Approved 2026-12-23
**Plan:** `plan.md`

Build in order, and stop after each task for the user. Tests are in `tests/search/` and `tests/eval/`. They use the real Qdrant Edge engine in a temporary folder with made-up data, no keys and the network blocked. After every task, the full `uv run pytest` suite must also pass.

- [ ] **T1. Index and search**
  - **Do:** add `qdrant-edge-py` and ignore `data/qdrant/`. Write `hybrid.py`: build one index for each set from the saved vectors, check it against the chunk files, make the two lists, and merge them. Write `docs/decisions/003-qdrant-edge.md`.
  - **Covers:** R1, R2, R3, R4, R6, R7, R8, R14, R15
  - **Test:** each index holds exactly its set's chunk IDs, and the stored details equal the chunk file. No result comes from the other set, and adding chunks to one set doesn't change the other's results. A word found only in a title finds its chunk. "password" finds "passwords", and a question made only of stopwords finds nothing by keyword. A chunk found only by keywords reaches the merged list, and so does one found only by vectors. A small example worked out by hand gives the exact merged scores and order. Vector-only search gives the same top 10 as the exact calculation for 150 made-up questions. Equal scores follow the tie rule, and three separate builds give the same order for all 150. A missing, extra or changed chunk is named, and so are a missing index and one that can't be read. Text with no saved vector stops with a message.

- [ ] **T2. The real index, checked without scoring (riskiest)**
  - **Do:** write `build_hybrid.py` and run it on both sets. It shows no scores.
  - **Covers:** R1, R2, R5, R7, R8
  - **Test:** the index holds 406 and 766 chunks, all equal to the chunk files. Vector-only top 5 matches the exact calculation for all 150 questions, or each difference is listed and we stop. The hybrid top 10 for all 150 questions is identical when run twice, after closing and reopening the index, and after deleting and rebuilding it. It runs with no key and the network off. The peak memory of a separate program that only opens the Set 1 index and searches it is printed.

- [ ] **T3. Add both searches to the eval script**
  - **Do:** add `qdrant-vector` and `hybrid` to `run.py`, and the database details and search name to `results.py`. Test only with made-up data. No real scores are produced.
  - **Covers:** R3, R6, R12, R13, R14, R15
  - **Test:** both searches run from start to finish on made-up data and save a valid file. The settings equal the plan's table. The file records the Qdrant Edge version and contains no chunk text. An index that is missing, or has a missing or changed chunk, stops the run and saves nothing. If a chunk or question has no saved vector, the run stops and doesn't call OpenAI. The baseline search still works as before.

- [ ] **T4. Before and after comparison**
  - **Do:** write `compare.py` with the sign test and the verdict. Add the compare command to `/run-eval`.
  - **Covers:** R9, R10, R11
  - **Test:** 5-0 and 7-1 give "no clear difference", 6-0 and 8-1 give "clearly better", and 0-6 gives "clearly worse". A hand-worked example gives the right counts and lists every moved question with both positions, including one that drops out of the top 10. Gains and losses in "all sections found" and "older version above" are listed. Files with a different question, chunk or vector checksum are refused, and so is a changed `score.py`. Comparing the saved "before" file with itself gives no moves and "no clear difference".

- [ ] **T5. The "after" runs**
  - **Do:** the user commits T1-T4. Follow `/run-eval`: run `qdrant-vector` first and compare it with the baseline. Only if its scores match, run `hybrid`, then once more to check that it repeats. Save the comparison, and check by hand every question that moved, up to 10.
  - **Covers:** R7, R8, R9, R11, R12, R13
  - **Test:** all files record a commit and no uncommitted changes. The control's Recall@5 and MRR equal the baseline's for each set and part. Both hybrid runs have identical question lines. The settings equal the plan's. The counts in the comparison match a separate recalculation. The hand-checked questions are scored correctly.

- [ ] **T6. Choose the search for 005**
  - **Do:** show the user the comparison and the verdict. Write `docs/decisions/004-search-for-answers.md` with the options, evidence and the user's decision. If the decision changes the locked plan, update `projectstackandspecs.md`. Update `CLAUDE.md`.
  - **Covers:** R16
  - **Test:** every number in the decision record matches a saved file. It gives the options, both results, the verdict and the user's decision. The user has reviewed the results, whatever they are.
