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
            self.chunks = [Chunk(**c) for c in meta["chunks"]]
        except (OSError, ValueError, KeyError, TypeError) as e:  # TypeError: chunks.json from an older Chunk
            raise IndexNotReady(f"No usable index in {storage_dir} ({e}). {REBUILD}") from e

        # Vectors from a different model live in a different space: comparing them gives
        # confident but meaningless sources, so refuse instead.
        if meta.get("embedding_model") != model_name:
            raise IndexNotReady(
                f"Index was built with {meta.get('embedding_model')!r}, but EMBEDDING_MODEL is {model_name!r}. {REBUILD}"
            )
        if len(self.vectors) != len(self.chunks):
            raise IndexNotReady(f"vectors.npy and chunks.json do not match. {REBUILD}")

        self.model_name = model_name
        self.by_language = {
            lang: np.array([i for i, c in enumerate(self.chunks) if c.language == lang])
            for lang in sorted({c.language for c in self.chunks})
        }

    def search(self, question: str, k_per_language: int) -> list[tuple[Chunk, float]]:
        """The top k chunks from EACH language, merged and sorted best first, with cosine scores.

        Why per language: a single ranking is language-biased. An English question about a fact
        that only exists in Hebrew (e.g. the zipper repair price) gets outranked by loosely related
        English chunks. Taking the best k from each language guarantees the Hebrew answer reaches
        the LLM. Measured on 14 questions: 14/14 answer facts in the candidates, vs 10/14 globally.
        """
        query = embed([question], "query", self.model_name)[0]
        scores = self.vectors @ query
        picked = [i for idx in self.by_language.values() for i in idx[np.argsort(-scores[idx])[:k_per_language]]]
        picked.sort(key=lambda i: -scores[i])
        return [(self.chunks[i], float(scores[i])) for i in picked]
