import re
from functools import lru_cache

import httpx
from pydantic import BaseModel

from app.core.config import settings
from app.core.prompts import SYSTEM_PROMPT, VERIFY_PROMPT, user_prompt, verify_prompt
from app.ingestion.chunker import Chunk
from app.ingestion.loader import HEBREW_WORD, LATIN_WORD, detect_language
from app.retrieval.vector_store import VectorStore
from app.schemas.ask import AskResponse, Source

LANGUAGE_NAME = {"en": "English", "he": "Hebrew"}
NOT_FOUND = {
    "en": "The documents don't contain this information.",
    "he": "המידע הזה לא מופיע במסמכים.",
}
MAX_SOURCES = 5
NUMBER = re.compile(r"\d+(?:[.:]\d+)*")


class LLMUnavailable(RuntimeError):
    """Ollama is down, the model is missing, it timed out, or it replied with invalid JSON."""


class LLMReply(BaseModel):
    # Field order is the order the model writes them (Ollama follows the schema): the answer and its
    # citations come first, so "answerable" is judged after the model has seen what it wrote.
    answer: str
    used: list[int]
    answerable: bool


class Verdict(BaseModel):
    # The model writes both sides before it judges: same ordering trick as LLMReply. Naming only the
    # passage was not enough (p11 "30 ₪ per day" was still judged to answer "how much to buy").
    question_asks: str
    passage_is_about: str
    supported: bool


def ask_ollama(question: str, language: str, passages: list[tuple[str, str]]) -> LLMReply:
    return _chat(SYSTEM_PROMPT, user_prompt(question, language, passages), LLMReply)


def verify_evidence(question: str, passages: list[tuple[str, str]]) -> bool:
    """Second, narrow call: do the cited passages answer this exact question?

    The answer call does several jobs at once and a 4B model skips the relevance judgement once it
    has a matching item and figure (p11: a rental price given for "how much to buy"). A separate
    yes/no question about only the cited passages is a smaller task it gets right more often.
    """
    return _chat(VERIFY_PROMPT, verify_prompt(question, passages), Verdict).supported


def _chat(system: str, user: str, schema: type[BaseModel]):
    try:
        response = httpx.post(
            f"{settings.ollama_host}/api/chat",
            json={
                "model": settings.ollama_model,
                "messages": [
                    {"role": "system", "content": system},
                    {"role": "user", "content": user},
                ],
                "format": schema.model_json_schema(),  # Ollama constrains the output to this schema
                "stream": False,
                "think": False,  # Qwen3 would otherwise reason at length first: slow on CPU, no gain here
                "options": {"temperature": 0},
            },
            timeout=settings.ollama_timeout,
        )
    except httpx.HTTPError as e:
        raise LLMUnavailable(f"Cannot reach Ollama at {settings.ollama_host} ({e}). Is it running?") from e
    if response.status_code != 200:
        # e.g. 404 "model not found": run `ollama pull <model>`
        raise LLMUnavailable(f"Ollama error {response.status_code}: {response.text[:300]}")
    try:
        return schema.model_validate_json(response.json()["message"]["content"])
    except (KeyError, ValueError) as e:  # ValueError covers JSON and pydantic validation errors
        raise LLMUnavailable(f"Ollama returned an invalid reply ({e})") from e


def numbers_are_grounded(answer: str, chunks: list[Chunk]) -> bool:
    """Every number in the answer must appear in the passages it cites.

    Small local models sometimes invent a plausible price or day count. A number that is in
    none of the cited passages is treated as a guess, and the service abstains instead.
    ponytail: exact token match, so a correct conversion ("1 PM" for "13:00") or arithmetic
    (60 + 25) also abstains. Conservative on purpose: abstaining costs less than a wrong price.
    """
    found = {n for c in chunks for n in NUMBER.findall(_plain(c.text))}
    return all(n in found for n in NUMBER.findall(_plain(answer)))


def answer_in_language(answer: str, language: str) -> bool:
    """A bare figure ("30 ₪", "09:00–19:00") has no words, so it fits either language.
    detect_language() alone would call it English (0 Hebrew words is not more than 0 Latin)."""
    if not (HEBREW_WORD.search(answer) or LATIN_WORD.search(answer)):
        return True
    return detect_language(answer) == language


def _plain(text: str) -> str:
    return re.sub(r"(?<=\d),(?=\d)", "", text)  # "6,000" -> "6000"


class QAService:
    def __init__(self, store: VectorStore, llm=ask_ollama, verify=verify_evidence):
        self.store = store
        self.llm = llm
        self.verify = verify

    def ask(self, question: str) -> AskResponse:
        language = detect_language(question)
        hits = self.store.search(question, settings.top_k_per_language)

        # Off-topic floor: nothing in the documents is even close, so don't spend an LLM call.
        if not hits or hits[0][1] < settings.similarity_threshold:
            return self._abstain(language)

        reply = self.llm(question, LANGUAGE_NAME[language], [(c.document, c.text) for c, _ in hits])
        if not reply.answerable or not reply.answer.strip():
            return self._abstain(language)

        # Keep only real passage numbers, once each, in retrieval order (best first).
        used = sorted({i for i in reply.used if 1 <= i <= len(hits)})
        if not used:
            return self._abstain(language)  # an answer that cites no passage is not grounded
        chunks = [hits[i - 1][0] for i in used]
        if not answer_in_language(reply.answer, language):
            # The contract requires the question's language. A wrong-language answer is a model
            # failure, not "not in the documents", so it is a 503 rather than an abstention.
            raise LLMUnavailable(f"Model answered in the wrong language (expected {LANGUAGE_NAME[language]})")
        if not numbers_are_grounded(reply.answer, chunks):
            return self._abstain(language)
        # Last, because it costs a second LLM call: only answers that passed every cheap check pay it.
        if not self.verify(question, [(c.document, c.text) for c in chunks]):
            return self._abstain(language)

        return AskResponse(
            answer=reply.answer.strip(),
            answerable=True,
            sources=[Source(document=c.document, passage=c.text) for c in chunks[:MAX_SOURCES]],
        )

    @staticmethod
    def _abstain(language: str) -> AskResponse:
        return AskResponse(answer=NOT_FOUND[language], answerable=False, sources=[])


@lru_cache(maxsize=1)
def get_qa_service() -> QAService:
    """One service per process: loads the index once (raises IndexNotReady if it is missing)."""
    return QAService(VectorStore(settings.storage_dir, settings.embedding_model))
