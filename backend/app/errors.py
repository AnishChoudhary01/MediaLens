"""Safe error envelopes; never serialize request bodies or upstream exception strings."""

from fastapi import Request
from fastapi.responses import JSONResponse


class APIProblem(Exception):
    def __init__(self, status, code, message):
        self.status, self.code, self.message = status, code, message
        super().__init__(message)


def error_response(request: Request, status, code, message, details=None, headers=None):
    return JSONResponse(
        status_code=status,
        content={
            "error": {
                "code": code,
                "message": message,
                "details": details or [],
                "request_id": getattr(request.state, "request_id", None),
            }
        },
        headers=headers,
    )
