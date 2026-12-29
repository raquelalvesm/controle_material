from __future__ import annotations

import math
from decimal import Decimal

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.dependencies import get_current_user, require_csrf, require_roles
from app.core.timezone_utils import current_year_local, format_dt_br, now_utc
from app.database.connection import get_db
from app.models.bem import Bem
from app.models.historico_conferencia import HistoricoConferencia
from app.models.local_fisico import LocalFisico
from app.models.usuario import Usuario
from app.schemas.patrimonio import (
    BemCreate,
    BemLotePayload,
    BemLoteResult,
    BemOut,
    BemPage,
    BemUpdate,
    ConferenciaPayload,
    HistoricoConferenciaOut,
)
from app.services.patrimonio_service import (
    SITUACOES_AVARIA,
    format_andar_secretaria,
    format_local_display,
    normalizar_tombo,
    registrar_auditoria,
)
from app.services.patrimonio_service import consultar_patrimonio


router = APIRouter(prefix="/api/bens", tags=["Bens Patrimoniais"])


@router.get("", response_model=BemPage)
def listar_bens(
    q: str = Query(default="", max_length=150),
    status_filter: str = Query(default="", alias="status", max_length=30),
    local_id: int | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    db: Session = Depends(get_db),
    _user: Usuario = Depends(get_current_user),
) -> BemPage:
    stmt = select(Bem).where(Bem.ativo.is_(True))

    if local_id is not None:
        stmt = stmt.where(or_(Bem.local_esperado_id == local_id, Bem.local_encontrado_id == local_id))

    st = status_filter.strip().lower()
    if st == "pendentes":
        stmt = stmt.where(Bem.conferido.is_(False))
    elif st == "conferidos":
        stmt = stmt.where(Bem.conferido.is_(True))
    elif st == "divergencias":
        stmt = stmt.where(
            Bem.conferido.is_(True),
            Bem.local_encontrado_id.is_not(None),
            Bem.local_encontrado_id != Bem.local_esperado_id,
        )
    elif st == "avarias":
        stmt = stmt.where(Bem.conferido.is_(True), Bem.situacao.in_(SITUACOES_AVARIA))

    if q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Bem.tombo.ilike(like),
                Bem.descricao.ilike(like),
                Bem.categoria.ilike(like),
                Bem.serie.ilike(like),
                Bem.responsavel.ilike(like),
            )
        )

    total = int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    pages = max(math.ceil(total / page_size), 1)
    safe_page = min(page, pages)

    items = list(
        db.scalars(stmt.order_by(Bem.id.desc()).offset((safe_page - 1) * page_size).limit(page_size)).all()
    )
    return BemPage(
        items=[BemOut.model_validate(b) for b in items],
        total=total,
        page=safe_page,
        page_size=page_size,
        pages=pages,
    )


@router.get("/buscar", response_model=BemOut)
def buscar_bem_por_tombo(
    tombo: str = Query(..., min_length=1, max_length=60),
    db: Session = Depends(get_db),
    _user: Usuario = Depends(get_current_user),
) -> Bem:
    raw = tombo.strip().upper()
    norm = normalizar_tombo(raw)

    bem = db.scalar(
        select(Bem).where(
            Bem.ativo.is_(True),
            (func.upper(Bem.tombo) == raw) | (func.upper(Bem.tombo) == norm),
        )
    )
    if not bem:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Tombo {norm} não encontrado na base.",
        )
    return bem


@router.post(
    "",
    response_model=BemOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
def criar_bem(
    payload: BemCreate,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_roles("admin", "operador")),
) -> Bem:
    tombo = normalizar_tombo(payload.tombo)
    if not tombo:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Número do tombo inválido.")

    local_esp = db.get(LocalFisico, payload.local_esperado_id)
    if not local_esp:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Local esperado informado não existe.",
        )

    bem = Bem(
        tombo=tombo,
        descricao=payload.descricao.strip(),
        categoria=payload.categoria.strip(),
        serie=payload.serie.strip(),
        valor=Decimal(payload.valor).quantize(Decimal("0.01")),
        local_esperado_id=local_esp.id,
        responsavel=payload.responsavel.strip(),
        conferido=False,
        versao=1,
        ativo=True,
    )
    db.add(bem)
    try:
        db.flush()
        registrar_auditoria(db, user.nome, "Bem cadastrado", f"{bem.tombo} — {bem.descricao}.")
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"O tombo {tombo} já está cadastrado.",
        )
    db.refresh(bem)
    return bem


