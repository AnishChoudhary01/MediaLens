from fastapi import APIRouter, Request, Response

from backend.app.schemas import Health

router = APIRouter(tags=["health"])


@router.get("/health/live", response_model=Health)
def live():
    return Health(status="ok")


@router.get("/health/ready", response_model=Health, responses={503: {"model": Health}})
def ready(request: Request, response: Response):
    runtime = request.app.state.runtime
    checks = {
        "event_profiles": runtime.registry is not None,
        "source_configuration": runtime.source_settings is not None,
    }
    if not all(checks.values()):
        response.status_code = 503
    return Health(status="ready" if all(checks.values()) else "not_ready", checks=checks)
