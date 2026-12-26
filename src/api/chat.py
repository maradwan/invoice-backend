import logging
from typing import List, Literal

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.security import OAuth2PasswordBearer
from prometheus_client import Counter
from pydantic import BaseModel, Field

from auth import auth_required
from chat.agent import answer_question

router = APIRouter()
logger = logging.getLogger(__name__)
oauth2_scheme = OAuth2PasswordBearer(tokenUrl="token")

CHAT_REQUESTS = Counter("chat_requests_total", "Chat questions", labelnames=("status",))


class Turn(BaseModel):
    role: Literal["user", "assistant"]
    content: str = Field(max_length=4000)


class ChatRequest(BaseModel):
    message: str = Field(min_length=1, max_length=2000)
    history: List[Turn] = Field(default_factory=list, max_length=10)


@router.post("/chat", tags=["Chat"])
@auth_required()
async def chat(request: Request, body: ChatRequest, token: str = Depends(oauth2_scheme)):
    user_id = request.state.claims["username"]
    try:
        result = await answer_question(user_id, body.message, [(t.role, t.content) for t in body.history])
    except Exception:
        CHAT_REQUESTS.labels(status="error").inc()
        logger.exception("Chat failed")
        raise HTTPException(status_code=502, detail="The assistant is unavailable. Please try again.")
    CHAT_REQUESTS.labels(status="success").inc()
    return result
