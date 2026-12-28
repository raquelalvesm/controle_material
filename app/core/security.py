from __future__ import annotations

import hashlib
import hmac
import re
import secrets
import uuid
from datetime import datetime, timedelta, timezone
from typing import Any

from jose import JWTError, jwt
from pwdlib import PasswordHash

from app.core.config import settings

ALGORITHM = "HS256"
password_hash = PasswordHash.recommended()
_PIN_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"  # sem 0/O/1/I para fácil leitura


def validar_forca_senha(senha: str) -> str | None:
    """Retorna mensagem de erro caso a senha não atenda à política mínima."""
    if len(senha) < 8:
        return "A senha deve ter no mínimo 8 caracteres."
    if not re.search(r"[A-Za-z]", senha) or not re.search(r"\d", senha):
        return "A senha deve conter pelo menos uma letra e um número."
    return None


def senha_definida(senha_hash: str | None) -> bool:
    return bool(senha_hash and senha_hash.strip())


def gerar_hash_senha(senha: str) -> str:
    return password_hash.hash(senha)


def verificar_senha(senha: str, senha_hash: str) -> bool:
    if not senha or not senha_definida(senha_hash):
        return False
    try:
        return password_hash.verify(senha, senha_hash)
    except Exception:
        return False


def gerar_codigo_ativacao() -> str:
    """Gera código de ativação de uso único no formato XXXX-XXXX."""
    p1 = "".join(secrets.choice(_PIN_ALPHABET) for _ in range(4))
    p2 = "".join(secrets.choice(_PIN_ALPHABET) for _ in range(4))
    return f"{p1}-{p2}"


def normalizar_codigo_ativacao(codigo: str) -> str:
    return re.sub(r"[^A-Z0-9]", "", (codigo or "").strip().upper())


def hash_codigo_ativacao(codigo: str) -> str:
    norm = normalizar_codigo_ativacao(codigo)
    key = settings.effective_secret_key.encode("utf-8")
    return hmac.new(key, norm.encode("utf-8"), hashlib.sha256).hexdigest()


def verificar_codigo_ativacao(codigo: str, codigo_hash: str | None) -> bool:
    if not codigo or not codigo_hash:
        return False
    calc = hash_codigo_ativacao(codigo)
    return hmac.compare_digest(calc, codigo_hash)


def criar_token_sessao(
    dados: dict[str, Any],
    expires_minutes: int | None = None,
) -> tuple[str, str, datetime]:
    payload = dados.copy()
    exp_minutes = expires_minutes or settings.SESSION_EXPIRE_MINUTES
    now = datetime.now(timezone.utc)
    expire = now + timedelta(minutes=exp_minutes)
    jti = uuid.uuid4().hex
    payload.update({"exp": expire, "iat": now, "jti": jti})
    token = jwt.encode(payload, settings.effective_secret_key, algorithm=ALGORITHM)
    return token, jti, expire


def decodificar_token_sessao(token: str) -> dict[str, Any] | None:
    try:
        return jwt.decode(token, settings.effective_secret_key, algorithms=[ALGORITHM])
    except JWTError:
        return None
