from typing import Annotated

from fastapi import APIRouter, Depends, Query

from backend.app.dependencies import Runtime, get_runtime
from backend.app.errors import APIProblem
from backend.app.profiles import event_id_for
from backend.app.schemas import CategoryResponse, ErrorResponse, EventList, NewsQuery, NewsResponse
from src.errors import CollectionError, ConfigurationError, ValidationError

router = APIRouter(prefix="/api/v1", tags=["news"])


@router.get("/news/categories", response_model=CategoryResponse)
def categories():
    return {"categories": ["india", "world", "business", "sports", "entertainment", "tech"]}


@router.get("/events", response_model=EventList, responses={503: {"model": ErrorResponse}})
def events(runtime: Annotated[Runtime, Depends(get_runtime)]):
    values = runtime.require_registry().summaries()
    return {"events": values, "count": len(values)}


@router.get(
    "/news",
    response_model=NewsResponse,
    responses={502: {"model": ErrorResponse}, 503: {"model": ErrorResponse}},
)
def news(query: Annotated[NewsQuery, Query()], runtime: Annotated[Runtime, Depends(get_runtime)]):
    try:
        values = runtime.news_fetcher(category=query.category, limit=query.limit)
    except ValidationError as error:
        raise APIProblem(422, "invalid_news_request", "Invalid news request.") from error
    except ConfigurationError as error:
        raise APIProblem(503, "configuration_error", "News configuration is unavailable.") from error
    except CollectionError as error:
        raise APIProblem(502, "news_upstream_error", "News collection is temporarily unavailable.") from error
    articles = []
    for value in values:
        identifier = event_id_for(value["link"])
        profile = runtime.registry.profiles.get(identifier) if runtime.registry else None
        articles.append(
            {
                "event_id": identifier,
                "title": value["title"],
                "link": value["link"],
                "profile_status": "unavailable"
                if runtime.registry is None
                else "reviewed"
                if profile
                else "required",
                "profile_version": profile.version if profile else None,
            }
        )
    return {"category": query.category, "articles": articles, "count": len(articles)}