@router.post(
    "/lote",
    response_model=BemLoteResult,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
def importar_bens_lote(
    payload: BemLotePayload,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_roles("admin", "operador")),
) -> BemLoteResult:
    """Importa bens patrimoniais em lote associando cada item ao código do Local Físico."""
    locais = list(db.scalars(select(LocalFisico)).all())
    local_by_code = {l.codigo.strip().upper(): l.id for l in locais}
    tombos_existentes = {t.upper() for t in db.scalars(select(Bem.tombo)).all()}

    criados = 0
    ignorados = 0
    erros: list[str] = []

    for idx, item in enumerate(payload.bens, start=1):
        tombo = normalizar_tombo(item.tombo)
        if not tombo:
            erros.append(f"Linha {idx}: tombo inválido.")
            continue
        if tombo in tombos_existentes:
            ignorados += 1
            continue

        loc_id = local_by_code.get(item.local_codigo.strip().upper())
        if loc_id is None:
            erros.append(f"Linha {idx} ({tombo}): local '{item.local_codigo}' não encontrado.")
            continue

        db.add(
            Bem(
                tombo=tombo,
                descricao=item.descricao.strip(),
                categoria=(item.categoria or "Outros").strip(),
                serie=item.serie.strip(),
                valor=Decimal(item.valor).quantize(Decimal("0.01")),
                local_esperado_id=loc_id,
                responsavel=item.responsavel.strip(),
                conferido=False,
                versao=1,
                ativo=True,
            )
        )
        tombos_existentes.add(tombo)
        criados += 1

    if criados > 0:
        registrar_auditoria(
            db,
            user.nome,
            "Importação de bens em lote",
            f"{criados} bem(ns) importado(s) ({ignorados} já existente(s), {len(erros)} erro(s)).",
        )
        db.commit()

    return BemLoteResult(criados=criados, ignorados=ignorados, erros=erros[:50])


@router.put("/{bem_id}", response_model=BemOut, dependencies=[Depends(require_csrf)])
def atualizar_bem(
    bem_id: int,
    payload: BemUpdate,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_roles("admin", "operador")),
) -> Bem:
    bem = db.get(Bem, bem_id)
    if not bem or not bem.ativo:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bem não encontrado.")

    if payload.versao_esperada is not None and int(bem.versao) != int(payload.versao_esperada):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Este bem foi modificado por outro operador. Recarregue os dados antes de salvar.",
        )

    tombo = normalizar_tombo(payload.tombo)
    if not tombo:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Número do tombo inválido.")

    local_esp = db.get(LocalFisico, payload.local_esperado_id)
    if not local_esp:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Local esperado informado não existe.",
        )

    bem.tombo = tombo
    bem.descricao = payload.descricao.strip()
    bem.categoria = payload.categoria.strip()
    bem.serie = payload.serie.strip()
    bem.valor = Decimal(payload.valor).quantize(Decimal("0.01"))
    bem.local_esperado_id = local_esp.id
    bem.responsavel = payload.responsavel.strip()
    bem.versao = int(bem.versao) + 1

    try:
        registrar_auditoria(db, user.nome, "Bem atualizado", f"{bem.tombo} — {bem.descricao}.")
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail=f"O tombo {tombo} já está em uso por outro bem.",
        )
    db.refresh(bem)
    return bem


