"""Small helpers shared by every search, with no database behind them."""

import numpy as np

RESULTS_PER_QUESTION = 10
SCORE_DECIMALS = 5  # vector scores are off by about 0.000002, so more digits would be noise

Result = tuple[str, float]  # chunk ID and score. A higher score is closer


def ranked(results: list[Result], k: int, decimals: int = SCORE_DECIMALS) -> list[Result]:
    """Best first. Equal scores go in chunk ID order, so every run gives the same list."""
    rounded = [(chunk_id, round(float(score), decimals)) for chunk_id, score in results]
    return sorted(rounded, key=lambda result: (-result[1], result[0]))[:k]


def unit(vectors: np.ndarray) -> np.ndarray:
    """Scaled to length 1, so that multiplying two of them gives cosine similarity."""
    vectors = np.asarray(vectors, dtype=np.float64)
    return vectors / np.linalg.norm(vectors, axis=-1, keepdims=True)
