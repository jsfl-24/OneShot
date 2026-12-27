import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from litert_llm_service import __version__
from litert_llm_service.api import routes_chat, routes_health
from litert_llm_service.core.config import Settings, get_settings
from litert_llm_service.core.logging import configure_logging
from litert_llm_service.services.litert_engine import LiteRTEngine
from litert_llm_service.services.llm_service import LLMService

logger = logging.getLogger(__name__)


def _build_services(settings: Settings) -> LLMService:
    logger.info("Loading LLM model from %s", settings.model_path)
    engine = LiteRTEngine(
        settings.model_path,
        num_threads=settings.num_threads,
        temperature=settings.temperature,
        top_k=settings.top_k,
        top_p=settings.top_p,
    )
    service = LLMService(
        engine,
        max_new_tokens=settings.max_new_tokens,
        temperature=settings.temperature,
        top_k=settings.top_k,
        top_p=settings.top_p,
    )
    logger.info("Model loaded successfully")
    return service


def create_app(settings: Settings | None = None) -> FastAPI:
    configure_logging()
    settings = settings or get_settings()

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        app.state.settings = settings
        app.state.services = None
        try:
            app.state.services = _build_services(settings)
        except Exception:
            logger.exception(
                "Failed to load model; serving /health anyway"
            )
        yield
        service = app.state.services
        if service is not None:
            try:
                service.engine.close()
            except Exception:
                logger.exception("error closing engine")
        app.state.services = None

    app = FastAPI(
        title="Gemma LLM Service (LiteRT)",
        description=(
            "Local FastAPI LLM completion service running a Gemma 4 E2B "
            "LiteRT large model through litert_lm.Engine."
        ),
        version=__version__,
        lifespan=lifespan,
    )
    app.state.settings = settings

    @app.exception_handler(RequestValidationError)
    async def validation_exception_handler(
        request: Request, exc: RequestValidationError
    ) -> JSONResponse:
        return JSONResponse(status_code=400, content={"detail": "invalid request"})

    app.include_router(routes_chat.router)
    app.include_router(routes_health.router)
    return app


app = create_app()