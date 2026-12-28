from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class LocalFisico(Base):
    __tablename__ = "locais_fisicos"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    codigo: Mapped[str] = mapped_column(String(40), unique=True, index=True, nullable=False)
    nome: Mapped[str] = mapped_column(String(180), nullable=False)
    andar: Mapped[str] = mapped_column(String(120), nullable=False)
    secretaria: Mapped[str] = mapped_column(String(180), default="", nullable=False)
    tipo: Mapped[str] = mapped_column(String(80), default="Outro", nullable=False, index=True)
    responsavel: Mapped[str] = mapped_column(String(150), nullable=False)
    criado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
    )
    atualizado_em: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        onupdate=func.now(),
        nullable=False,
    )
