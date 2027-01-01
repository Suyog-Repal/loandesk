"""Every failure leaves the API in one shape: {"error": {"code", "message"}}."""

import logging

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException

log = logging.getLogger("loandesk")


class ErrorDetail(BaseModel):
    code: str
    message: str


class ErrorBody(BaseModel):
    error: ErrorDetail


class ApiError(Exception):
    def __init__(self, status: int, code: str, message: str, clear_cookie: str | None = None):
        self.status, self.code, self.message, self.clear_cookie = status, code, message, clear_cookie


def error_response(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse({"error": {"code": code, "message": message}}, status)


def where(error: BaseException) -> str:
    """Type and place only. Messages can hold document text or applicant details."""
    tb = error.__traceback__
    while tb and tb.tb_next:
        tb = tb.tb_next
    return f"{type(error).__name__} at {tb.tb_frame.f_code.co_filename}:{tb.tb_lineno}" if tb else type(error).__name__


def install(app: FastAPI) -> None:
    @app.exception_handler(ApiError)
    def api_error(_: Request, error: ApiError):
        response = error_response(error.status, error.code, error.message)
        if error.clear_cookie:
            response.delete_cookie(error.clear_cookie)
        return response

    @app.exception_handler(RequestValidationError)
    def invalid(_: Request, error: RequestValidationError):
        parts = (f"{'.'.join(str(p) for p in e['loc'][1:]) or 'request'}: {e['msg']}" for e in error.errors())
        return error_response(422, "invalid_request", "; ".join(parts))

    @app.exception_handler(HTTPException)
    def http(_: Request, error: HTTPException):
        codes = {404: "not_found", 405: "method_not_allowed", 413: "too_large"}
        return error_response(error.status_code, codes.get(error.status_code, "invalid_request"), str(error.detail))

    @app.exception_handler(Exception)
    def unexpected(_: Request, error: Exception):
        log.error("unexpected error: %s", where(error))
        return error_response(500, "internal_error", "Something went wrong. Try again.")

    @app.exception_handler(SQLAlchemyError)
    def database(_: Request, error: SQLAlchemyError):
        log.error("database error: %s", where(error))
        return error_response(503, "database_unavailable", "The database could not complete the request. Try again shortly.")
