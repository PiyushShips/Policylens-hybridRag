"""Hybrid search in Qdrant Edge, which runs inside this program with no server.

Each question gets two ranked lists, one by meaning (vectors) and one by words
(BM25), and they are merged into one. The merging is done here, because Qdrant
Edge's own merge can change the order of some results after a rebuild. See
`specs/004-hybrid/plan.md` for the fixed settings.

This file must not import Chroma, which isn't installed where the live app runs.
"""

import shutil
from collections.abc import Callable
from pathlib import Path

import numpy as np
from qdrant_edge import (
    Bm25Params,
    CountRequest,
    Distance,
    EdgeConfig,
    EdgeShard,
    EdgeVectorParams,
    Language,
    Point,
    Query,
    QueryRequest,
    ScrollRequest,
    SearchParams,
    SnowballLanguage,
    SnowballParams,
    TextIndexParams,
    TextQuery,
    TextScoringParams,
    TokenizerType,
    UpdateOperation,
)

from policylens.search.embeddings import DIMENSIONS, ROOT, EmbeddingError, SavedVectors, text_to_embed
from policylens.search.ranking import RESULTS_PER_QUESTION, Result, ranked, unit

INDEX = ROOT / "data/qdrant"
LIST_SIZE = 20  # how many chunks each list gives to the merge
BM25_K, BM25_B = 1.2, 0.75
KEYWORD_DECIMALS = 4
RRF_CONSTANT = 2
MERGED_DECIMALS = 6
VECTOR = "dense"
SEARCH_TEXT = "search_text"

VectorOf = Callable[[str], np.ndarray]


class IndexProblem(Exception):
    """The index is missing, unreadable, or doesn't match the chunk files."""


def saved_only(saved: SavedVectors) -> VectorOf:
    """Look up saved vectors, and stop instead of calling OpenAI when one is missing."""

    def vector_of(text: str) -> np.ndarray:
        if text not in saved:
            raise EmbeddingError(
                f"no saved vector for the text starting {text[:40]!r}. "
                "Run `uv run --env-file .env python -m policylens.search.build` first"
            )
        return saved.vector(text)

    return vector_of


def folder(path: Path, set_number: int) -> Path:
    return path / f"set{set_number}"


def details(chunk: dict) -> dict:
    """What is stored with a chunk: every field unchanged, and the text BM25 searches."""
    return {**chunk, SEARCH_TEXT: text_to_embed(chunk)}


def build_index(chunks_by_set: dict[int, list[dict]], vector_of: VectorOf, path: Path = INDEX) -> None:
    """Replace each set's index. All vectors are found first, so a missing one changes nothing."""
    points = {
        number: [
            Point(id=position, vector={VECTOR: vector_of(text_to_embed(chunk)).tolist()}, payload=details(chunk))
            for position, chunk in enumerate(chunks)
        ]
        for number, chunks in chunks_by_set.items()
    }
    for number, own in points.items():
        place = folder(path, number)
        if place.exists():
            shutil.rmtree(place)
        place.mkdir(parents=True)
        shard = EdgeShard.create(
            str(place),
            EdgeConfig(vectors={VECTOR: EdgeVectorParams(size=DIMENSIONS, distance=Distance.Cosine)}),
        )
        try:
            shard.update(
                UpdateOperation.create_field_index(
                    SEARCH_TEXT,
                    TextIndexParams(
                        tokenizer=TokenizerType.Word,
                        lowercase=True,
                        stemmer=SnowballParams(language=SnowballLanguage.English),
                        stopwords=Language.English,
                        scoring=TextScoringParams(),
                    ),
                )
            )
            shard.update(UpdateOperation.upsert_points(own))
            shard.optimize()
            shard.flush()
        finally:
            shard.close()


def merge(vector_list: list[str], keyword_list: list[str], k: int = RESULTS_PER_QUESTION) -> list[Result]:
    """Reciprocal rank fusion: each list gives a chunk 1 / (2 + its position, counted from 0).

    Equal totals go in vector list order, then chunk ID order.
    """
    totals: dict[str, float] = {}
    for one_list in (vector_list, keyword_list):
        for position, chunk_id in enumerate(one_list):
            totals[chunk_id] = totals.get(chunk_id, 0) + 1 / (RRF_CONSTANT + position)
    places = {chunk_id: position for position, chunk_id in enumerate(vector_list)}
    merged = [(chunk_id, round(total, MERGED_DECIMALS)) for chunk_id, total in totals.items()]
    return sorted(merged, key=lambda r: (-r[1], places.get(r[0], len(places)), r[0]))[:k]


