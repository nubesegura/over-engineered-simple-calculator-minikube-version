"""HTTP adapter: the route of one operation, /health and /metrics."""

import asyncio
import json
import logging
import time
import uuid
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from decimal import Decimal, InvalidOperation
from typing import Any

from prometheus_client import CONTENT_TYPE_LATEST, Counter, Histogram, generate_latest
from starlette.applications import Starlette
from starlette.concurrency import run_in_threadpool
from starlette.datastructures import MutableHeaders
from starlette.exceptions import HTTPException
from starlette.middleware import Middleware
from starlette.requests import ClientDisconnect, Request
from starlette.responses import JSONResponse, Response
from starlette.routing import Route
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from calculator.arithmetic import InvalidInputError, Operation
from calculator.database import Database

BACKEND_NAME = "minikube"
MAX_BODY_BYTES = 4096
BODY_TIMEOUT_SECONDS = 5
UNCOUNTED_PATHS = ("/health", "/metrics")

REQUESTS = Counter("calculator_requests", "API requests.", ["operation", "status"])
DURATION = Histogram(
    "calculator_request_duration_seconds", "Latency of the API requests.", ["operation"]
)

logger = logging.getLogger("calculator")


def create_app(operation: Operation, database: Database | None, pod: str) -> Starlette:
    async def calculate(request: Request) -> Response:
        body = _parse_body(await _read_body(request))
        a, b = _operand(body, "a"), _operand(body, "b")
        result = operation.calculate(a, b)
        calculation_id = uuid.uuid4()
        # Saved before answering: a 500 is better than a result that was never stored.
        if database is not None:
            await run_in_threadpool(database.save, calculation_id, operation.value, a, b, result)
        return JSONResponse(
            {
                "calculation_id": str(calculation_id),
                "operation": operation.value,
                # Fixed-point notation: str() would print 10 / 0.5 as "2E+1".
                "a": format(a, "f"),
                "b": format(b, "f"),
                "result": format(result, "f"),
                "backend": BACKEND_NAME,
            }
        )

    @asynccontextmanager
    async def lifespan(app: Starlette) -> AsyncIterator[None]:
        yield
        if database is not None:
            database.close()

    # The series exist from the start, so the graphs show zero instead of nothing.
    for status in ("200", "400", "500"):
        REQUESTS.labels(operation.value, status)

    app = Starlette(
        routes=[
            Route(f"/api/v1/{operation.value}", calculate, methods=["POST"]),
            Route("/health", _health, methods=["GET"]),
            Route("/metrics", _metrics, methods=["GET"]),
        ],
        middleware=[Middleware(_RequestMiddleware, operation=operation.value, pod=pod)],
        exception_handlers={404: _routing_error, 405: _routing_error},
        lifespan=lifespan,
    )
    app.router.redirect_slashes = False
    return app


async def _health(request: Request) -> Response:
    return JSONResponse({"status": "ok"})


async def _metrics(request: Request) -> Response:
    return Response(generate_latest(), media_type=CONTENT_TYPE_LATEST)


async def _routing_error(request: Request, error: Exception) -> Response:
    assert isinstance(error, HTTPException)  # noqa: S101 - registered for 404 and 405 only
    code, message = (
        ("METHOD_NOT_ALLOWED", "Method not allowed.")
        if error.status_code == 405
        else ("NOT_FOUND", "Resource not found.")
    )
    response = _error(error.status_code, code, message, request.state.request_id)
    response.headers.update(error.headers or {})
    return response


def _error(status: int, code: str, message: str, request_id: str) -> JSONResponse:
    body = {"error": {"code": code, "message": message, "request_id": request_id}}
    return JSONResponse(body, status_code=status)


async def _read_body(request: Request) -> bytes:
    received = bytearray()
    try:
        async with asyncio.timeout(BODY_TIMEOUT_SECONDS):
            async for chunk in request.stream():
                received += chunk
                if len(received) > MAX_BODY_BYTES:
                    raise InvalidInputError("Request body is too large.")
    except (TimeoutError, ClientDisconnect) as error:
        raise InvalidInputError("Request body was not received.") from error
    return bytes(received)


def _parse_body(raw: bytes) -> dict[str, Any]:
    if not raw:
        raise InvalidInputError("Request body is required.")
    try:
        # parse_float=Decimal keeps 0.1 from arriving as 0.1000000000000000055...
        body = json.loads(raw, parse_float=Decimal)
    # InvalidOperation: a number whose exponent Decimal cannot hold.
    except (ValueError, RecursionError, InvalidOperation) as error:
        raise InvalidInputError("Request body must be valid JSON.") from error
    if not isinstance(body, dict):
        raise InvalidInputError("Request body must be a JSON object.")
    return body


def _operand(body: dict[str, Any], name: str) -> Decimal:
    if name not in body:
        raise InvalidInputError(f"Field '{name}' is required.")
    raw = body[name]
    # bool is a subclass of int in Python: true/false are not valid operands.
    if isinstance(raw, bool) or not isinstance(raw, int | float | str | Decimal):
        raise InvalidInputError(f"Field '{name}' must be a number.")
    try:
        return Decimal(str(raw).strip())
    except InvalidOperation as error:
        raise InvalidInputError(f"Field '{name}' must be a number.") from error


class _RequestMiddleware:
    """X-Pod on every response, error translation, metrics and the log line of API requests."""

    def __init__(self, app: ASGIApp, operation: str, pod: str) -> None:
        self._app = app
        self._operation = operation
        self._pod = pod

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self._app(scope, receive, send)
            return
        request_id = uuid.uuid4().hex
        scope.setdefault("state", {})["request_id"] = request_id
        started = time.perf_counter()
        status = 500
        failure: str | None = None
        response_started = False

        async def send_with_pod(message: Message) -> None:
            nonlocal status, response_started
            if message["type"] == "http.response.start":
                status = message["status"]
                response_started = True
                MutableHeaders(scope=message)["X-Pod"] = self._pod
            await send(message)

        try:
            await self._app(scope, receive, send_with_pod)
        except InvalidInputError as error:
            response = _error(400, error.code, str(error), request_id)
            await response(scope, receive, send_with_pod)
        except Exception as error:
            if response_started:
                raise
            # Type only: driver messages may carry connection details.
            failure = type(error).__name__
            response = _error(500, "INTERNAL_ERROR", "An internal error occurred.", request_id)
            await response(scope, receive, send_with_pod)
        finally:
            if scope["path"] not in UNCOUNTED_PATHS:
                self._record(status, time.perf_counter() - started, request_id, failure)

    def _record(self, status: int, seconds: float, request_id: str, failure: str | None) -> None:
        REQUESTS.labels(self._operation, str(status)).inc()
        DURATION.labels(self._operation).observe(seconds)
        fields = {
            "operation": self._operation,
            "status": status,
            "duration_ms": round(seconds * 1000, 1),
            "request_id": request_id,
            "pod": self._pod,
        }
        if failure:
            fields["error"] = failure
        level = (
            logging.ERROR if status >= 500 else logging.WARNING if status >= 400 else logging.INFO
        )
        logger.log(level, "request", extra={"fields": fields})
