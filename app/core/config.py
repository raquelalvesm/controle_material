from __future__ import annotations

import os
import secrets
from functools import lru_cache
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

BASE_DIR = Path(__file__).resolve().parent.parent.parent
DATA_DIR = BASE_DIR / "data"
SECRET_FILE = DATA_DIR / ".secret_key"


@lru_cache(maxsize=1)
def _resolve_secret_key(env_secret: str) -> str:
    """Resolve e mantém em cache a chave secreta de assinatura JWT/CSRF."""
    if env_secret and len(env_secret.strip()) >= 32:
        return env_secret.strip()

    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if SECRET_FILE.exists():
        stored = SECRET_FILE.read_text(encoding="utf-8").strip()
        if len(stored) >= 32:
            return stored

    generated = secrets.token_urlsafe(48)
    SECRET_FILE.write_text(generated, encoding="utf-8")
    try:
        os.chmod(SECRET_FILE, 0o600)
    except OSError:
        pass
    return generated


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=str(BASE_DIR / ".env"),
        env_file_encoding="utf-8",
        extra="ignore",
    )

    APP_NAME: str = "PatrimônioOS — Controle de Material Permanente"
    DATABASE_URL: str = ""
    AUTO_CREATE_SCHEMA: bool = False
    SECRET_KEY: str = ""
    SESSION_EXPIRE_MINUTES: int = 480
    COOKIE_SECURE: bool = False
    SESSION_COOKIE_NAME: str = "patrimonio_os_session"
    FIRST_ACCESS_COOKIE_NAME: str = "patrimonio_os_first_access"
    MFA_COOKIE_NAME: str = "patrimonio_os_mfa_pending"
    CSRF_COOKIE_NAME: str = "patrimonio_os_csrf"
    ENABLE_DOCS: bool = False
    MAX_BACKUP_MB: int = 10
    TRUSTED_PROXIES: str = "127.0.0.1,::1"
    ACTIVATION_PIN_EXPIRE_HOURS: int = 72
    REQUIRE_MFA_FOR_ADMIN: bool = False

    # Autenticação corporativa opcional via LDAP / Active Directory
    LDAP_ENABLED: bool = False
    LDAP_SERVER: str = ""
    LDAP_PORT: int = 636
    LDAP_USE_SSL: bool = True
    LDAP_BIND_DOMAIN: str = ""
    LDAP_USER_DN_TEMPLATE: str = ""

    # Encaminhamento opcional de logs de auditoria para SIEM (Syslog UDP)
    SIEM_SYSLOG_HOST: str = ""
    SIEM_SYSLOG_PORT: int = 514

    ORACLE_USER: str | None = None
    ORACLE_PASSWORD: str | None = None
    ORACLE_DSN: str | None = None

    @property
    def is_sqlite(self) -> bool:
        return self.DATABASE_URL.strip().lower().startswith("sqlite")

    @property
    def is_postgresql(self) -> bool:
        url = self.DATABASE_URL.strip().lower()
        return url.startswith("postgresql") or url.startswith("postgres")

    @property
    def trusted_proxy_set(self) -> set[str]:
        return {p.strip() for p in self.TRUSTED_PROXIES.split(",") if p.strip()}

    @property
    def effective_secret_key(self) -> str:
        return _resolve_secret_key(self.SECRET_KEY)


settings = Settings()
