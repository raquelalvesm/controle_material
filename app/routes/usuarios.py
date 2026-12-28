from __future__ import annotations

import math
import re
from datetime import timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.dependencies import require_csrf, require_roles
from app.core.security import (
    gerar_codigo_ativacao,
    gerar_hash_senha,
    hash_codigo_ativacao,
    senha_definida,
    validar_forca_senha,
)
from app.core.timezone_utils import now_utc
from app.database.connection import get_db
from app.models.usuario import Usuario
from app.schemas.patrimonio import (
    UsuarioCreate,
    UsuarioLoteCriado,
    UsuarioLotePayload,
    UsuarioLoteResult,
    UsuarioOut,
    UsuarioPage,
    UsuarioUpdate,
)
from app.services.patrimonio_service import registrar_auditoria

router = APIRouter(prefix="/api/usuarios", tags=["Usuários"])

EMAIL_REGEX = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _pin_esta_ativo(u: Usuario) -> bool:
    if not u.codigo_ativacao_hash:
        return False
    exp = u.codigo_ativacao_expira_em
    if not exp:
        return True
    if exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)
    return exp > now_utc()


def _to_usuario_out(u: Usuario, codigo_plain: str | None = None) -> UsuarioOut:
    return UsuarioOut(
        id=u.id,
        nome=u.nome,
        login=u.login,
        email=u.email,
        perfil=u.perfil,
        ativo=u.ativo,
        senha_definida=senha_definida(u.senha_hash),
        pin_ativo=_pin_esta_ativo(u),
        mfa_habilitado=bool(u.mfa_habilitado),
        codigo_ativacao=codigo_plain,
        data_criacao=u.data_criacao,
    )


@router.get("", response_model=UsuarioPage)
def listar_usuarios(
    q: str = Query(default="", max_length=120),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=25, ge=1, le=200),
    db: Session = Depends(get_db),
    _admin: Usuario = Depends(require_roles("admin")),
) -> UsuarioPage:
    stmt = select(Usuario)
    if q.strip():
        like = f"%{q.strip()}%"
        stmt = stmt.where(
            or_(
                Usuario.nome.ilike(like),
                Usuario.login.ilike(like),
                Usuario.email.ilike(like),
                Usuario.perfil.ilike(like),
            )
        )

    total = int(db.scalar(select(func.count()).select_from(stmt.subquery())) or 0)
    pages = max(math.ceil(total / page_size), 1)
    safe_page = min(page, pages)

    users = list(
        db.scalars(stmt.order_by(Usuario.ativo.desc(), Usuario.id.asc()).offset((safe_page - 1) * page_size).limit(page_size)).all()
    )
    return UsuarioPage(
        items=[_to_usuario_out(u) for u in users],
        total=total,
        page=safe_page,
        page_size=page_size,
        pages=pages,
    )


@router.post(
    "",
    response_model=UsuarioOut,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
def criar_usuario_api(
    payload: UsuarioCreate,
    db: Session = Depends(get_db),
    admin: Usuario = Depends(require_roles("admin")),
) -> UsuarioOut:
    email_clean = payload.email.strip().lower()
    if not EMAIL_REGEX.match(email_clean):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Informe um e-mail institucional válido.",
        )

    login_clean = (payload.login or email_clean).strip().lower()
    senha_raw = (payload.senha or "").strip()
    codigo_plain: str | None = None
    codigo_hash = ""
    codigo_exp = None

    if senha_raw:
        erro_senha = validar_forca_senha(senha_raw)
        if erro_senha:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=erro_senha)
        senha_hash_val = gerar_hash_senha(senha_raw)
        acao_log = "Usuário cadastrado"
    else:
        senha_hash_val = ""
        codigo_plain = gerar_codigo_ativacao()
        codigo_hash = hash_codigo_ativacao(codigo_plain)
        codigo_exp = now_utc() + timedelta(hours=settings.ACTIVATION_PIN_EXPIRE_HOURS)
        acao_log = "Usuário pré-cadastrado"

    novo = Usuario(
        nome=payload.nome.strip(),
        login=login_clean,
        email=email_clean,
        senha_hash=senha_hash_val,
        perfil=payload.perfil,
        ativo=True,
        token_version=1,
        codigo_ativacao_hash=codigo_hash,
        codigo_ativacao_expira_em=codigo_exp,
    )
    db.add(novo)
    try:
        db.flush()
        registrar_auditoria(
            db,
            admin.nome,
            acao_log,
            f"'{novo.nome}' ({novo.email}) — perfil '{novo.perfil}'"
            + (" [PIN de 1º acesso emitido]" if codigo_plain else "."),
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Já existe um usuário cadastrado com este e-mail ou login.",
        )
    db.refresh(novo)
    return _to_usuario_out(novo, codigo_plain=codigo_plain)


