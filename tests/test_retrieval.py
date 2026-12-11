import re
from pathlib import Path

import pytest

from app.core.config import settings
from app.ingestion.chunker import chunk_documents
from app.ingestion.indexer import build_index
from app.ingestion.loader import detect_language, load_documents
from app.retrieval.vector_store import IndexNotReady, VectorStore

DOCS = load_documents(Path("documents"))
CHUNKS = chunk_documents(DOCS)
TEXT = {d.name: d.text for d in DOCS}


def test_every_document_is_chunked_with_its_language():
    assert {c.document for c in CHUNKS} == set(TEXT)
    for c in CHUNKS:
        assert c.language == c.document[:2]  # en_/he_ prefixes agree with content detection


def test_chunk_bodies_are_verbatim_from_their_document():
    for c in CHUNKS:
        body = c.text.split("\n\n", 1)[1]
        assert body.strip() and body in TEXT[c.document], c.chunk_id


def test_every_table_stays_whole_with_its_header():
    for name, text in TEXT.items():
        tables = re.findall(r"(?:^\|.*\|[ \t]*\n?)+", text, flags=re.M)
        for table in tables:
            assert any(table.strip() in c.text for c in CHUNKS if c.document == name), (name, table[:40])


def test_exercise_disclaimer_is_not_indexed():
    assert not any("fictional" in c.text or "בדיונית" in c.text for c in CHUNKS)


def test_subsection_chunks_carry_full_heading_path():
    standard = next(c for c in CHUNKS if c.section.endswith("Standard delivery"))
    assert standard.section == "Shipping Policy > Delivery inside Israel > Standard delivery"
    assert "Costs 25 NIS." in standard.text


@pytest.mark.parametrize("text,lang", [("How much is delivery?", "en"), ("כמה עולה משלוח?", "he"), ("מה זה Ridgeline?", "he")])
def test_detect_language(text, lang):
    assert detect_language(text) == lang


# --- Retrieval (real embeddings, no LLM). The index is built into a temp folder. ---

@pytest.fixture(scope="module")
def index_dir(tmp_path_factory):
    path = tmp_path_factory.mktemp("index")
    build_index(Path("documents"), path, settings.embedding_model)
    return path


@pytest.fixture(scope="module")
def store(index_dir):
    return VectorStore(index_dir, settings.embedding_model)


# (question, document that must be a candidate, fact that must be in a candidate chunk)
CASES = [
    ("How much does standard delivery cost?", "en_02_shipping_policy.md", "25 NIS"),       # en -> en
    ("מה שעות הפתיחה של סניף באר שבע?", "he_01_branches_and_pickup.md", "19:00"),         # he -> he
    ("How much does it cost to replace a zipper?", "he_03_repair_lab.md", "90"),          # en -> he only
    ("What deposit is held on my card when I rent gear?", "he_04_gear_rental.md", "500"),  # en -> he only
    ("תוך כמה ימים אפשר להחזיר מוצר?", "en_03_returns_and_refunds.md", "14 days"),        # he -> en only
]


@pytest.mark.parametrize("question,document,fact", CASES)
def test_answer_chunk_reaches_the_candidates(store, question, document, fact):
    hits = store.search(question, settings.top_k_per_language)
    assert any(c.document == document and fact in c.text for c, _ in hits), [c.chunk_id for c, _ in hits]


def test_same_language_question_ranks_its_document_first(store):
    best, _ = store.search("How much does standard delivery cost?", settings.top_k_per_language)[0]
    assert best.document == "en_02_shipping_policy.md"


def test_candidates_cover_both_languages_best_first(store):
    hits = store.search("How much does standard delivery cost?", 4)
    assert len(hits) == 8 and {c.language for c, _ in hits} == {"en", "he"}
    scores = [s for _, s in hits]
    assert scores == sorted(scores, reverse=True)


def test_index_built_with_another_model_is_refused(index_dir):
    with pytest.raises(IndexNotReady, match="EMBEDDING_MODEL"):
        VectorStore(index_dir, "other/model")


def test_missing_index_is_refused(tmp_path):
    with pytest.raises(IndexNotReady, match="build_index"):
        VectorStore(tmp_path, settings.embedding_model)