class HybridSearch:
    """Opens the index, checks it against the chunks, then searches it.

    Only one program can have an index open at a time, so close it when done, or
    use `with HybridSearch(...) as search:`.
    """

    def __init__(self, chunks_by_set: dict[int, list[dict]], vector_of: VectorOf, path: Path = INDEX):
        self.vector_of = vector_of
        self._ids = {number: [chunk["chunk_id"] for chunk in own] for number, own in chunks_by_set.items()}
        self._shards: dict[int, EdgeShard] = {}
        try:
            for number, chunks in chunks_by_set.items():
                self._shards[number] = self._open(folder(path, number), number)
                self._check(number, chunks)
        except BaseException:
            self.close()
            raise

    def __enter__(self) -> "HybridSearch":
        return self

    def __exit__(self, *_) -> None:
        self.close()

    def close(self) -> None:
        for shard in self._shards.values():
            shard.close()
        self._shards = {}

    @staticmethod
    def _open(place: Path, number: int) -> EdgeShard:
        rebuild = "Run `uv run python -m policylens.search.build_hybrid`"
        if not place.exists():
            raise IndexProblem(f"the Set {number} index is missing. {rebuild}")
        try:
            return EdgeShard.load(str(place))
        except Exception as error:  # Qdrant Edge has no error types of its own
            raise IndexProblem(
                f"the Set {number} index can't be opened. If another program is using it, close that first. "
                f"Otherwise: {rebuild} ({error})"
            ) from error

    def _check(self, number: int, chunks: list[dict]) -> None:
        """Every stored chunk must equal its line in the chunk file, in the same position."""
        shard = self._shards[number]
        records, _ = shard.scroll(ScrollRequest(limit=shard.count(CountRequest()) + 1, with_payload=True, with_vector=True))
        stored = {record.id: record for record in records}
        problems = []
        for position, chunk in enumerate(chunks):
            record = stored.pop(position, None)
            if record is None:
                problems.append(f"{chunk['chunk_id']} is missing")
            elif record.payload != details(chunk):
                problems.append(f"{chunk['chunk_id']} is different")
            elif not np.allclose(
                unit(record.vector[VECTOR]), unit(self.vector_of(text_to_embed(chunk))), atol=1e-5
            ):
                problems.append(f"{chunk['chunk_id']} has a different vector")
        problems += [f"{record.payload.get('chunk_id')} isn't in the chunk file" for record in stored.values()]
        if problems:
            raise IndexProblem(
                f"the Set {number} index doesn't match the chunk file: {'; '.join(problems[:5])}"
                f"{f' and {len(problems) - 5} more' if len(problems) > 5 else ''}. "
                "Run `uv run python -m policylens.search.build_hybrid`"
            )

    def _query(self, number: int, query, **options) -> list[Result]:
        """Every match, because Qdrant Edge gives equal scores in no fixed order. We sort, then cut."""
        ids = self._ids[number]
        found = self._shards[number].query(QueryRequest(limit=len(ids), query=query, **options))
        return [(ids[point.id], point.score) for point in found]

    def vector_search(self, set_number: int, question: str, k: int = RESULTS_PER_QUESTION) -> list[Result]:
        """By meaning only, compared with every chunk. This is the control (R7)."""
        query = Query.Nearest(self.vector_of(question).tolist(), using=VECTOR)
        return ranked(self._query(set_number, query, params=SearchParams(exact=True)), k)

    def keyword_search(self, set_number: int, question: str, k: int = RESULTS_PER_QUESTION) -> list[Result]:
        """By words only. A chunk that shares no words with the question isn't returned."""
        query = TextQuery(SEARCH_TEXT, question, scoring=Bm25Params(k=BM25_K, b=BM25_B))
        return ranked(self._query(set_number, query), k, KEYWORD_DECIMALS)

    def hybrid_search(self, set_number: int, question: str, k: int = RESULTS_PER_QUESTION) -> list[Result]:
        """Both lists, merged."""
        lists = (
            [chunk_id for chunk_id, _ in search(set_number, question, LIST_SIZE)]
            for search in (self.vector_search, self.keyword_search)
        )
        return merge(*lists, k=k)
