from typing import Annotated

from fastapi import APIRouter, Depends, Response

from backend.app.dependencies import Runtime, get_runtime
from backend.app.schemas import ErrorResponse, ReactionBatch, ReactionRequest

router = APIRouter(prefix="/api/v1/reactions", tags=["reactions"])


def batch_http_status(batch):
    if batch.status not in {"blocked", "failed"}:
        return 200
    codes = []
    for source in batch.sources:
        metadata = source.metadata
        codes.append(metadata.get("error"))
        codes.extend(item.get("code") for item in metadata.get("errors", []) if isinstance(item, dict))
    if any(code in {"quota_or_rate_limit", "rate_limited", "request_budget_exhausted"} for code in codes):
        return 429
    if any(code in {"credentials_or_api_access", "authentication_or_access_required"} for code in codes):
        return 503
    return 503 if batch.status == "blocked" else 502


@router.post(
    "/search",
    response_model=ReactionBatch,
    responses={
        429: {"model": ReactionBatch},
        502: {"model": ReactionBatch},
        503: {"model": ReactionBatch | ErrorResponse},
    },
)
def search(body: ReactionRequest, response: Response, runtime: Annotated[Runtime, Depends(get_runtime)]):
    profile = runtime.require_registry().require(body.event_id)
    settings = runtime.require_sources()
    limits = body.limits
    with runtime.reaction_factory(
        settings=settings,
        days=limits.days,
        videos=limits.videos_per_event,
        comments=limits.comments_per_video,
        posts=limits.posts_per_event,
    ) as service:
        batch = service.collect(profile, sources=tuple(body.sources))
    result = ReactionBatch.model_validate(batch.to_dict())
    identifier = runtime.collections.put(result.model_dump(mode="json"))
    if identifier:
        response.headers["X-Collection-ID"] = identifier
    response.status_code = batch_http_status(result)
    return result
