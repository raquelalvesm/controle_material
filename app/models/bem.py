from __future__ import annotations

from datetime import datetime
from decimal import Decimal

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, Numeric, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base
from app.models.local_fisico import LocalFisico


class Bem(Base):
    __tablename__ = "bens"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    tombo: Mapped[str] = mapped_column(String(60), unique=True, index=True, nullable=False)
    descricao: Mapped[str] = mapped_column(String(255), nullable=False)
    categoria: Mapped[str] = mapped_column(String(100), nullable=False)
    serie: Mapped[str] = mapped_column(String(120), default="", nullable=False)
    valor: Mapped[Decimal] = mapped_column(Numeric(14, 2), default=Decimal("0.00"), nullable=False)

    local_esperado_id: Mapped[int] = mapped_column(
        Integer,
        ForeignKey("locais_fisicos.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    responsavel: Mapped[str] = mapped_column(String(150), default="", nullable=False)

    conferido: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False, index=True)
    situacao: Mapped[str] = mapped_column(String(100), default="", nullable=False, index=True)
    local_encontrado_id: Mapped[int | None] = mapped_column(
        Integer,
        ForeignKey("locais_fisicos.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    andar_secretaria_inspecionada: Mapped[str] = mapped_column(String(255), default="", nullable=False)
    observacao: Mapped[str] = mapped_column(Text, default="", nullable=False)
    data_conferencia: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    inspetor: Mapped[str] = mapped_column(String(150), default="", nullable=False)

    # Controle de concorrência otimista e baixa lógica (soft delete)
    versao: Mapped[int] = mapped_column(Integer, default=1, nullable=False)
    ativo: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False, index=True)
    excluido_em: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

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

    local_esperado: Mapped[LocalFisico] = relationship(
        "LocalFisico",
        foreign_keys=[local_esperado_id],
        lazy="joined",
    )
    local_encontrado: Mapped[LocalFisico | None] = relationship(
        "LocalFisico",
        foreign_keys=[local_encontrado_id],
        lazy="joined",
    )
