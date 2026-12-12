"""/ask contract tests. The LLM, the evidence check and the index are fakes: no Ollama needed."""
import pytest
from fastapi.testclient import TestClient

from app.core.config import settings
from app.ingestion.chunker import Chunk
from app.main import app
from app.services.qa_service import LLMReply, LLMUnavailable, QAService, get_qa_service

# No `with TestClient(...)`: the lifespan (real index + Ollama check) does not run.
client = TestClient(app)

HITS = [(Chunk(f"c{i}", f"en_0{i}.md", "en", "Doc", f"Passage {i}: shipping takes 3 days."), 0.9 - i / 100) for i in range(8)]


class FakeStore:
    def search(self, question, k):
        return HITS


def llm_says(answer, answerable=True, used: "list[int] | range" = range(1, 9)):
    return lambda question, language, passages: LLMReply(answer=answer, used=list(used), answerable=answerable)


def use_service(llm, verify=lambda question, passages: True):
    app.dependency_overrides[get_qa_service] = lambda: QAService(FakeStore(), llm, verify)


@pytest.fixture(autouse=True)
def reset_overrides():
    yield
    app.dependency_overrides.clear()


def ask(question):
    return client.post("/ask", json={"question": question})


def test_blank_question_is_rejected():
    for body in ({"question": ""}, {"question": "   "}, {}):
        assert client.post("/ask", json=body).status_code == 422


def test_answer_has_exact_fields_and_at_most_5_sources():
    use_service(llm_says("Shipping takes 3 days."))  # cites all 8 passages
    body = ask("How long does shipping take?").json()
    assert set(body) == {"answer", "answerable", "sources"}
    assert body["answerable"] is True and isinstance(body["answer"], str)
    assert len(body["sources"]) == 5
    assert all(set(s) == {"document", "passage"} for s in body["sources"])
    assert body["sources"][0]["document"] == "en_00.md"  # best first


def test_abstention_has_no_sources():
    use_service(llm_says("", answerable=False, used=[]))
    body = ask("Do you sell bicycles?").json()
    assert body["answerable"] is False and body["sources"] == [] and body["answer"]


def test_score_below_floor_never_calls_llm(monkeypatch):
    def llm_must_not_run(*args):
        raise AssertionError("LLM called below the similarity floor")

    monkeypatch.setattr(settings, "similarity_threshold", 0.99)
    use_service(llm_must_not_run)
    assert ask("What is the capital of France?").json()["answerable"] is False


def test_llm_failure_is_503():
    def llm_down(*args):
        raise LLMUnavailable("Cannot reach Ollama")

    use_service(llm_down)
    response = ask("How long does shipping take?")
    assert response.status_code == 503 and "Ollama" in response.json()["detail"]


def test_hebrew_question_gets_hebrew_answer_and_abstention():
    use_service(llm_says("המשלוח לוקח 3 ימים."))
    assert ask("כמה זמן לוקח המשלוח?").json()["answer"] == "המשלוח לוקח 3 ימים."

    use_service(llm_says("", answerable=False, used=[]))
    assert ask("האם אתם מוכרים אופניים?").json()["answer"] == "המידע הזה לא מופיע במסמכים."
