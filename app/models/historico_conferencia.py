from __future__ import annotations

from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class HistoricoConferencia(Base):
    __tablename__ = "historico_conferencias"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    bem_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("bens.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    exercicio: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    situacao: Mapped[str] = mapped_column(String(100), nullable=False)
    local_esperado_id: Mapped[int] = mapped_column(Integer, nullable=False)
    local_encontrado_id: Mapped[int] = mapped_column(Integer, nullable=False)
    local_encontrado_label: Mapped[str] = mapped_column(String(220), default="", nullable=False)
    divergente: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    observacao: Mapped[str] = mapped_column(Text, default="", nullable=False)
    inspetor: Mapped[str] = mapped_column(String(150), nullable=False)
    data_conferencia: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False,
        index=True,
    )
