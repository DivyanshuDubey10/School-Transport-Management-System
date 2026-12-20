import os
import sys
import json
import time
import asyncio
import logging
import threading
from contextlib import asynccontextmanager
from typing import Any, Dict, List, Optional, Tuple
from urllib.parse import urlparse
from dotenv import load_dotenv

# Configure basic logging
logging.basicConfig(level=logging.INFO, format="%(asctime)s [%(levelname)s] %(name)s: %(message)s")

# Ensure backend directory is in sys.path with absolute path
BACKEND_DIR = os.path.dirname(os.path.abspath(__file__))
if BACKEND_DIR not in sys.path:
    sys.path.insert(0, BACKEND_DIR)

# Load environment variables
load_dotenv(dotenv_path=os.path.join(BACKEND_DIR, '.env'))
load_dotenv()  # Also load any root .env if present

from fastapi import FastAPI, Request, Response, status
from fastapi.responses import JSONResponse
from fastapi.middleware.cors import CORSMiddleware
import database
from dal import db_dal
from middleware.rate_limiter import consume_rate_limit, get_client_ip_from_scope
from routers import auth, students, parents, buses, routes, attendance, dashboard, requests, tracking

# ---------------------------------------------------------------------------
# Production Configuration & CORS Hardening
# ---------------------------------------------------------------------------
ENVIRONMENT = os.getenv("ENVIRONMENT", "development").strip().lower()
DEFAULT_PRODUCTION_ORIGINS = [
    "https://transportneoyatra.vercel.app",
    "https://neoyatra.app",
    "https://www.neoyatra.app",
]
DEFAULT_DEV_ORIGINS = ",".join([
    "http://localhost:5173",
    "http://localhost:3000",
    "http://127.0.0.1:5173",
    *DEFAULT_PRODUCTION_ORIGINS,
])
_LOCALHOST_HOSTS = {"localhost", "127.0.0.1", "::1", "0.0.0.0"}

_maintenance_task: Optional[asyncio.Task] = None


def is_docs_enabled(env: Optional[str] = None) -> bool:
    """Disables interactive OpenAPI/Swagger endpoints in production unless explicitly opted in."""
    current_env = (env if env is not None else os.getenv("ENVIRONMENT", "development")).strip().lower()
    opt_in = os.getenv("ENABLE_API_DOCS", "false").strip().lower() == "true"
    return current_env != "production" or opt_in


def resolve_allowed_origins(raw_origins: Optional[str] = None, env: Optional[str] = None) -> List[str]:
    """
    Parses CORS origins and strips wildcards and localhost/loopback origins in production.
    """
    current_env = (env if env is not None else os.getenv("ENVIRONMENT", "development")).strip().lower()
    raw = raw_origins if raw_origins is not None else os.getenv("ALLOWED_ORIGINS", DEFAULT_DEV_ORIGINS)
    parsed_origins = [orig.strip().rstrip("/") for orig in raw.split(",") if orig.strip()]

    if current_env != "production":
        return parsed_origins

    sanitized: List[str] = []
    for orig in parsed_origins:
        if orig == "*" or orig.lower() == "null":
            continue
        parsed = urlparse(orig)
        hostname = (parsed.hostname or "").lower()
        if hostname in _LOCALHOST_HOSTS or hostname.endswith(".localhost"):
            continue
        if parsed.scheme not in ("http", "https") or not hostname:
            continue
        sanitized.append(orig)

    if not sanitized:
        logging.warning("No valid non-localhost ALLOWED_ORIGINS configured in production; falling back to default HTTPS domains.")
        return list(DEFAULT_PRODUCTION_ORIGINS)
    return sanitized


async def global_unhandled_exception_handler(request: Request, exc: Exception):
    """
    Catch-all exception handler to prevent leaking internal database schemas,
    stack traces, or credential fragments in HTTP responses.
    """
    logging.exception(f"Unhandled exception during request {request.method} {request.url.path}: {exc}")
    return JSONResponse(
        status_code=500,
        content={"detail": "An internal server error occurred. Please contact system support."},
    )


def _run_maintenance_cycle() -> Tuple[Dict[str, int], int]:
    purged = db_dal.run_retention_purge()
    masked = db_dal.mask_audit_ips()
    return purged, masked


