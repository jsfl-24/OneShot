"""Expose local service diagnostics for startup and retry."""

from fastapi import APIRouter

from oneshot.schemas import DiagnosticsResponse
from oneshot.services.diagnostics import check_services

router = APIRouter(tags=["diagnostics"])


@router.get("/diagnostics", response_model=DiagnosticsResponse)
async def diagnostics() -> DiagnosticsResponse:
    return DiagnosticsResponse(services=await check_services())
