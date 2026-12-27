import logging
import time
import uuid

from fastapi import APIRouter, HTTPException, Request

from litert_llm_service.models.schemas import (
    ChatCompletionRequest,
    ChatCompletionResponse,
    ChatMessage,
    Choice,
    Usage,
)
from litert_llm_service.services.llm_service import LLMService

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/v1", tags=["chat"])


def _get_service(request: Request) -> LLMService:
    service = request.app.state.services
    if service is None:
        raise HTTPException(status_code=503, detail="model is not loaded")
    return service


@router.post("/chat/completions", response_model=ChatCompletionResponse)
async def chat_completion(
    payload: ChatCompletionRequest, request: Request
) -> ChatCompletionResponse:
    settings = request.app.state.settings
    service = _get_service(request)

    max_tokens = payload.max_tokens or settings.max_new_tokens
    messages = [
        {"role": message.role, "content": message.content}
        for message in payload.messages
    ]

    try:
        prompt_tokens = service.count_tokens(
            "\n".join(message["content"] for message in messages)
        )
        text = service.generate(messages, max_new_tokens=max_tokens)
        completion_tokens = service.count_tokens(text)
    except Exception:
        logger.exception("chat generation failed")
        raise HTTPException(status_code=500, detail="internal generation error")

    finish_reason: str = (
        "length" if completion_tokens >= max_tokens else "stop"
    )
    return ChatCompletionResponse(
        id=f"chatcmpl-{uuid.uuid4().hex[:12]}",
        created=int(time.time()),
        model=payload.model,
        choices=[
            Choice(
                index=0,
                message=ChatMessage(role="assistant", content=text),
                finish_reason=finish_reason,
            )
        ],
        usage=Usage(
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            total_tokens=prompt_tokens + completion_tokens,
        ),
    )