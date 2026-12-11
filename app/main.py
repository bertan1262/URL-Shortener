import json
import logging
import os
import sys
import time
from datetime import datetime, timezone
from urllib.parse import urlparse

from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.responses import JSONResponse, RedirectResponse
from prometheus_client import CONTENT_TYPE_LATEST, CollectorRegistry, Counter, Histogram, generate_latest
from pydantic import BaseModel

from app.store import LinkStore


class ShortenRequest(BaseModel):
    url: str


def _configure_logger(log_file: str | None = None) -> logging.Logger:
    logger = logging.getLogger("url_shortener")
    logger.setLevel(logging.INFO)
    if not logger.handlers:
        stream_handler = logging.StreamHandler(sys.stdout)
        stream_handler.setFormatter(logging.Formatter("%(message)s"))
        logger.addHandler(stream_handler)
    if log_file and not any(
        isinstance(h, logging.FileHandler) and getattr(h, "baseFilename", None) == os.path.abspath(log_file)
        for h in logger.handlers
    ):
        parent = os.path.dirname(log_file)
        if parent:
            os.makedirs(parent, exist_ok=True)
        file_handler = logging.FileHandler(log_file, encoding="utf-8")
        file_handler.setFormatter(logging.Formatter("%(message)s"))
        logger.addHandler(file_handler)
    return logger


def _log(
    logger: logging.Logger,
    level: str,
    event: str,
    student_id: str,
    student_name: str,
    **extra: object,
) -> None:
    payload = {
        "timestamp": datetime.now(timezone.utc).isoformat(),
        "level": level,
        "event": event,
        "student_id": student_id,
        "student_name": student_name,
        **extra,
    }
    getattr(logger, level)(json.dumps(payload, ensure_ascii=False))


def _is_valid_http_url(raw: str) -> bool:
    if not raw or len(raw) > 2048:
        return False
    parsed = urlparse(raw)
    return parsed.scheme in ("http", "https") and bool(parsed.netloc)


def create_app(
    db_path: str | None = None,
    student_id: str | None = None,
    student_name: str | None = None,
    base_url: str | None = None,
) -> FastAPI:
    resolved_db = db_path or os.getenv("DB_PATH", "data/shortener.db")
    resolved_student_id = student_id or os.getenv("STUDENT_ID", "20222022387")
    resolved_student_name = student_name or os.getenv("STUDENT_NAME", "Bertan Beyal")
    resolved_base_url = (base_url or os.getenv("BASE_URL", "http://localhost:8000")).rstrip("/")

    store = LinkStore(resolved_db)
    logger = _configure_logger(os.getenv("LOG_FILE"))
    registry = CollectorRegistry()
    request_counter = Counter(
        "http_requests_total",
        "Total HTTP requests",
        ["method", "path", "status"],
        registry=registry,
    )
    request_duration = Histogram(
        "http_request_duration_seconds",
        "HTTP request latency in seconds",
        ["method", "path"],
        registry=registry,
    )
    app = FastAPI(title="ESOF401 URL Shortener", version="1.0.0")

    @app.middleware("http")
    async def metrics_middleware(request: Request, call_next):
        start = time.perf_counter()
        response = await call_next(request)
        elapsed = time.perf_counter() - start
        route = request.scope.get("route")
        path_label = route.path if route else request.url.path
        if path_label != "/metrics":
            request_counter.labels(
                method=request.method,
                path=path_label,
                status=str(response.status_code),
            ).inc()
            request_duration.labels(method=request.method, path=path_label).observe(elapsed)
        return response

    @app.get("/metrics")
    def metrics() -> Response:
        return Response(content=generate_latest(registry), media_type=CONTENT_TYPE_LATEST)

    @app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception) -> JSONResponse:
        _log(
            logger,
            "error",
            "unhandled_error",
            resolved_student_id,
            resolved_student_name,
            path=request.url.path,
            detail=str(exc),
        )
        return JSONResponse(status_code=500, content={"detail": "Internal server error"})

    @app.get("/health")
    def health() -> dict:
        _log(logger, "info", "health_check", resolved_student_id, resolved_student_name)
        return {
            "status": "ok",
            "student_id": resolved_student_id,
            "student_name": resolved_student_name,
        }

    @app.post("/shorten", status_code=201)
    def shorten(body: ShortenRequest) -> dict:
        url = body.url.strip()
        if not _is_valid_http_url(url):
            _log(
                logger,
                "warning",
                "invalid_url",
                resolved_student_id,
                resolved_student_name,
                url=url,
            )
            raise HTTPException(status_code=400, detail="URL must use http or https scheme")

        try:
            code = store.create_link(url)
        except Exception as exc:
            _log(
                logger,
                "error",
                "storage_error",
                resolved_student_id,
                resolved_student_name,
                detail=str(exc),
            )
            raise HTTPException(status_code=500, detail="Could not store link") from exc

        _log(
            logger,
            "info",
            "link_created",
            resolved_student_id,
            resolved_student_name,
            code=code,
            url=url,
        )
        return {"code": code, "short_url": f"{resolved_base_url}/r/{code}"}

    @app.get("/r/{code}")
    def redirect(code: str) -> RedirectResponse:
        link = store.increment_clicks(code)
        if not link:
            _log(
                logger,
                "warning",
                "link_not_found",
                resolved_student_id,
                resolved_student_name,
                code=code,
            )
            raise HTTPException(status_code=404, detail="Short code not found")

        _log(
            logger,
            "info",
            "link_redirected",
            resolved_student_id,
            resolved_student_name,
            code=code,
            clicks=link["clicks"],
        )
        return RedirectResponse(url=link["url"], status_code=307)

    @app.get("/stats/{code}")
    def stats(code: str) -> dict:
        link = store.get_link(code)
        if not link:
            _log(
                logger,
                "warning",
                "stats_not_found",
                resolved_student_id,
                resolved_student_name,
                code=code,
            )
            raise HTTPException(status_code=404, detail="Short code not found")
        return link

    return app


app = create_app()
