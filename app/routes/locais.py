from __future__ import annotations

import math

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user, require_csrf, require_roles
from app.database.connection import get_db
from app.models.bem import Bem
from app.models.local_fisico import LocalFisico
from app.models.usuario import Usuario
from app.schemas.patrimonio import (
    BemOut,
    LocalFisicoCreate,
    LocalFisicoOut,
    LocalFisicoPage,
    LocalFisicoUpdate,
)
from app.services.patrimonio_service import registrar_auditoria

router = APIRouter(prefix="/api/locais", tags=["Locais Físicos"])


@router.get("", response_model=LocalFisicoPage)
def listar_locais(
    q: str = Query(default="", max_length=120),
    tipo: str = Query(default="", max_length=80),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=500),
    all_items: bool = Query(default=False, alias="all"),
    db: Session = Depends(get_db),
    _user: Usuario = Depends(get_current_user),
) -> LocalFisicoPage:
    stmt = select(LocalFisico)
    if tipo.strip():
        stmt = stmt.where(LocalFisico.tipo == tipo.strip())
    if q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                LocalFisico.codigo.ilike(like),
                LocalFisico.nome.ilike(like),
                LocalFisico.andar.ilike(like),
                LocalFisico.secretaria.ilike(like),
                LocalFisico.responsavel.ilike(like),
                LocalFisico.tipo.ilike(like),
            )
        )

    total = int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    stmt = stmt.order_by(LocalFisico.codigo.asc())

    if all_items:
        items = list(db.scalars(stmt).all())
        return LocalFisicoPage(
            items=[LocalFisicoOut.model_validate(l) for l in items],
            total=total,
            page=1,
            page_size=max(total, 1),
            pages=1,
        )

    pages = max(math.ceil(total / page_size), 1)
    safe_page = min(page, pages)
    items = list(db.scalars(stmt.offset((safe_page - 1) * page_size).limit(page_size)).all())
    return LocalFisicoPage(
        items=[LocalFisicoOut.model_validate(l) for l in items],
        total=total,
        page=safe_page,
        page_size=page_size,
        pages=pages,
    )


@router.post(
    "",
    response_model=LocalFisicoOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
def criar_local(
    payload: LocalFisicoCreate,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_roles("admin", "operador")),
) -> LocalFisico:
    codigo = payload.codigo.strip().upper()
    existente = db.scalar(select(LocalFisico).where(func.upper(LocalFisico.codigo) == codigo))
    if existente:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Já existe um local físico cadastrado com o código {codigo}.",
        )

    local = LocalFisico(
        codigo=codigo,
        nome=payload.nome.strip(),
        andar=payload.andar.strip(),
        secretaria=(payload.secretaria or payload.nome).strip(),
        tipo=(payload.tipo or "Outro").strip(),
        responsavel=payload.responsavel.strip(),
    )
    db.add(local)
    try:
        db.flush()
        registrar_auditoria(db, user.nome, "Local cadastrado", f"{local.codigo} — {local.nome} ({local.andar}).")
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Já existe um local físico cadastrado com o código {codigo}.",
        )
    db.refresh(local)
    return local


@router.put("/{local_id}", response_model=LocalFisicoOut, dependencies=[Depends(require_csrf)])
def atualizar_local(
    local_id: int,
    payload: LocalFisicoUpdate,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_roles("admin", "operador")),
) -> LocalFisico:
    local = db.get(LocalFisico, local_id)
    if not local:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Local físico não encontrado.")

    codigo = payload.codigo.strip().upper()
    local.codigo = codigo
    local.nome = payload.nome.strip()
    local.andar = payload.andar.strip()
    local.secretaria = (payload.secretaria or payload.nome).strip()
    local.tipo = (payload.tipo or "Outro").strip()
    local.responsavel = payload.responsavel.strip()

    try:
        registrar_auditoria(db, user.nome, "Local atualizado", f"{local.codigo} — {local.nome} ({local.andar}).")
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Já existe outro local físico com o código {codigo}.",
        )
    db.refresh(local)
    return local


@router.delete("/{local_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(require_csrf)])
def remover_local(
    local_id: int,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_roles("admin")),
) -> None:
    local = db.get(LocalFisico, local_id)
    if not local:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Local físico não encontrado.")

    vinculados = db.scalar(
        select(func.count(Bem.id)).where(
            Bem.ativo.is_(True),
            or_(Bem.local_esperado_id == local_id, Bem.local_encontrado_id == local_id),
        )
    ) or 0
    if vinculados > 0:
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Não é possível remover {local.codigo}: há {vinculados} bem(ns) vinculado(s).",
        )

    codigo, nome = local.codigo, local.nome
    try:
        db.delete(local)
        registrar_auditoria(db, user.nome, "Local removido", f"{codigo} — {nome}.")
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"Não é possível remover {codigo}: há bens vinculados a este local.",
        )


@router.get("/{local_id}/bens", response_model=dict[str, list[BemOut]])
def listar_bens_do_local(
    local_id: int,
    db: Session = Depends(get_db),
    _user: Usuario = Depends(get_current_user),
) -> dict[str, list[BemOut]]:
    local = db.get(LocalFisico, local_id)
    if not local:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Local físico não encontrado.")

    esperados = list(
        db.scalars(
            select(Bem).where(Bem.ativo.is_(True), Bem.local_esperado_id == local_id).order_by(Bem.tombo.asc())
        ).all()
    )
    encontrados_de_outros = list(
        db.scalars(
            select(Bem)
            .where(
                Bem.ativo.is_(True),
                Bem.local_encontrado_id == local_id,
                Bem.local_esperado_id != local_id,
            )
            .order_by(Bem.tombo.asc())
        ).all()
    )
    return {
        "esperados": [BemOut.model_validate(b) for b in esperados],
        "encontrados_de_outros": [BemOut.model_validate(b) for b in encontrados_de_outros],
    }
