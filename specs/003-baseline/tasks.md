# 003-baseline: tasks

**Status:** Approved 2026-12-23
**Plan:** `plan.md`

Build in order, and stop after each task for the user. Tests are in `tests/search/` and `tests/eval/`. They use made-up vectors and results, with no key and the network blocked. After every task, the full `uv run pytest` suite must also pass.

- [x] **T1. Saved embeddings, cost limit and key safety**
  - **Do:** add the libraries, test paths and ignored folders. Write `embeddings.py`: build the text to embed, save and reuse vectors, count tokens before calling, and call OpenAI in batches. Tests use a stand-in for OpenAI. No paid call.
  - **Covers:** R3, R18, R19
  - **Test:** the embedded text is title, heading and chunk text, without the heading line when it is "unknown". A second run makes no calls, and changing one chunk's text embeds only that chunk. If a batch fails, the earlier batches are kept. Text above 1,000,000 tokens stops before any call. A missing key gives a message that names `OPENAI_API_KEY`. A login error that contains a made-up key is replaced with a message that doesn't. `data/embeddings/` and `data/chroma/` are ignored by git.

- [x] **T2. Chroma index and search**
  - **Do:** write `baseline.py`: build one collection for each set from saved vectors, search it, and do the same search with an exact calculation.
  - **Covers:** R1, R2, R4, R5
  - **Test:** with made-up vectors for 766 chunks and 150 questions, Chroma and the exact calculation give the same top 10 for every question. Each collection holds exactly its set's chunk IDs, and the stored text and details equal the chunk file. A question in one set never returns a chunk from the other. When a current and a superseded chunk are the two closest, both are returned. Scores run from highest to lowest. Building twice leaves no duplicates.

- [x] **T3. Real embeddings, checked without scoring (riskiest)**
  - **Do:** write `build.py` and run it on both sets and all 150 questions. This is the first paid call, about half a cent (estimate). It compares Chroma with the exact calculation, and shows no scores.
  - **Covers:** R1, R3, R5, R18
  - **Test:** the index holds 406 Set 1 and 766 Set 2 chunks. Every vector has 1,536 numbers. Chroma's top 5 matches the exact calculation for all 150 questions, or each difference is listed and we stop. A second run reports 0 tokens paid for. The tokens used are printed.

- [x] **T4. Scoring**
  - **Do:** write `score.py`: hits, Recall@5, MRR, all-sections-found, the breakdowns and the superseded count.
  - **Covers:** R7, R8, R9, R10, R11
  - **Test:** made-up results for each case in R7 give the expected hit or miss, and an "unknown" section never counts. One of two sections found is a hit but not all-found, and an also-acceptable section doesn't count toward all-found. First hits at positions 1, 5, 10 and 11 give 1, 0.2, 0.1 and 0. A small hand-worked example gives the exact Recall@5 and MRR for each set and part, with no combined number. Breakdown counts add up to each total. `HR-01-OLD` above `HR-01` is counted, and a different policy's old version is not.

- [x] **T5. Run command and result file**
  - **Do:** write `inputs.py`, `results.py` and `run.py`, and extend `git_state`. Test only with a made-up search. No real scores are produced.
  - **Covers:** R4, R6, R12, R13, R14, R15, R16, R17, R19, R20
  - **Test:** a made-up search is scored from start to finish through the same code. The file has every field in the plan, 150 question lines, and scored counts of 30, 72 and 25. The settings equal the plan's table. Scores recalculated from the question lines match. A second run creates a second file and leaves the first unchanged. Marker text placed in the chunks, and a made-up key, appear nowhere in the file. A missing chunk file, mixed test set versions and a section that matches no chunk each stop with a clear message and save nothing. Running without `--reason` stops, and so does an uncommitted change in `scripts/` unless it is allowed.

- [x] **T6. `/run-eval` skill and decision record**
  - **Do:** write the skill, covering the steps before, during and after a run. Write `docs/decisions/002-baseline-search.md` on the embedded text, the Chroma search width and counting chunks instead of sections.
  - **Covers:** R21
  - **Test:** the skill says to use the same questions every time, never edit questions to raise a score, save every run and compare it with earlier ones, never tune on Set 2 or Set 1 final, and stop for the user. Every command in it matches a real one. The decision record gives the options, evidence and reason for each choice.

- [x] **T7. The "before" run**
  - **Do:** the user commits T1-T6. Then follow `/run-eval` to run the baseline, and run it once more to check that it repeats. Show the scores next to the project targets, and check 5 hits and 5 misses by hand. Update `CLAUDE.md`.
  - **Covers:** R2, R5, R6, R10, R13, R15, R16, R21
  - **Test:** the file records a commit and no uncommitted changes. Both runs give the same Recall@5 and MRR, and so does the exact calculation. No result comes from the other set. The scores match a recalculation from the question lines. The 10 hand-checked questions are scored correctly. The settings equal the plan's. The user has reviewed the results, whatever the scores are. *Result, 2026-12-23:* only one question missed, so the hand check covers that miss and 9 hits. The user accepted this and the results.
