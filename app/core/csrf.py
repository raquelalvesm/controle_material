from __future__ import annotations

import hmac
import secrets
from urllib.parse import urlparse

from fastapi import HTTPException, Request, Response, status

from app.core.config import settings


def generate_csrf_token() -> str:
    return secrets.token_urlsafe(32)


def get_or_create_csrf_token(request: Request) -> tuple[str, bool]:
    existing = request.cookies.get(settings.CSRF_COOKIE_NAME)
    if existing and len(existing) >= 24:
        return existing, False
    return generate_csrf_token(), True


def set_csrf_cookie(response: Response, token: str) -> None:
    response.set_cookie(
        key=settings.CSRF_COOKIE_NAME,
        value=token,
        httponly=False,  # Lido pelo JS para envio no cabeçalho X-CSRF-Token (Double Submit Cookie)
        samesite="lax",
        secure=settings.COOKIE_SECURE,
        max_age=settings.SESSION_EXPIRE_MINUTES * 60,
        path="/",
    )


def verify_same_origin(request: Request) -> None:
    """Valida Origin/Referer em requisições mutadoras quando presentes."""
    host = request.headers.get("host", "")
    origin = request.headers.get("origin")
    referer = request.headers.get("referer")

    if origin:
        parsed = urlparse(origin)
        if parsed.netloc and host and parsed.netloc.lower() != host.lower():
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Origem da requisição não autorizada.",
            )
    elif referer:
        parsed = urlparse(referer)
        if parsed.netloc and host and parsed.netloc.lower() != host.lower():
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Referer da requisição não autorizado.",
            )


def verify_csrf_header(request: Request) -> None:
    """Valida Double-Submit CSRF em chamadas de API (X-CSRF-Token == cookie)."""
    verify_same_origin(request)
    cookie_token = request.cookies.get(settings.CSRF_COOKIE_NAME) or ""
    header_token = request.headers.get("x-csrf-token") or ""
    if not cookie_token or not header_token or not hmac.compare_digest(cookie_token, header_token):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Token CSRF ausente ou inválido. Atualize a página e tente novamente.",
        )


def verify_csrf_form(request: Request, form_token: str) -> None:
    """Valida Double-Submit CSRF em formulários HTML."""
    verify_same_origin(request)
    cookie_token = request.cookies.get(settings.CSRF_COOKIE_NAME) or ""
    if not cookie_token or not form_token or not hmac.compare_digest(cookie_token, form_token):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Token CSRF do formulário inválido. Recarregue a página e tente novamente.",
        )
