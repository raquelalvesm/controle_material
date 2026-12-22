
from sqlalchemy import Boolean, DateTime, Integer, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base
from sqlalchemy import Text


class Usuario(Base):
    __tablename__ = "usuarios"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)

    nome: Mapped[str] = mapped_column(String(150), nullable=False)

    login: Mapped[str] = mapped_column(
        String(100),
        unique=True,
        index=True,
        nullable=False
    )
    senha_hash: Mapped[str] = mapped_column(
        Text, nullable=False
        )
    email: Mapped[str | None] = mapped_column(
        String(150),
        unique=True,
        nullable=True
    )

    perfil: Mapped[str] = mapped_column(
        String(30),
        default="Consulta",
        nullable=False
    )

    ativo: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        nullable=False
    )

    data_criacao = mapped_column(
        DateTime(timezone=True),
        server_default=func.now(),
        nullable=False
    )
