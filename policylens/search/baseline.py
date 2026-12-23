"""The baseline: plain vector search in Chroma, one collection for each set.

There is no keyword search, reranking, question rewriting or status filter. The
same search is also done with an exact calculation, to show that Chroma isn't
missing close chunks. See `specs/003-baseline/plan.md` for the fixed settings.
"""

from collections.abc import Callable
from pathlib import Path

import chromadb
import numpy as np
from chromadb.config import Settings
from chromadb.errors import NotFoundError
from langchain_chroma import Chroma

from policylens.search.embeddings import ROOT, text_to_embed

INDEX = ROOT / "data/chroma"
RESULTS_PER_QUESTION = 10
# How many chunks Chroma keeps in view while it searches. Its defaults are lower
# and can miss close chunks. Above the number of chunks, nothing is skipped.
SEARCH_WIDTH = 1_000
SPARE_RESULTS = 10  # fetched so that ties at the cut-off are settled by the same rule
SCORE_DECIMALS = 5  # Chroma's scores are off by about 0.000002, so more digits would be noise

Result = tuple[str, float]  # chunk ID and score. A higher score is closer


def ranked(results: list[Result], k: int) -> list[Result]:
    """Best first. Equal scores go in chunk ID order, so every run gives the same list."""
    rounded = [(chunk_id, round(float(score), SCORE_DECIMALS)) for chunk_id, score in results]
    return sorted(rounded, key=lambda result: (-result[1], result[0]))[:k]


def unit(vectors: np.ndarray) -> np.ndarray:
    """Scaled to length 1, so that multiplying two of them gives cosine similarity."""
    vectors = np.asarray(vectors, dtype=np.float64)
    return vectors / np.linalg.norm(vectors, axis=-1, keepdims=True)


class BaselineSearch:
    """Builds the index from saved vectors, then searches it.

    `vector_of` gives the saved vector for a text: `SavedVectors.vector`.
    """

    def __init__(
        self,
        chunks_by_set: dict[int, list[dict]],
        vector_of: Callable[[str], np.ndarray],
        path: Path = INDEX,
    ):
        self.vector_of = vector_of
        self._ids: dict[int, list[str]] = {}
        self._vectors: dict[int, np.ndarray] = {}
        self._stores: dict[int, Chroma] = {}
        path.mkdir(parents=True, exist_ok=True)
        self.client = chromadb.PersistentClient(str(path), settings=Settings(anonymized_telemetry=False))
        for number, chunks in chunks_by_set.items():
            self._build(number, chunks)

    def _build(self, number: int, chunks: list[dict]) -> None:
        """Replace the set's collection. An old index is never reused."""
        if len(chunks) >= SEARCH_WIDTH:
            raise ValueError(f"Set {number} has {len(chunks)} chunks, so SEARCH_WIDTH must be raised above that")
        name = f"set{number}"
        try:
            self.client.delete_collection(name)
        except NotFoundError:
            pass
        collection = self.client.create_collection(
            name,
            embedding_function=None,
            configuration={
                "hnsw": {"space": "cosine", "ef_search": SEARCH_WIDTH, "ef_construction": SEARCH_WIDTH}
            },
        )
        ids = [chunk["chunk_id"] for chunk in chunks]
        vectors = np.stack([self.vector_of(text_to_embed(chunk)) for chunk in chunks])
        # Loaded directly, not through LangChain, which would embed the stored text.
        # We embed title + heading + text, but store the chunk's text unchanged.
        collection.add(
            ids=ids,
            embeddings=vectors,
            documents=[chunk["text"] for chunk in chunks],
            metadatas=[{key: value for key, value in chunk.items() if key != "text"} for chunk in chunks],
        )
        self._ids[number] = ids
        self._vectors[number] = unit(vectors)
        self._stores[number] = Chroma(client=self.client, collection_name=name, create_collection_if_not_exists=False)

    def search(self, set_number: int, question: str, k: int = RESULTS_PER_QUESTION) -> list[Result]:
        """The closest chunks in one set, according to Chroma."""
        found = self._stores[set_number].similarity_search_by_vector_with_relevance_scores(
            self.vector_of(question).tolist(), k=min(k + SPARE_RESULTS, len(self._ids[set_number]))
        )
        # Despite its name, this method returns distances, where lower is closer.
        return ranked([(document.id, 1 - distance) for document, distance in found], k)

    def exact_search(self, set_number: int, question: str, k: int = RESULTS_PER_QUESTION) -> list[Result]:
        """The same search, comparing the question with every chunk."""
        scores = self._vectors[set_number] @ unit(self.vector_of(question))
        return ranked(list(zip(self._ids[set_number], scores, strict=True)), k)