@router.post("/{bem_id}/conferencia", response_model=BemOut, dependencies=[Depends(require_csrf)])
def registrar_conferencia(
    bem_id: int,
    payload: ConferenciaPayload,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_roles("admin", "operador")),
) -> Bem:
    bem = db.get(Bem, bem_id)
    if not bem or not bem.ativo:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bem não encontrado.")

    if payload.versao_esperada is not None and int(bem.versao) != int(payload.versao_esperada):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Este bem foi conferido ou alterado por outro operador. Recarregue antes de salvar.",
        )

    local_enc = db.get(LocalFisico, payload.local_encontrado_id)
    if not local_enc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Local encontrado informado não existe.",
        )

    now = now_utc()
    divergente = local_enc.id != bem.local_esperado_id

    bem.conferido = True
    bem.situacao = payload.situacao
    bem.local_encontrado_id = local_enc.id
    bem.andar_secretaria_inspecionada = format_andar_secretaria(local_enc)
    bem.observacao = payload.observacao.strip()
    bem.data_conferencia = now
    bem.inspetor = user.nome
    bem.versao = int(bem.versao) + 1

    db.add(
        HistoricoConferencia(
            bem_id=bem.id,
            exercicio=current_year_local(),
            situacao=payload.situacao,
            local_esperado_id=bem.local_esperado_id,
            local_encontrado_id=local_enc.id,
            local_encontrado_label=f"{local_enc.codigo} — {format_local_display(local_enc)}",
            divergente=divergente,
            observacao=bem.observacao,
            inspetor=user.nome,
            data_conferencia=now,
        )
    )

    div_flag = " [DIVERGÊNCIA DE LOCAL]" if divergente else ""
    registrar_auditoria(
        db,
        user.nome,
        "Conferência salva",
        f"{bem.tombo} — {bem.situacao} em {local_enc.nome}{div_flag}.",
    )
    db.commit()
    db.refresh(bem)
    return bem


@router.post("/{bem_id}/desfazer-conferencia", response_model=BemOut, dependencies=[Depends(require_csrf)])
def desfazer_conferencia(
    bem_id: int,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_roles("admin", "operador")),
) -> Bem:
    bem = db.get(Bem, bem_id)
    if not bem or not bem.ativo:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bem não encontrado.")

    bem.conferido = False
    bem.situacao = ""
    bem.local_encontrado_id = None
    bem.andar_secretaria_inspecionada = ""
    bem.observacao = ""
    bem.data_conferencia = None
    bem.inspetor = ""
    bem.versao = int(bem.versao) + 1

    registrar_auditoria(db, user.nome, "Conferência estornada", f"{bem.tombo} revertido para Pendente.")
    db.commit()
    db.refresh(bem)
    return bem


@router.get("/{bem_id}/historico", response_model=list[HistoricoConferenciaOut])
def listar_historico_conferencias(
    bem_id: int,
    db: Session = Depends(get_db),
    _user: Usuario = Depends(get_current_user),
) -> list[HistoricoConferenciaOut]:
    bem = db.get(Bem, bem_id)
    if not bem or not bem.ativo:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bem não encontrado.")

    rows = list(
        db.scalars(
            select(HistoricoConferencia)
            .where(HistoricoConferencia.bem_id == bem_id)
            .order_by(HistoricoConferencia.id.desc())
            .limit(50)
        ).all()
    )
    return [
        HistoricoConferenciaOut(
            id=r.id,
            exercicio=r.exercicio,
            situacao=r.situacao,
            local_encontrado_label=r.local_encontrado_label,
            divergente=r.divergente,
            observacao=r.observacao,
            inspetor=r.inspetor,
            data_conferencia=format_dt_br(r.data_conferencia),
        )
        for r in rows
    ]


@router.delete("/{bem_id}", status_code=status.HTTP_204_NO_CONTENT, dependencies=[Depends(require_csrf)])
def remover_bem(
    bem_id: int,
    db: Session = Depends(get_db),
    user: Usuario = Depends(require_roles("admin")),
) -> None:
    """Baixa lógica (soft delete) preservando integridade de auditoria e histórico."""
    bem = db.get(Bem, bem_id)
    if not bem or not bem.ativo:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Bem não encontrado.")

    bem.ativo = False
    bem.excluido_em = now_utc()
    bem.versao = int(bem.versao) + 1
    registrar_auditoria(db, user.nome, "Bem baixado", f"{bem.tombo} — {bem.descricao} (baixa lógica).")
    db.commit()


@router.get("/consulta-oracle")
def consultar_oracle(
    tombo: int = Query(..., gt=0),
    _user: Usuario = Depends(get_current_user),
):
    try:
        resultado = consultar_patrimonio(tombo)

        if resultado is None:
            raise HTTPException(
                status_code=404,
                detail=f"Patrimônio {tombo} não encontrado no Oracle."
            )

        return resultado

    except HTTPException:
        raise
    except Exception:
        raise HTTPException(
            status_code=500,
            detail="Erro ao consultar o banco Oracle."
        )