@router.post(
    "/lote",
    response_model=UsuarioLoteResult,
    status_code=status.HTTP_201_CREATED,
    dependencies=[Depends(require_csrf)],
)
def pre_cadastrar_usuarios_lote(
    payload: UsuarioLotePayload,
    db: Session = Depends(get_db),
    admin: Usuario = Depends(require_roles("admin")),
) -> UsuarioLoteResult:
    """Pré-cadastra lista de usuários com e-mail institucional e emite PIN individual de 1º acesso."""
    criados = 0
    ignorados = 0
    erros: list[str] = []
    codigos: list[UsuarioLoteCriado] = []
    emails_lote: set[str] = set()
    expira_em = now_utc() + timedelta(hours=settings.ACTIVATION_PIN_EXPIRE_HOURS)

    for idx, item in enumerate(payload.usuarios, start=1):
        nome_clean = item.nome.strip()
        email_clean = item.email.strip().lower()

        if not EMAIL_REGEX.match(email_clean):
            erros.append(f"Linha {idx}: e-mail inválido ({item.email}).")
            continue

        if email_clean in emails_lote:
            ignorados += 1
            continue

        existente = db.scalar(
            select(Usuario.id).where(
                or_(func.lower(Usuario.email) == email_clean, func.lower(Usuario.login) == email_clean)
            )
        )
        if existente is not None:
            ignorados += 1
            continue

        pin = gerar_codigo_ativacao()
        db.add(
            Usuario(
                nome=nome_clean,
                login=email_clean,
                email=email_clean,
                senha_hash="",
                perfil=item.perfil,
                ativo=True,
                token_version=1,
                codigo_ativacao_hash=hash_codigo_ativacao(pin),
                codigo_ativacao_expira_em=expira_em,
            )
        )
        emails_lote.add(email_clean)
        codigos.append(
            UsuarioLoteCriado(
                nome=nome_clean,
                email=email_clean,
                perfil=item.perfil,
                codigo_ativacao=pin,
            )
        )
        criados += 1

    if criados > 0:
        registrar_auditoria(
            db,
            admin.nome,
            "Pré-cadastro em lote",
            f"{criados} usuário(s) pré-cadastrado(s) com PIN ({ignorados} já existente(s), {len(erros)} erro(s)).",
        )
        db.commit()

    return UsuarioLoteResult(criados=criados, ignorados=ignorados, codigos=codigos, erros=erros[:50])


@router.put("/{usuario_id}", response_model=UsuarioOut, dependencies=[Depends(require_csrf)])
def atualizar_usuario_api(
    usuario_id: int,
    payload: UsuarioUpdate,
    db: Session = Depends(get_db),
    admin: Usuario = Depends(require_roles("admin")),
) -> UsuarioOut:
    alvo = db.get(Usuario, usuario_id)
    if not alvo:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Usuário não encontrado.")

    if alvo.id == admin.id and (not payload.ativo or payload.perfil != "admin"):
        outros_admins = db.scalar(
            select(func.count(Usuario.id)).where(
                Usuario.id != admin.id,
                Usuario.perfil == "admin",
                Usuario.ativo.is_(True),
            )
        ) or 0
        if outros_admins == 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Não é possível desativar ou remover o perfil Administrador do único administrador ativo.",
            )

    revogar_sessoes = False
    codigo_plain: str | None = None

    if payload.limpar_senha:
        alvo.senha_hash = ""
        codigo_plain = gerar_codigo_ativacao()
        alvo.codigo_ativacao_hash = hash_codigo_ativacao(codigo_plain)
        alvo.codigo_ativacao_expira_em = now_utc() + timedelta(hours=settings.ACTIVATION_PIN_EXPIRE_HOURS)
        revogar_sessoes = True
    elif payload.nova_senha and payload.nova_senha.strip():
        erro_senha = validar_forca_senha(payload.nova_senha)
        if erro_senha:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=erro_senha)
        alvo.senha_hash = gerar_hash_senha(payload.nova_senha)
        alvo.codigo_ativacao_hash = ""
        alvo.codigo_ativacao_expira_em = None
        revogar_sessoes = True

    if alvo.perfil != payload.perfil or alvo.ativo != payload.ativo:
        revogar_sessoes = True

    email_clean = (payload.email or "").strip().lower() or None
    if email_clean and not EMAIL_REGEX.match(email_clean):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="E-mail institucional inválido.")

    alvo.nome = payload.nome.strip()
    alvo.email = email_clean
    alvo.perfil = payload.perfil
    alvo.ativo = payload.ativo
    if revogar_sessoes:
        alvo.token_version = int(alvo.token_version) + 1

    try:
        registrar_auditoria(
            db,
            admin.nome,
            "Usuário atualizado",
            f"Usuário '{alvo.email or alvo.login}' atualizado (perfil={alvo.perfil}, ativo={alvo.ativo})"
            + (" [novo PIN emitido]" if codigo_plain else "."),
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="O e-mail informado já está em uso por outro usuário.",
        )
    db.refresh(alvo)
    return _to_usuario_out(alvo, codigo_plain=codigo_plain)


@router.delete(
    "/{usuario_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    dependencies=[Depends(require_csrf)],
)
def remover_usuario_api(
    usuario_id: int,
    db: Session = Depends(get_db),
    admin: Usuario = Depends(require_roles("admin")),
) -> None:
    """Inativação lógica (soft delete) preservando trilha de auditoria e revogando sessões."""
    alvo = db.get(Usuario, usuario_id)
    if not alvo:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Usuário não encontrado.")

    if alvo.id == admin.id:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Você não pode desativar o próprio usuário atualmente logado.",
        )

    if alvo.perfil == "admin" and alvo.ativo:
        outros_admins = db.scalar(
            select(func.count(Usuario.id)).where(
                Usuario.id != alvo.id,
                Usuario.perfil == "admin",
                Usuario.ativo.is_(True),
            )
        ) or 0
        if outros_admins == 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Não é possível desativar o único administrador ativo do sistema.",
            )

    ident = alvo.email or alvo.login
    nome = alvo.nome
    alvo.ativo = False
    alvo.codigo_ativacao_hash = ""
    alvo.codigo_ativacao_expira_em = None
    alvo.token_version = int(alvo.token_version) + 1
    registrar_auditoria(db, admin.nome, "Usuário desativado", f"Usuário '{nome}' ({ident}) desativado (baixa lógica).")
    db.commit()
