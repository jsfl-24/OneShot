from fastapi import APIRouter, HTTPException, Request

from litert_llm_service.models.schemas import HealthResponse, ModelInfoResponse

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
async def health() -> HealthResponse:
    return HealthResponse()


@router.get("/v1/models", response_model=ModelInfoResponse)
async def model_info(request: Request) -> ModelInfoResponse:
    if request.app.state.services is None:
        raise HTTPException(
            status_code=503,
            detail="model is not loaded",
            headers={"X-OneShot-Model-Issue": request.app.state.model_issue or "load_failed"},
        )
    settings = request.app.state.settings
    return ModelInfoResponse(
        model=settings.model_name,
        max_new_tokens=settings.max_new_tokens,
    )
