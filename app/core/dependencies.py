from __future__ import annotations

from collections.abc import Callable

from fastapi import Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.csrf import verify_csrf_header
from app.core.security import decodificar_token_sessao
from app.database.connection import get_db
from app.models.token_revogado import TokenRevogado
from app.models.usuario import Usuario

PERFIL_NORMALIZADO = {
    "administrador": "admin",
    "admin": "admin",
    "operador": "operador",
    "leitor": "leitor",
    "consulta": "leitor",
}


def normalizar_perfil(perfil: str) -> str:
    return PERFIL_NORMALIZADO.get((perfil or "").strip().lower(), "leitor")


def get_optional_user(request: Request, db: Session = Depends(get_db)) -> Usuario | None:
    token = request.cookies.get(settings.SESSION_COOKIE_NAME)
    if not token:
        return None
    payload = decodificar_token_sessao(token)
    if not payload or "sub" not in payload:
        return None

    jti = payload.get("jti")
    if jti:
        revoked = db.scalar(select(TokenRevogado.id).where(TokenRevogado.jti == jti))
        if revoked is not None:
            return None

    try:
        user_id = int(payload["sub"])
    except (TypeError, ValueError):
        return None

    user = db.get(Usuario, user_id)
    if not user or not user.ativo:
        return None

    token_version = payload.get("tv")
    if token_version is not None and int(token_version) != int(user.token_version):
        return None

    return user


def get_current_user(user: Usuario | None = Depends(get_optional_user)) -> Usuario:
    if not user:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Sessão inválida ou expirada. Faça login novamente.",
        )
    return user


def require_csrf(request: Request) -> None:
    verify_csrf_header(request)


def require_roles(*allowed_roles: str) -> Callable[[Usuario], Usuario]:
    normalized_allowed = {normalizar_perfil(r) for r in allowed_roles}

    def _checker(user: Usuario = Depends(get_current_user)) -> Usuario:
        user_role = normalizar_perfil(user.perfil)
        if user_role not in normalized_allowed:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Permissão insuficiente para executar esta operação.",
            )
        return user

    return _checker
