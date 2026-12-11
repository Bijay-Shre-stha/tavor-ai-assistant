from functools import lru_cache
from typing import Literal

import numpy as np
from sentence_transformers import SentenceTransformer


@lru_cache(maxsize=2)
def _model(name: str) -> SentenceTransformer:
    return SentenceTransformer(name, device="cpu")


def embed(texts: list[str], kind: Literal["query", "passage"], model_name: str) -> np.ndarray:
    """Normalized embeddings, so a dot product is cosine similarity.

    E5 models are trained with these prefixes: questions as "query: ...", chunks as
    "passage: ...". Leaving them out noticeably hurts retrieval.
    """
    vectors = _model(model_name).encode(
        [f"{kind}: {t}" for t in texts], normalize_embeddings=True, batch_size=32, convert_to_numpy=True
    )
    return vectors.astype(np.float32)
