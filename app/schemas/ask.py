from typing import Annotated

from pydantic import BaseModel, Field, StringConstraints

# Field names below are the graders' fixed contract: do not rename or add fields.


class AskRequest(BaseModel):
    # Stripped first, so a whitespace-only question fails min_length and FastAPI returns 422.
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=1000)]


class Source(BaseModel):
    document: str  # file name, e.g. en_02_shipping_policy.md
    passage: str  # chunk text


class AskResponse(BaseModel):
    answer: str
    answerable: bool
    sources: list[Source] = Field(default_factory=list, max_length=5)  # best first
