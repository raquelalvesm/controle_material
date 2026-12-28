from __future__ import annotations

from datetime import datetime

from sqlalchemy import DateTime, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class Auditoria(Base):
    __tablename__ = "auditoria"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )
    autor: Mapped[str] = mapped_column(String(150), nullable=False)
    acao: Mapped[str] = mapped_column(String(120), nullable=False, index=True)
    detalhe: Mapped[str] = mapped_column(Text, nullable=False)
    ip_origem: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    user_agent: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    hash_anterior: Mapped[str] = mapped_column(String(64), default="", nullable=False)
    hash_registro: Mapped[str] = mapped_column(String(64), default="", nullable=False, index=True)
