from __future__ import annotations

from app.core.config import settings
from app.core.logging_config import logger


def autenticar_ldap(usuario: str, senha: str) -> bool:
    """Autentica credenciais em Active Directory / LDAP corporativo quando LDAP_ENABLED=true."""
    if not settings.LDAP_ENABLED or not settings.LDAP_SERVER or not senha:
        return False

    try:
        from ldap3 import ALL, Connection, Server  # type: ignore
    except ImportError:
        logger.error("LDAP_ENABLED=true, mas o pacote 'ldap3' não está instalado.")
        return False

    user_clean = usuario.strip()
    if settings.LDAP_USER_DN_TEMPLATE:
        bind_user = settings.LDAP_USER_DN_TEMPLATE.format(usuario=user_clean)
    elif settings.LDAP_BIND_DOMAIN and "@" not in user_clean and "\\" not in user_clean:
        bind_user = f"{user_clean}@{settings.LDAP_BIND_DOMAIN}"
    else:
        bind_user = user_clean

    try:
        server = Server(
            settings.LDAP_SERVER,
            port=settings.LDAP_PORT,
            use_ssl=settings.LDAP_USE_SSL,
            get_info=ALL,
            connect_timeout=5,
        )
        conn = Connection(server, user=bind_user, password=senha, auto_bind=True, receive_timeout=5)
        conn.unbind()
        return True
    except Exception as exc:
        logger.warning("Falha de autenticação LDAP para '%s': %s", user_clean, exc.__class__.__name__)
        return False
