from __future__ import annotations

from collections.abc import Generator

from sqlalchemy import create_engine, event, inspect, text
from sqlalchemy.orm import Session, sessionmaker

from app.core.config import DATA_DIR, settings

if not settings.DATABASE_URL or not settings.DATABASE_URL.strip():
    raise ValueError(
        "DATABASE_URL não foi configurada no arquivo .env. "
        "Configure a conexão PostgreSQL (ex: postgresql+psycopg://USUARIO:SENHA@SERVIDOR:5432/controle_material_permanente)."
    )

is_sqlite = settings.is_sqlite

if is_sqlite:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    engine = create_engine(
        settings.DATABASE_URL,
        connect_args={"check_same_thread": False, "timeout": 15},
        echo=False,
    )

    @event.listens_for(engine, "connect")
    def _set_sqlite_pragma(dbapi_connection, _connection_record) -> None:
        cursor = dbapi_connection.cursor()
        cursor.execute("PRAGMA foreign_keys=ON")
        cursor.execute("PRAGMA journal_mode=WAL")
        cursor.execute("PRAGMA busy_timeout=5000")
        cursor.close()
else:
    engine = create_engine(
        settings.DATABASE_URL,
        pool_pre_ping=True,
        pool_recycle=3600,
        echo=False,
    )

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine,
)


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def ensure_schema_compatibility(force: bool = False) -> None:
    """Garante compatibilidade do schema.

    No PostgreSQL, o schema é gerenciado via Alembic (`alembic upgrade head`) por padrão,
    preservando integralmente o banco compartilhado `controle_material_permanente`.
    Só executa DDL automático se for SQLite, se `AUTO_CREATE_SCHEMA=true` ou se `force=True`.
    """
    if not is_sqlite and not settings.AUTO_CREATE_SCHEMA and not force:
        return

    from app.database.base import Base
    import app.models  # noqa: F401

    Base.metadata.create_all(bind=engine)
    insp = inspect(engine)

    bool_false = "0" if is_sqlite else "FALSE"
    bool_true = "1" if is_sqlite else "TRUE"
    ts_type = "TIMESTAMP" if is_sqlite else "TIMESTAMPTZ"

    with engine.begin() as conn:
        if insp.has_table("usuarios"):
            u_cols = {c["name"] for c in insp.get_columns("usuarios")}
            if "token_version" not in u_cols:
                conn.execute(text("ALTER TABLE usuarios ADD COLUMN token_version INTEGER NOT NULL DEFAULT 1"))
            if "codigo_ativacao_hash" not in u_cols:
                conn.execute(text("ALTER TABLE usuarios ADD COLUMN codigo_ativacao_hash VARCHAR(128) NOT NULL DEFAULT ''"))
            if "codigo_ativacao_expira_em" not in u_cols:
                conn.execute(text(f"ALTER TABLE usuarios ADD COLUMN codigo_ativacao_expira_em {ts_type}"))
            if "mfa_habilitado" not in u_cols:
                conn.execute(text(f"ALTER TABLE usuarios ADD COLUMN mfa_habilitado BOOLEAN NOT NULL DEFAULT {bool_false}"))
            if "mfa_secret" not in u_cols:
                conn.execute(text("ALTER TABLE usuarios ADD COLUMN mfa_secret VARCHAR(128) NOT NULL DEFAULT ''"))
            if "mfa_secret_pendente" not in u_cols:
                conn.execute(text("ALTER TABLE usuarios ADD COLUMN mfa_secret_pendente VARCHAR(128) NOT NULL DEFAULT ''"))

        if insp.has_table("bens"):
            b_cols = {c["name"] for c in insp.get_columns("bens")}
            if "versao" not in b_cols:
                conn.execute(text("ALTER TABLE bens ADD COLUMN versao INTEGER NOT NULL DEFAULT 1"))
            if "ativo" not in b_cols:
                conn.execute(text(f"ALTER TABLE bens ADD COLUMN ativo BOOLEAN NOT NULL DEFAULT {bool_true}"))
            if "excluido_em" not in b_cols:
                conn.execute(text(f"ALTER TABLE bens ADD COLUMN excluido_em {ts_type}"))

        if insp.has_table("auditoria"):
            a_cols = {c["name"] for c in insp.get_columns("auditoria")}
            if "ip_origem" not in a_cols:
                conn.execute(text("ALTER TABLE auditoria ADD COLUMN ip_origem VARCHAR(64) NOT NULL DEFAULT ''"))
            if "user_agent" not in a_cols:
                conn.execute(text("ALTER TABLE auditoria ADD COLUMN user_agent VARCHAR(255) NOT NULL DEFAULT ''"))
            if "hash_anterior" not in a_cols:
                conn.execute(text("ALTER TABLE auditoria ADD COLUMN hash_anterior VARCHAR(64) NOT NULL DEFAULT ''"))
            if "hash_registro" not in a_cols:
                conn.execute(text("ALTER TABLE auditoria ADD COLUMN hash_registro VARCHAR(64) NOT NULL DEFAULT ''"))
