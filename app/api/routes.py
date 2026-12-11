from fastapi import APIRouter, HTTPException

from app.schemas.ask import AskRequest, AskResponse

router = APIRouter()


@router.post("/ask", response_model=AskResponse)
def ask(request: AskRequest) -> AskResponse:
    # Sync def on purpose: retrieval and the Ollama call block, so FastAPI runs this in its threadpool.
    raise HTTPException(status_code=503, detail="Answer service not implemented yet")
