"""FastAPI composition root. No Streamlit or model loading is required."""

import logging
from contextlib import asynccontextmanager
from uuid import uuid4

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from starlette.exceptions import HTTPException

from backend.app.dependencies import Runtime
from backend.app.errors import APIProblem, error_response
from backend.app.profiles import ProfileRegistry
from backend.app.routers import health, news, reactions, sentiment
from backend.app.collections import CollectionStore
from backend.app.schemas import ErrorResponse
from backend.app.settings import APISettings
from src.errors import ConfigurationError, ValidationError
from src.fetch_news import fetch_top_news
from src.reactions.service import ReactionService
from src.reactions.settings import SourceSettings
from src.sentiment_analysis import SentimentAnalyzer

logger = logging.getLogger(__name__)


def create_app(
    *,
    settings=None,
    source_settings=None,
    news_fetcher=fetch_top_news,
    reaction_factory=ReactionService,
    sentiment_analyzer=None,
    collection_store=None,
):
    settings = settings if settings is not None else APISettings.from_env()

    @asynccontextmanager
    async def lifespan(app):
        try:
            registry = ProfileRegistry.load(settings.profile_path)
        except ConfigurationError:
            registry = None
            logger.error("Reviewed event configuration unavailable")
        try:
            sources = source_settings if source_settings is not None else SourceSettings.from_env()
        except (ConfigurationError, ValidationError):
            sources = None
            logger.error("Reaction configuration unavailable")
        app.state.runtime = Runtime(
            settings,
            registry,
            sources,
            news_fetcher,
            reaction_factory,
            collection_store if collection_store is not None else CollectionStore(),
            sentiment_analyzer if sentiment_analyzer is not None else SentimentAnalyzer(),
        )
        yield

    app = FastAPI(
        title="MediaLens API",
        version="0.1.0",
        lifespan=lifespan,
        responses={422: {"model": ErrorResponse}, 500: {"model": ErrorResponse}},
    )
    if settings.cors_origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=list(settings.cors_origins),
            allow_credentials=False,
            allow_methods=["GET", "POST"],
            allow_headers=["Content-Type"],
            expose_headers=["X-Collection-ID", "X-Request-ID"],
        )

    @app.middleware("http")
    async def request_identity(request: Request, call_next):
        request.state.request_id = uuid4().hex
        try:
            response = await call_next(request)
        except Exception as error:
            # Never log exception messages: upstream exceptions may contain URLs/keys.
            logger.error("Request %s failed (%s)", request.state.request_id, type(error).__name__)
            response = error_response(request, 500, "internal_error", "The request could not be completed.")
        response.headers["X-Request-ID"] = request.state.request_id
        return response

    @app.exception_handler(APIProblem)
    async def problem(request, error):
        return error_response(request, error.status, error.code, error.message)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request, error):
        # Pydantic's raw input, custom messages and context are deliberately excluded.
        details = [
            {
                "location": [part if isinstance(part, int) else "field" for part in item["loc"]],
                "code": item["type"],
                "message": "Invalid request field.",
            }
            for item in error.errors()
        ]
        return error_response(request, 422, "invalid_request", "Request validation failed.", details)

    @app.exception_handler(HTTPException)
    async def http_problem(request, error):
        return error_response(
            request, error.status_code, "http_error", "Request could not be routed.", headers=error.headers
        )

    for router in (health.router, news.router, reactions.router, sentiment.router):
        app.include_router(router)
    return app


app = create_app()
