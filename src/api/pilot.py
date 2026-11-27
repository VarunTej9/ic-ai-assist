import json
import logging
import os
import time
from contextlib import contextmanager
from pathlib import Path
from uuid import UUID, uuid4

from fastapi import HTTPException, Request

class PilotGate:
    @staticmethod
    async def require_enabled() -> None:
        allow_file = Path(
            os.environ.get("AI_ALLOW_FILE", "/run/pilot/ai.enabled")
        )
        try:
            enabled = allow_file.is_file()
        except OSError:
            enabled = False

        if not enabled:
            raise HTTPException(
                status_code=503,
                detail="AI feature is disabled.",
            )

class PilotTelemetry:
    logger = logging.getLogger("ic_ai_assist.pilot")

    @classmethod
    def emit(cls, **fields) -> None:
        cls.logger.info(
            "%s",
            json.dumps({"ts_epoch": time.time(), **fields}),
        )

    @classmethod
    @contextmanager
    def operation(cls, request: Request, name: str):
        span_id = uuid4().hex[:16]
        start = time.perf_counter()
        outcome = "error"

        try:
            yield
            outcome = "ok"
        finally:
            cls.emit(
                event="operation_span",
                trace_id=request.state.trace_id,
                span_id=span_id,
                parent_span_id=request.state.span_id,
                operation=name,
                outcome=outcome,
                duration_ms=round((time.perf_counter() - start) * 1000, 3),
            )

    @classmethod
    async def middleware(cls, request: Request, call_next):
        supplied = request.headers.get("X-Correlation-ID")
        try:
            correlation_id = str(UUID(supplied)) if supplied else str(uuid4())
        except ValueError:
            correlation_id = str(uuid4())

        request.state.correlation_id = correlation_id
        request.state.trace_id = uuid4().hex
        request.state.span_id = uuid4().hex[:16]
        start = time.perf_counter()
        status = 500

        try:
            response = await call_next(request)
            status = response.status_code
            response.headers["X-Correlation-ID"] = correlation_id
            return response
        finally:
            route = (
                getattr(request.scope.get("route"), "name", None)
                or "unmatched"
            )
            cls.emit(
                event="request_span",
                route=route,
                status=status,
                duration_ms=round((time.perf_counter() - start) * 1000, 3),
                correlation_id=correlation_id,
                trace_id=request.state.trace_id,
                span_id=request.state.span_id,
                input_tokens=None,
                output_tokens=None,
            )
