from typing import Literal

from pydantic import BaseModel, Field


class ChatMessage(BaseModel):
    role: Literal["user", "assistant", "system"]
    content: str


class ChatCompletionRequest(BaseModel):
    model: str
    messages: list[ChatMessage] = Field(
        min_length=1, description="Non-empty conversation messages."
    )
    max_tokens: int | None = Field(
        default=None, ge=1, description="Maximum tokens to generate."
    )
    temperature: float | None = Field(
        default=None, ge=0.0, description="Sampling temperature (unused; greedy)."
    )


class Usage(BaseModel):
    prompt_tokens: int
    completion_tokens: int
    total_tokens: int


class Choice(BaseModel):
    index: int = 0
    message: ChatMessage
    finish_reason: Literal["stop", "length"]


class ChatCompletionResponse(BaseModel):
    id: str
    object: Literal["chat.completion"] = "chat.completion"
    created: int
    model: str
    choices: list[Choice]
    usage: Usage


class HealthResponse(BaseModel):
    status: Literal["ok"] = "ok"


class ModelInfoResponse(BaseModel):
    model: str
    max_new_tokens: int
    runtime: Literal["litert"] = "litert"