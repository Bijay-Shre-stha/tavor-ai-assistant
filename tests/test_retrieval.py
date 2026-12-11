import re
from pathlib import Path

import pytest

from app.ingestion.chunker import chunk_documents
from app.ingestion.loader import detect_language, load_documents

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
