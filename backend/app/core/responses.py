from __future__ import annotations

from typing import Any

from fastapi import HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.encoders import jsonable_encoder
from fastapi.responses import JSONResponse


class AppError(Exception):
    """Domain error serialized into the unified API JSON envelope."""

    def __init__(
        self,
        code: str,
        message: str,
        status_code: int = status.HTTP_400_BAD_REQUEST,
        meta: dict[str, Any] | None = None,
    ) -> None:
        self.code = code
        self.message = message
        self.status_code = status_code
        self.meta = meta or {}
        super().__init__(message)


def api_success(
    data: Any = None,
    meta: dict[str, Any] | None = None,
    status_code: int = status.HTTP_200_OK,
) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content=jsonable_encoder({
            "success": True,
            "data": data,
            "meta": meta or {},
            "error": None,
        }, custom_encoder={Exception: str}),
    )


def api_error(
    code: str,
    message: str,
    status_code: int = status.HTTP_400_BAD_REQUEST,
    meta: dict[str, Any] | None = None,
) -> JSONResponse:
    return JSONResponse(
        status_code=status_code,
        content=jsonable_encoder({
            "success": False,
            "data": None,
            "meta": meta or {},
            "error": {"code": code, "message": message},
        }, custom_encoder={Exception: str}),
    )


def register_exception_handlers(app: Any) -> None:
    @app.exception_handler(AppError)
    async def handle_app_error(_request: Request, exc: AppError) -> JSONResponse:
        return api_error(
            code=exc.code,
            message=exc.message,
            status_code=exc.status_code,
            meta=exc.meta,
        )

    @app.exception_handler(HTTPException)
    async def handle_http_exception(_request: Request, exc: HTTPException) -> JSONResponse:
        detail = exc.detail
        if isinstance(detail, dict):
            code = str(detail.get("code", f"HTTP_{exc.status_code}"))
            message = str(detail.get("message", detail))
        else:
            code = f"HTTP_{exc.status_code}"
            message = str(detail)
        return api_error(code=code, message=message, status_code=exc.status_code)

    @app.exception_handler(RequestValidationError)
    async def handle_validation_error(
        _request: Request,
        exc: RequestValidationError,
    ) -> JSONResponse:
        return api_error(
            code="VALIDATION_ERROR",
            message="Request validation failed",
            status_code=getattr(status, "HTTP_422_UNPROCESSABLE_CONTENT", 422),
            meta={"details": exc.errors()},
        )
