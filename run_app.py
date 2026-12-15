"""
Main Application Runner
Launches the complete HOT Recharge Mobile App, React SPA (/app),
Security Middleware, Health Endpoint, and Embedded HOT v3 API Server.
"""

import asyncio
import contextlib
import logging
from pathlib import Path
from urllib.parse import urlparse

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
import uvicorn

from app.config import config
from app.services.mock_hot_server import mock_app
from app.services.reconciliation_service import reconciliation_service
from app.services.storage_service import storage_service
from app.views.auth_view import router as auth_router
from app.views.blockchain_view import router as blockchain_router
from app.views.transfer_view import router as transfer_router
from app.views.vault_view import router as vault_router
from app.views.web_mobile_view import router as web_router

logger = logging.getLogger(__name__)

MAX_REQUEST_BODY_BYTES = 1024 * 1024  # 1 MB


def create_app() -> FastAPI:
    docs_url = "/docs" if config.EXPOSE_API_DOCS else None
    redoc_url = "/redoc" if config.EXPOSE_API_DOCS else None
    openapi_url = "/openapi.json" if config.EXPOSE_API_DOCS else None

    @contextlib.asynccontextmanager
    async def lifespan(_: FastAPI):
        task = None
        if config.RECONCILE_INTERVAL_SECONDS > 0:
            async def _loop():
                while True:
                    await asyncio.sleep(config.RECONCILE_INTERVAL_SECONDS)
                    try:
                        summary = await asyncio.to_thread(reconciliation_service.reconcile_unconfirmed)
                        if summary["checked"]:
                            logger.info("Reconciliation run: %s", summary)
                    except Exception:
                        logger.exception("Reconciliation run failed")
            task = asyncio.create_task(_loop())
        try:
            yield
        finally:
            if task:
                task.cancel()

    main_app = FastAPI(
        lifespan=lifespan,
        title=f"HOT Recharge Mobile ({config.APP_IDENTIFIER})",
        description="CSZ Competition Edition - Hardened Fintech & Utility Recharge Platform",
        version="1.0.0",
        docs_url=docs_url,
        redoc_url=redoc_url,
        openapi_url=openapi_url,
    )

    # CORS restriction
    main_app.add_middleware(
        CORSMiddleware,
        allow_origins=config.CORS_ORIGINS,
        allow_credentials=True,
        allow_methods=["GET", "POST", "OPTIONS"],
        allow_headers=["Content-Type", "Authorization", "X-Requested-With"],
    )

    @main_app.middleware("http")
    async def security_and_integrity_middleware(request: Request, call_next):
        # 1. Request body size limit
        content_length = request.headers.get("content-length")
        if content_length:
            try:
                if int(content_length) > MAX_REQUEST_BODY_BYTES:
                    return JSONResponse({"detail": "Request payload too large."}, status_code=413)
            except ValueError:
                return JSONResponse({"detail": "Invalid Content-Length header."}, status_code=400)

        # 2. Origin-based CSRF protection on cookie-bearing state-changing requests
        if request.method in ("POST", "PUT", "PATCH", "DELETE"):
            origin = request.headers.get("origin")
            if origin:
                parsed = urlparse(origin)
                origin_base = f"{parsed.scheme}://{parsed.netloc}"
                host = request.headers.get("host", "")
                allowed_same_host = {f"http://{host}", f"https://{host}"} if host else set()
                if origin_base not in config.CORS_ORIGINS and origin_base not in allowed_same_host:
                    return JSONResponse({"detail": "Cross-origin request rejected."}, status_code=403)

        response = await call_next(request)

        # 3. Defensive Security Headers
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["X-Frame-Options"] = "DENY"
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
        response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "script-src 'self' 'unsafe-inline'; "
            "style-src 'self' 'unsafe-inline'; "
            "img-src 'self' data: blob:; "
            "connect-src 'self'; "
            "frame-ancestors 'none'; "
            "base-uri 'self';"
        )
        if config.SECURE_COOKIES:
            response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"

        return response

    @main_app.exception_handler(Exception)
    async def unhandled_exception_handler(request: Request, exc: Exception):
        logger.exception("Unhandled server exception on %s %s", request.method, request.url.path)
        return JSONResponse(
            {"detail": "An unexpected internal error occurred."},
            status_code=500,
        )

    @main_app.get("/health", tags=["system"])
    def health_check():
        try:
            with storage_service._get_connection() as conn:
                conn.execute("SELECT 1").fetchone()
            db_ok = True
        except Exception:
            db_ok = False
        status_code = 200 if db_ok else 503
        return JSONResponse(
            {
                "status": "healthy" if db_ok else "degraded",
                "app_identifier": config.APP_IDENTIFIER,
                "environment": config.ENV,
                "simulated_provider_mode": config.SIMULATED_PROVIDER_MODE,
                "database": "connected" if db_ok else "unavailable",
            },
            status_code=status_code,
        )

    # Mount static assets
    static_path = Path(__file__).parent / "static"
    main_app.mount("/static", StaticFiles(directory=str(static_path)), name="static")

    # Mount React SPA static build (/app)
    dist_path = static_path / "dist"
    if (dist_path / "assets").exists():
        main_app.mount("/app/assets", StaticFiles(directory=str(dist_path / "assets")), name="spa-assets")

    # Embedded HOT v3 simulator: only exposed in simulated mode (never in live mode)
    if config.SIMULATED_PROVIDER_MODE:
        main_app.mount("/api/v3", mock_app)

    # Mount Dedicated Auth and Security Endpoints
    main_app.include_router(auth_router)

    # Mount Blockchain Audit & Integrity Endpoints
    main_app.include_router(blockchain_router)

    # Mount P2P Send & Receive Money Endpoints
    main_app.include_router(transfer_router)

    # Mount HOT Vault Security & App Lock Endpoints
    main_app.include_router(vault_router)

    # Mount Mobile Web Interface (/)
    main_app.include_router(web_router)

    # Serve React SPA at /app and /app/*
    @main_app.get("/app", include_in_schema=False)
    @main_app.get("/app/{spa_path:path}", include_in_schema=False)
    def serve_react_spa(spa_path: str = ""):
        index_file = dist_path / "index.html"
        if not index_file.exists():
            return JSONResponse({"detail": "React SPA build not found."}, status_code=404)
        candidate = (dist_path / spa_path).resolve()
        dist_root = dist_path.resolve()
        if spa_path and candidate.is_file() and candidate.is_relative_to(dist_root):
            return FileResponse(str(candidate))
        return FileResponse(str(index_file))

    return main_app


app = create_app()

if __name__ == "__main__":
    print("=" * 65)
    print("  STARTING HOT RECHARGE MOBILE APP")
    print(f"  App Identifier: {config.APP_IDENTIFIER}")
    print(f"  Environment:    {config.ENV} (Simulated Provider: {config.SIMULATED_PROVIDER_MODE})")
    print(f"  Classic UI:     http://{config.HOST}:{config.PORT}/")
    print(f"  React SPA:      http://{config.HOST}:{config.PORT}/app")
    print(f"  Health Check:   http://{config.HOST}:{config.PORT}/health")
    print("=" * 65)
    uvicorn.run("run_app:app", host=config.HOST, port=config.PORT, reload=False)
