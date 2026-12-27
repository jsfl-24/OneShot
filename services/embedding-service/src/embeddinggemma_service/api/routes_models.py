from fastapi import APIRouter, HTTPException, Request

from embeddinggemma_service.models.schemas import ModelInfoResponse

router = APIRouter(prefix="/v1", tags=["models"])


@router.get("/models", response_model=ModelInfoResponse)
async def model_info(request: Request) -> ModelInfoResponse:
    settings = request.app.state.settings
    if settings is None:
        raise HTTPException(
            status_code=503,
            detail="model is not loaded",
            headers={"X-OneShot-Model-Issue": request.app.state.model_issue or "load_failed"},
        )
    return ModelInfoResponse(
        model=settings.model_name,
        dimension=settings.embedding_dimension,
        max_sequence_length=settings.max_sequence_length,
    )
