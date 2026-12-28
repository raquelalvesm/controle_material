from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class Usuario(Base):
    __tablename__ = "usuarios"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    nome: Mapped[str] = mapped_column(String(150), nullable=False)
    login: Mapped[str] = mapped_column(String(100), unique=True, index=True, nullable=False)
    senha_hash: Mapped[str] = mapped_column(Text, default="", nullable=False)
    email: Mapped[str | None] = mapped_column(String(150), unique=True, index=True, nullable=True)
    # Valores aceitos: 'admin', 'operador', 'leitor'
    perfil: Mapped[str] = mapped_column(String(30), default="leitor", nullable=False)
    ativo: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)
    token_version: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    codigo_ativacao_hash: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    codigo_ativacao_expira_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    mfa_habilitado: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    mfa_secret: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    mfa_secret_pendente: Mapped[str] = mapped_column(String(128), default="", nullable=False)
    data_criacao: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
