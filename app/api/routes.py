from fastapi import APIRouter, Depends, HTTPException

from app.schemas.ask import AskRequest, AskResponse
from app.services.qa_service import LLMUnavailable, QAService, get_qa_service

router = APIRouter()


@router.post("/ask", response_model=AskResponse)
def ask(request: AskRequest, qa: QAService = Depends(get_qa_service)) -> AskResponse:
    # Sync def on purpose: retrieval and the Ollama call block, so FastAPI runs this in its threadpool.
    try:
        return qa.ask(request.question)
    except LLMUnavailable as e:
        # A temporary LLM failure is not "not in the documents": say so instead of abstaining.
        raise HTTPException(status_code=503, detail=str(e)) from e
