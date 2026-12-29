from __future__ import annotations

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request
from fastapi.responses import FileResponse, JSONResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from app.core.config import settings
from app.core.logging_config import logger
from app.database.connection import ensure_schema_compatibility
from app.routes import auth, bens, exportacao, locais, pages, usuarios

APP_DIR = Path(__file__).resolve().parent


class MaxBodySizeMiddleware:
    """Bloqueia requisições acima do limite configurado mesmo com Transfer-Encoding: chunked."""

    def __init__(self, app: ASGIApp, max_bytes: int) -> None:
        self.app = app
        self.max_bytes = max_bytes

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        total_read = 0
        too_large = False

        async def limited_receive() -> Message:
            nonlocal total_read, too_large
            message = await receive()
            if message["type"] == "http.request":
                body = message.get("body", b"")
                total_read += len(body)
                if total_read > self.max_bytes:
                    too_large = True
                    raise _PayloadTooLargeError()
            return message

        try:
            await self.app(scope, limited_receive, send)
        except _PayloadTooLargeError:
            resp = JSONResponse(
                status_code=413,
                content={"detail": f"Tamanho da requisição excede o limite máximo de {settings.MAX_BACKUP_MB} MB."},
            )
            await resp(scope, receive, send)


class _PayloadTooLargeError(Exception):
    pass


@asynccontextmanager
async def lifespan(_app: FastAPI):
    ensure_schema_compatibility()
    logger.info("PatrimônioOS (Ver_002) inicializado com sucesso.")
    yield


app = FastAPI(
    title=settings.APP_NAME,
    description="Sistema de gestão, inventário e inspeção patrimonial por tombo — JFPI",
    version="2.1.0",
    lifespan=lifespan,
    docs_url="/docs" if settings.ENABLE_DOCS else None,
    redoc_url="/redoc" if settings.ENABLE_DOCS else None,
    openapi_url="/openapi.json" if settings.ENABLE_DOCS else None,
)

app.add_middleware(MaxBodySizeMiddleware, max_bytes=settings.MAX_BACKUP_MB * 1024 * 1024)


@app.middleware("http")
async def security_headers_middleware(request: Request, call_next) -> Response:
    response: Response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Permissions-Policy"] = "geolocation=(), microphone=(), camera=()"
    response.headers["Content-Security-Policy"] = (
    "default-src 'self'; "
    "script-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
    "style-src 'self' 'unsafe-inline' https://cdn.jsdelivr.net; "
    "img-src 'self' data: https://cdn.jsdelivr.net; "
    "object-src 'none'; "
    "base-uri 'self'; "
    "frame-ancestors 'none'; "
    "form-action 'self'"
)
    if settings.COOKIE_SECURE:
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response


app.mount(
    "/static",
    StaticFiles(directory=str(APP_DIR / "static")),
    name="static",
)

app.include_router(auth.router)
app.include_router(pages.router)
app.include_router(locais.router)
app.include_router(bens.router)
app.include_router(usuarios.router)
app.include_router(exportacao.router)


@app.get("/favicon.ico", include_in_schema=False)
def favicon() -> FileResponse:
    return FileResponse(APP_DIR / "static" / "favicon.svg", media_type="image/svg+xml")


@app.get("/health", tags=["Sistema"])
def healthcheck() -> dict[str, str]:
    return {"status": "ok", "version": "2.2.0"}
