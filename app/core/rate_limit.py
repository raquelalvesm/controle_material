from __future__ import annotations

from datetime import timedelta, timezone

from fastapi import Request
from sqlalchemy import delete, func, select

from app.core.config import settings
from app.core.timezone_utils import now_utc
from app.database.connection import SessionLocal
from app.models.tentativa_acesso import TentativaAcesso


def get_client_ip(request: Request) -> str:
    """Resolve IP real do cliente respeitando X-Forwarded-For apenas de proxies confiáveis."""
    direct_ip = request.client.host if request.client else "unknown"
    if direct_ip in settings.trusted_proxy_set:
        xff = request.headers.get("x-forwarded-for", "")
        if xff:
            first_ip = xff.split(",")[0].strip()
            if first_ip:
                return first_ip
    return direct_ip


class PersistentRateLimiter:
    """Rate limiter persistente em banco de dados (sobrevive a reinícios e funciona com múltiplos workers)."""

    def __init__(
        self,
        escopo: str,
        max_attempts_per_key: int = 5,
        max_attempts_per_ip: int = 15,
        window_seconds: int = 300,
    ) -> None:
        self.escopo = escopo
        self.max_attempts_per_key = max_attempts_per_key
        self.max_attempts_per_ip = max_attempts_per_ip
        self.window_seconds = window_seconds

    def check_allowed(self, ip: str, ident: str) -> tuple[bool, int]:
        now = now_utc()
        cutoff = now - timedelta(seconds=self.window_seconds)
        chave = f"{ip}:{ident.lower()}"

        db = SessionLocal()
        try:
            db.execute(delete(TentativaAcesso).where(TentativaAcesso.criado_em < cutoff))
            db.commit()

            key_rows = list(
                db.scalars(
                    select(TentativaAcesso.criado_em)
                    .where(
                        TentativaAcesso.escopo == self.escopo,
                        TentativaAcesso.chave == chave,
                        TentativaAcesso.criado_em >= cutoff,
                    )
                    .order_by(TentativaAcesso.criado_em.asc())
                ).all()
            )
            if len(key_rows) >= self.max_attempts_per_key:
                oldest = key_rows[0]
                if oldest.tzinfo is None:
                    oldest = oldest.replace(tzinfo=timezone.utc)
                retry = int(self.window_seconds - (now - oldest).total_seconds()) + 1
                return False, max(retry, 1)

            ip_count = db.scalar(
                select(func.count(TentativaAcesso.id)).where(
                    TentativaAcesso.escopo == self.escopo,
                    TentativaAcesso.ip == ip,
                    TentativaAcesso.criado_em >= cutoff,
                )
            ) or 0
            if ip_count >= self.max_attempts_per_ip:
                return False, self.window_seconds
            return True, 0
        finally:
            db.close()

    def record_failure(self, ip: str, ident: str) -> None:
        chave = f"{ip}:{ident.lower()}"
        db = SessionLocal()
        try:
            db.add(TentativaAcesso(escopo=self.escopo, ip=ip, chave=chave, criado_em=now_utc()))
            db.commit()
        finally:
            db.close()

    def record_success(self, ip: str, ident: str) -> None:
        chave = f"{ip}:{ident.lower()}"
        db = SessionLocal()
        try:
            db.execute(
                delete(TentativaAcesso).where(
                    TentativaAcesso.escopo == self.escopo,
                    TentativaAcesso.chave == chave,
                )
            )
            db.commit()
        finally:
            db.close()

    def clear(self) -> None:
        db = SessionLocal()
        try:
            db.execute(delete(TentativaAcesso).where(TentativaAcesso.escopo == self.escopo))
            db.commit()
        finally:
            db.close()


login_rate_limiter = PersistentRateLimiter("login", max_attempts_per_key=5, max_attempts_per_ip=15, window_seconds=300)
first_access_rate_limiter = PersistentRateLimiter("first_access", max_attempts_per_key=5, max_attempts_per_ip=15, window_seconds=300)
mfa_rate_limiter = PersistentRateLimiter("mfa", max_attempts_per_key=5, max_attempts_per_ip=15, window_seconds=300)
password_change_rate_limiter = PersistentRateLimiter("password_change", max_attempts_per_key=5, max_attempts_per_ip=15, window_seconds=300)
