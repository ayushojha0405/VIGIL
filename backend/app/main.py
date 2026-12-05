"""FastAPI application factory and ASGI entry point."""

import time
import uuid
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request, Response, status
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from .api.router import build_root_router
from .core.config import Settings, get_settings
from .core.exceptions import build_error_payload, register_exception_handlers
from .core.logging import configure_logging, get_logger, request_id_ctx
from .db.session import create_db_engine, create_session_factory, init_db
from .repositories import (
    InMemoryAuditRepository,
    InMemoryCallRepository,
    SqlAuditRepository,
    SqlCallRepository,
)
from .workers.job_store import InMemoryJobStore, RedisJobStore
from .workers.redis_client import create_redis_client


@asynccontextmanager
async def _lifespan(app: FastAPI) -> AsyncIterator[None]:
    """Emit startup and shutdown lifecycle logs."""
    settings: Settings = app.state.settings
    logger = get_logger("lifecycle")
    logger.info(
        "VIGIL backend starting",
        extra={
            "application": settings.app_name,
            "version": settings.app_version,
            "environment": settings.app_env,
            "policy_version": settings.default_policy_version,
            "storage_backend": settings.storage_backend,
        },
    )
    try:
        yield
    finally:
        db_engine = getattr(app.state, "db_engine", None)
        if db_engine is not None:
            db_engine.dispose()
        redis_client = getattr(app.state, "redis_client", None)
        if redis_client is not None:
            try:
                redis_client.close()
            except Exception:
                pass
        logger.info("VIGIL backend shutting down")


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure a FastAPI application instance."""
    active_settings = settings or get_settings()
    configure_logging(active_settings.log_level)
    access_logger = get_logger("http")

    application = FastAPI(
        title=active_settings.app_name,
        version=active_settings.app_version,
        description="Voice Integrity, Governance & Invariant Layer (VIGIL) Compliance API",
        debug=active_settings.debug,
        lifespan=_lifespan,
    )
    application.state.settings = active_settings
    if active_settings.storage_backend == "database":
        engine = create_db_engine(
            active_settings.database_url,
            echo=active_settings.database_echo,
            pool_size=active_settings.database_pool_size,
            max_overflow=active_settings.database_max_overflow,
        )
        if active_settings.database_auto_create:
            init_db(engine)
        session_factory = create_session_factory(engine)
        application.state.db_engine = engine
        application.state.db_session_factory = session_factory
        application.state.call_repository = SqlCallRepository(session_factory)
        application.state.audit_repository = SqlAuditRepository(session_factory)
    else:
        application.state.db_engine = None
        application.state.db_session_factory = None
        application.state.call_repository = InMemoryCallRepository()
        application.state.audit_repository = InMemoryAuditRepository()

    if active_settings.job_store_backend == "redis":
        redis_client = create_redis_client(active_settings.redis_url)
        application.state.redis_client = redis_client
        application.state.job_store = RedisJobStore(
            redis_client,
            ttl_seconds=active_settings.async_job_ttl_seconds,
        )
    else:
        application.state.redis_client = None
        application.state.job_store = InMemoryJobStore()

    if active_settings.cors_origins:
        application.add_middleware(
            CORSMiddleware,
            allow_origins=active_settings.cors_origins,
            allow_credentials=True,
            allow_methods=["*"],
            allow_headers=["*"],
        )

    @application.middleware("http")
    async def request_context_middleware(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        incoming_id = request.headers.get("X-Request-ID", "").strip()
        req_id = incoming_id[:64] if incoming_id else uuid.uuid4().hex
        token = request_id_ctx.set(req_id)
        started = time.perf_counter()
        try:
            response = await call_next(request)
        except Exception as exc:
            duration_ms = round((time.perf_counter() - started) * 1000, 2)
            access_logger.exception(
                "Unhandled server exception",
                extra={
                    "method": request.method,
                    "path": request.url.path,
                    "status_code": status.HTTP_500_INTERNAL_SERVER_ERROR,
                    "duration_ms": duration_ms,
                    "exception_type": type(exc).__name__,
                    "request_id": req_id,
                },
            )
            response = JSONResponse(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                content=build_error_payload(
                    code="INTERNAL_SERVER_ERROR",
                    message="An unexpected internal error occurred",
                ),
            )
            response.headers["X-Request-ID"] = req_id
            return response
        finally:
            request_id_ctx.reset(token)

        duration_ms = round((time.perf_counter() - started) * 1000, 2)
        response.headers["X-Request-ID"] = req_id
        access_logger.info(
            "HTTP request completed",
            extra={
                "method": request.method,
                "path": request.url.path,
                "status_code": response.status_code,
                "duration_ms": duration_ms,
                "request_id": req_id,
            },
        )
        return response

    register_exception_handlers(application)
    application.include_router(build_root_router(active_settings))
    return application


app = create_app()
