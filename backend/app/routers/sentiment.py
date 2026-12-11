from typing import Annotated

from fastapi import APIRouter, Depends

from backend.app.dependencies import Runtime, get_runtime
from backend.app.errors import APIProblem
from backend.app.schemas import AnalysisRequest, AnalysisResponse, ErrorResponse
from src.errors import ModelError, ValidationError

router = APIRouter(prefix="/api/v1/sentiment", tags=["sentiment"])


@router.post(
    "/analyze",
    response_model=AnalysisResponse,
    responses={404: {"model": ErrorResponse}, 503: {"model": ErrorResponse}},
)
def analyze(body: AnalysisRequest, runtime: Annotated[Runtime, Depends(get_runtime)]):
    batch = runtime.collections.get(body.collection_id)
    reviewed = {(item.platform, item.reaction_id) for item in body.reviewed_reactions}
    try:
        result = runtime.sentiment.analyze(batch, reviewed)
    except ValidationError as error:
        raise APIProblem(
            422, "invalid_review_selection", "The selected reactions do not belong to this collection."
        ) from error
    except ModelError as error:
        raise APIProblem(
            503,
            "model_unavailable",
            "The existing sentiment model is unavailable. Check its trusted artifacts and pinned runtime; no predictions were returned.",
        ) from error
    return {"collection_id": body.collection_id, **result}
