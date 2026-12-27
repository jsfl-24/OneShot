import pytest
from pydantic import ValidationError

from litert_llm_service.models.schemas import (
    ChatCompletionRequest,
    ChatCompletionResponse,
    ChatMessage,
    HealthResponse,
    ModelInfoResponse,
)


def test_chat_request_accepts_messages() -> None:
    request = ChatCompletionRequest(
        model="gemma-4-E2B-it",
        messages=[
            {"role": "system", "content": "You are helpful."},
            {"role": "user", "content": "Hello"},
        ],
        max_tokens=64,
    )
    assert request.model == "gemma-4-E2B-it"
    assert len(request.messages) == 2
    assert request.messages[0].role == "system"
    assert request.max_tokens == 64


def test_chat_request_optional_fields_default() -> None:
    request = ChatCompletionRequest(
        model="gemma-4-E2B-it",
        messages=[{"role": "user", "content": "Hi"}],
    )
    assert request.max_tokens is None
    assert request.temperature is None


def test_chat_request_rejects_invalid_role() -> None:
    with pytest.raises(ValidationError):
        ChatCompletionRequest(
            model="gemma-4-E2B-it",
            messages=[{"role": "hacker", "content": "boom"}],
        )


def test_chat_request_rejects_missing_content() -> None:
    with pytest.raises(ValidationError):
        ChatCompletionRequest(
            model="gemma-4-E2B-it",
            messages=[{"role": "user"}],
        )


def test_chat_request_rejects_empty_messages() -> None:
    with pytest.raises(ValidationError):
        ChatCompletionRequest(model="gemma-4-E2B-it", messages=[])


def test_chat_request_rejects_negative_max_tokens() -> None:
    with pytest.raises(ValidationError):
        ChatCompletionRequest(
            model="gemma-4-E2B-it",
            messages=[{"role": "user", "content": "Hi"}],
            max_tokens=-1,
        )


def test_health_and_model_info() -> None:
    assert HealthResponse().status == "ok"
    info = ModelInfoResponse(model="gemma-4-E2B-it", max_new_tokens=256)
    assert info.runtime == "litert"


def test_chat_completion_response_serializes() -> None:
    response = ChatCompletionResponse(
        id="chatcmpl-test",
        created=0,
        model="gemma-4-E2B-it",
        choices=[
            {
                "index": 0,
                "message": ChatMessage(role="assistant", content="hi"),
                "finish_reason": "stop",
            }
        ],
        usage={
            "prompt_tokens": 5,
            "completion_tokens": 3,
            "total_tokens": 8,
        },
    )
    data = response.model_dump()
    assert data["object"] == "chat.completion"
    assert data["choices"][0]["finish_reason"] == "stop"
    assert data["usage"]["total_tokens"] == 8