async def _scheduled_retention_and_audit_worker():
    """
    Background worker that executes retention policy purging and IP masking
    off the main asyncio event loop via asyncio.to_thread.
    Waits for an initial delay so hot-reloads/restarts do not trigger heavy deletes at t=0.
    """
    if os.getenv("ENABLE_MAINTENANCE_WORKER", "true").strip().lower() != "true":
        return

    try:
        initial_delay = max(0.0, float(os.getenv("MAINTENANCE_INITIAL_DELAY_SECONDS", "60")))
    except (TypeError, ValueError):
        initial_delay = 60.0

    try:
        interval_seconds = max(60.0, float(os.getenv("MAINTENANCE_INTERVAL_SECONDS", "86400")))
    except (TypeError, ValueError):
        interval_seconds = 86400.0

    try:
        if initial_delay > 0:
            await asyncio.sleep(initial_delay)

        while True:
            try:
                purged, masked = await asyncio.to_thread(_run_maintenance_cycle)
                total_purged = sum(purged.values()) if isinstance(purged, dict) else (purged or 0)
                if total_purged > 0 or masked > 0:
                    logging.info(f"Maintenance completed: {purged} records purged, {masked} audit logs masked.")
            except asyncio.CancelledError:
                raise
            except Exception as e:
                logging.error(f"Error in background maintenance worker: {e}")
            await asyncio.sleep(interval_seconds)
    except asyncio.CancelledError:
        logging.info("Background maintenance worker stopped.")


async def on_startup():
    """Ensure database schema, validate production secrets on boot, and start background workers."""
    global _maintenance_task
    env = os.getenv("ENVIRONMENT", ENVIRONMENT).strip().lower()
    if env == "production":
        import security
        try:
            security.get_jwt_secret()
            logging.info("Production security configuration validated: JWT_SECRET verified.")
        except RuntimeError as e:
            logging.critical(f"FATAL: Application failed to boot due to insecure production configuration: {e}")
            raise e

    try:
        database.initialize_database()
        logging.info("Database schema verified and initialized.")
    except Exception as e:
        if env == "production":
            logging.critical(f"FATAL: Database initialization/migration failed in production startup: {e}")
            raise
        logging.warning(f"Could not auto-initialize database on startup: {e}")

    if os.getenv("ENABLE_MAINTENANCE_WORKER", "true").strip().lower() == "true":
        _maintenance_task = asyncio.create_task(_scheduled_retention_and_audit_worker())


async def on_shutdown():
    """Cleanly stop background maintenance tasks and close the database connection pool."""
    global _maintenance_task
    if _maintenance_task is not None and not _maintenance_task.done():
        _maintenance_task.cancel()
        try:
            await _maintenance_task
        except asyncio.CancelledError:
            pass
    _maintenance_task = None
    database.close_db_pool()


@asynccontextmanager
async def lifespan(application: FastAPI):
    """FastAPI lifespan handler delegating to startup/shutdown hooks."""
    await on_startup()
    try:
        yield
    finally:
        await on_shutdown()


_HEALTH_CACHE_LOCK = threading.Lock()
_health_cache: Dict[str, Any] = {"ts": 0.0, "healthy": None, "connector": None}


def reset_health_cache() -> None:
    """Clears cached /health DB ping state (useful in tests)."""
    with _HEALTH_CACHE_LOCK:
        _health_cache["ts"] = 0.0
        _health_cache["healthy"] = None
        _health_cache["connector"] = None


def _get_max_body_bytes() -> int:
    try:
        return max(1024, int(os.getenv("MAX_REQUEST_BODY_BYTES", "1048576")))
    except (TypeError, ValueError):
        return 1_048_576


async def _send_json_error(send, status_code: int, detail: str, extra_headers: Optional[List[Tuple[bytes, bytes]]] = None) -> None:
    body = json.dumps({"detail": detail}).encode("utf-8")
    headers: List[Tuple[bytes, bytes]] = [
        (b"content-type", b"application/json"),
        (b"content-length", str(len(body)).encode("ascii")),
    ]
    if extra_headers:
        headers.extend(extra_headers)
    await send({"type": "http.response.start", "status": status_code, "headers": headers})
    await send({"type": "http.response.body", "body": body})


class _BodyTooLargeError(Exception):
    pass


