import pytest

from app.ingestion.chunker import Chunk
from app.services.qa_service import LLMReply, LLMUnavailable, QAService

HEBREW_Q = "כמה עולה להחליף אבזם בתרמיל?"
CHUNK = Chunk("c1", "he_03_repair_lab.md", "he", "Repair", "החלפת אבזם: 30 ₪")


class FakeStore:
    def search(self, question, k):
        return [(CHUNK, 0.9)]


def llm_says(answer):
    return lambda question, language, passages: LLMReply(answerable=True, answer=answer, used=[1])


def test_bare_figure_counts_as_any_language():
    response = QAService(FakeStore(), llm_says("30 ₪")).ask(HEBREW_Q)
    assert response.answerable and response.answer == "30 ₪"


def test_wrong_language_answer_is_503_not_a_wrong_answer():
    with pytest.raises(LLMUnavailable):
        QAService(FakeStore(), llm_says("Replacing a buckle costs 30 NIS.")).ask(HEBREW_Q)


def test_answer_citing_no_passage_abstains():
    no_cite = lambda question, language, passages: LLMReply(answer="30 ₪", used=[], answerable=True)
    response = QAService(FakeStore(), no_cite).ask(HEBREW_Q)
    assert not response.answerable and response.sources == []
