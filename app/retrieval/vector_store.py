import json
from pathlib import Path

import numpy as np

from app.ingestion.chunker import Chunk
from app.ingestion.indexer import CHUNKS, VECTORS
from app.retrieval.embeddings import embed

REBUILD = "Run: python scripts/build_index.py"


class IndexNotReady(RuntimeError):
    pass


class VectorStore:
    """Exact search over all chunks, English and Hebrew together.

    ponytail: brute-force numpy dot product. With ~100 chunks it is instant and exact;
    switch to an ANN index (e.g. FAISS) only if the corpus grows to tens of thousands of chunks.
    """

    def __init__(self, storage_dir: Path, model_name: str):
        try:
            meta = json.loads((storage_dir / CHUNKS).read_text(encoding="utf-8"))
            self.vectors = np.load(storage_dir / VECTORS)
        except (OSError, ValueError) as e:
            raise IndexNotReady(f"No usable index in {storage_dir} ({e}). {REBUILD}") from e

        # Vectors from a different model live in a different space: comparing them gives
        # confident but meaningless sources, so refuse instead.
        if meta.get("embedding_model") != model_name:
            raise IndexNotReady(
                f"Index was built with {meta.get('embedding_model')!r}, but EMBEDDING_MODEL is {model_name!r}. {REBUILD}"
            )
        if not (len(self.vectors) == meta.get("count") == len(meta.get("chunks", []))):
            raise IndexNotReady(f"vectors.npy and chunks.json do not match. {REBUILD}")

        self.chunks = [Chunk(**c) for c in meta["chunks"]]
        self.model_name = model_name

    def search(self, question: str, k: int) -> list[tuple[Chunk, float]]:
        """Top-k chunks with cosine scores, best first. No language filter."""
        query = embed([question], "query", self.model_name)[0]
        scores = self.vectors @ query
        top = np.argsort(-scores)[:k]
        return [(self.chunks[i], float(scores[i])) for i in top]