class RequestBodySizeLimitMiddleware:
    """Pure ASGI middleware enforcing a strict request body byte limit."""

    def __init__(self, app, max_bytes: Optional[int] = None):
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        limit = self.max_bytes if self.max_bytes is not None else _get_max_body_bytes()
        for k, v in scope.get("headers") or []:
            if k.lower() == b"content-length":
                try:
                    content_length = int(v.decode("ascii").strip())
                except (ValueError, UnicodeDecodeError):
                    await _send_json_error(send, status.HTTP_400_BAD_REQUEST, "Invalid Content-Length header.")
                    return
                if content_length < 0:
                    await _send_json_error(send, status.HTTP_400_BAD_REQUEST, "Invalid Content-Length header.")
                    return
                if content_length > limit:
                    await _send_json_error(send, status.HTTP_413_CONTENT_TOO_LARGE, "Request payload too large.")
                    return
                break

        total_bytes = 0
        response_started = False

        async def limited_receive():
            nonlocal total_bytes
            message = await receive()
            if message.get("type") == "http.request":
                total_bytes += len(message.get("body", b""))
                if total_bytes > limit:
                    raise _BodyTooLargeError()
            return message

        async def tracked_send(message):
            nonlocal response_started
            if message.get("type") == "http.response.start":
                response_started = True
            await send(message)

        try:
            await self.app(scope, limited_receive, tracked_send)
        except _BodyTooLargeError:
            if not response_started:
                await _send_json_error(send, status.HTTP_413_CONTENT_TOO_LARGE, "Request payload too large.")


class GlobalRateLimitMiddleware:
    """Per-IP ASGI rate limiter protecting /api/v1/* and /health from floods."""

    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        if os.getenv("ENABLE_GLOBAL_RATE_LIMIT", "true").strip().lower() != "true":
            await self.app(scope, receive, send)
            return

        method = (scope.get("method") or "").upper()
        path = scope.get("path") or ""
        if method == "OPTIONS":
            await self.app(scope, receive, send)
            return

        if path == "/health":
            max_req, window_sec, bucket = 120, 60, "global_health"
        elif path.startswith("/api/v1/"):
            try:
                max_req = max(10, int(os.getenv("GLOBAL_RATE_LIMIT_MAX", "300")))
            except (TypeError, ValueError):
                max_req = 300
            try:
                window_sec = max(10, int(os.getenv("GLOBAL_RATE_LIMIT_WINDOW", "60")))
            except (TypeError, ValueError):
                window_sec = 60
            bucket = "global_api"
        else:
            await self.app(scope, receive, send)
            return

        client_ip = get_client_ip_from_scope(scope)
        allowed, retry_after = consume_rate_limit(
            f"{bucket}:{client_ip}",
            max_requests=max_req,
            window_seconds=window_sec,
            block_duration_seconds=min(60, window_sec),
        )
        if not allowed:
            await _send_json_error(
                send,
                status.HTTP_429_TOO_MANY_REQUESTS,
                "Rate limit exceeded. Please slow down and try again.",
                extra_headers=[(b"retry-after", str(retry_after).encode("ascii"))],
            )
            return

        await self.app(scope, receive, send)


class SecurityHeadersMiddleware:
    """Attaches defensive HTTP security headers to every API response."""

    def __init__(self, app, is_production: bool = False, docs_enabled: bool = False):
        self.app = app
        self.is_production = is_production
        self.docs_enabled = docs_enabled

    async def __call__(self, scope, receive, send):
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        path = scope.get("path") or ""
        skip_csp = self.docs_enabled and path in ("/docs", "/redoc", "/openapi.json", "/docs/oauth2-redirect")

        async def send_with_headers(message):
            if message.get("type") == "http.response.start":
                headers = list(message.get("headers") or [])
                existing = {k.lower() for k, _ in headers}

                def set_header(name: bytes, value: bytes):
                    if name.lower() not in existing:
                        headers.append((name, value))
                        existing.add(name.lower())

                set_header(b"x-content-type-options", b"nosniff")
                set_header(b"x-frame-options", b"DENY")
                set_header(b"referrer-policy", b"strict-origin-when-cross-origin")
                set_header(b"permissions-policy", b"geolocation=(self), microphone=(), camera=(), payment=(), usb=()")
                set_header(b"cross-origin-opener-policy", b"same-origin")
                set_header(b"x-xss-protection", b"0")
                if not skip_csp:
                    set_header(b"content-security-policy", b"default-src 'none'; frame-ancestors 'none'; base-uri 'none'")
                if self.is_production:
                    set_header(b"strict-transport-security", b"max-age=31536000; includeSubDomains")

                message = {**message, "headers": headers}
            await send(message)

        await self.app(scope, receive, send_with_headers)


def create_app(environment: Optional[str] = None) -> FastAPI:
    """Application factory configured with environment-aware docs, CORS, and canonical /api/v1 routes."""
    env = (environment if environment is not None else os.getenv("ENVIRONMENT", "development")).strip().lower()
    docs_enabled = is_docs_enabled(env)

    application = FastAPI(
        title="NeoYatra — School Transport Management API",
        version="1.0.0",
        description="Production FastAPI backend for NeoYatra school transport management system.",
        docs_url="/docs" if docs_enabled else None,
        redoc_url="/redoc" if docs_enabled else None,
        openapi_url="/openapi.json" if docs_enabled else None,
        lifespan=lifespan,
    )

    allowed_origins = resolve_allowed_origins(env=env)
    # Middleware executes outermost-first: SecurityHeaders -> CORS -> GlobalRateLimit -> BodyLimit -> App
    application.add_middleware(RequestBodySizeLimitMiddleware)
    application.add_middleware(GlobalRateLimitMiddleware)
    application.add_middleware(
        CORSMiddleware,
        allow_origins=allowed_origins,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Authorization", "Content-Type", "Accept", "Origin", "X-Requested-With"],
    )
    application.add_middleware(
        SecurityHeadersMiddleware,
        is_production=(env == "production"),
        docs_enabled=docs_enabled,
    )

    application.add_exception_handler(Exception, global_unhandled_exception_handler)

    @application.get("/", tags=["Root"])
    def root():
        payload = {
            "status": "online",
            "service": "NeoYatra School Transport API",
            "health": "/health",
            "version": "1.0.0",
        }
        if docs_enabled:
            payload["documentation"] = "/docs"
        return payload

    @application.head("/", include_in_schema=False)
    def root_head():
        return Response(status_code=status.HTTP_200_OK)

    @application.get("/health", tags=["Health"])
    def health_check():
        try:
            cache_ttl = max(0.0, float(os.getenv("HEALTH_CHECK_CACHE_SECONDS", "5")))
        except (TypeError, ValueError):
            cache_ttl = 5.0

        connector = database.connect_database
        now = time.monotonic()
        with _HEALTH_CACHE_LOCK:
            if (
                cache_ttl > 0
                and _health_cache["healthy"] is not None
                and _health_cache["connector"] is connector
                and (now - _health_cache["ts"]) < cache_ttl
            ):
                is_healthy = bool(_health_cache["healthy"])
                db_status = "connected" if is_healthy else "unhealthy"
                return JSONResponse(
                    status_code=status.HTTP_200_OK if is_healthy else status.HTTP_503_SERVICE_UNAVAILABLE,
                    content={
                        "status": "ok" if is_healthy else "degraded",
                        "service": "NeoYatra API",
                        "database": db_status,
                    },
                )

        db_status = "connected"
        conn = None
        cur = None
        try:
            conn = connector()
            cur = conn.cursor()
            cur.execute("SELECT 1;")
            cur.fetchone()
        except Exception as e:
            logging.error(f"Health check database ping failed: {e}")
            db_status = "unhealthy"
        finally:
            if cur is not None:
                try:
                    cur.close()
                except Exception:
                    pass
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass

        is_healthy = db_status == "connected"
        with _HEALTH_CACHE_LOCK:
            _health_cache["ts"] = time.monotonic()
            _health_cache["healthy"] = is_healthy
            _health_cache["connector"] = connector

        return JSONResponse(
            status_code=status.HTTP_200_OK if is_healthy else status.HTTP_503_SERVICE_UNAVAILABLE,
            content={
                "status": "ok" if is_healthy else "degraded",
                "service": "NeoYatra API",
                "database": db_status,
            },
        )

    @application.head("/health", include_in_schema=False)
    def health_head():
        return Response(status_code=health_check().status_code)

    # Canonical /api/v1 API surface
    api_prefix = "/api/v1"
    application.include_router(auth.router, prefix=api_prefix)
    application.include_router(dashboard.router, prefix=api_prefix)
    application.include_router(students.router, prefix=api_prefix)
    application.include_router(parents.router, prefix=api_prefix)
    application.include_router(buses.router, prefix=api_prefix)
    application.include_router(routes.router, prefix=api_prefix)
    application.include_router(attendance.router, prefix=api_prefix)
    application.include_router(requests.router, prefix=api_prefix)
    application.include_router(tracking.router, prefix=api_prefix)
    application.include_router(requests.router, prefix=f"{api_prefix}/transport-requests", tags=["Transport Requests Alias"])

    return application


app = create_app(ENVIRONMENT)
