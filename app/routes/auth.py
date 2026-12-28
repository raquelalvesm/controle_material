from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path

from fastapi import APIRouter, Depends, Form, HTTPException, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates
from sqlalchemy import delete, func, or_, select
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.csrf import (
    generate_csrf_token,
    get_or_create_csrf_token,
    set_csrf_cookie,
    verify_csrf_form,
)
from app.core.dependencies import (
    get_current_user,
    get_optional_user,
    normalizar_perfil,
    require_csrf,
)
from app.core.ldap_auth import autenticar_ldap
from app.core.logging_config import logger
from app.core.rate_limit import (
    first_access_rate_limiter,
    get_client_ip,
    login_rate_limiter,
    mfa_rate_limiter,
    password_change_rate_limiter,
)
from app.core.security import (
    criar_token_sessao,
    decodificar_token_sessao,
    gerar_hash_senha,
    senha_definida,
    validar_forca_senha,
    verificar_codigo_ativacao,
    verificar_senha,
)
from app.core.timezone_utils import now_utc
from app.core.totp import gerar_segredo_totp, gerar_uri_totp, verificar_codigo_totp
from app.database.connection import get_db
from app.models.token_revogado import TokenRevogado
from app.models.usuario import Usuario
from app.schemas.patrimonio import (
    AlterarSenhaPayload,
    MfaAtivarPayload,
    MfaDesativarPayload,
    MfaSetupOut,
    UsuarioMe,
)
from app.services.patrimonio_service import registrar_auditoria

router = APIRouter(tags=["Autenticação"])

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

PERFIL_LABELS = {
    "admin": "Administrador",
    "operador": "Operador",
    "leitor": "Leitor",
}


def _ua(request: Request) -> str:
    return (request.headers.get("user-agent") or "")[:255]


def _set_session_and_csrf_cookies(response: RedirectResponse, user: Usuario) -> None:
    token, _jti, _exp = criar_token_sessao(
        {
            "sub": str(user.id),
            "perfil": normalizar_perfil(user.perfil),
            "tv": int(user.token_version),
        }
    )
    response.set_cookie(
        key=settings.SESSION_COOKIE_NAME,
        value=token,
        httponly=True,
        samesite="lax",
        secure=settings.COOKIE_SECURE,
        max_age=settings.SESSION_EXPIRE_MINUTES * 60,
        path="/",
    )
    set_csrf_cookie(response, generate_csrf_token())


def _set_scoped_cookie(response: RedirectResponse, cookie_name: str, purpose: str, user: Usuario, minutes: int) -> None:
    token, _jti, _exp = criar_token_sessao(
        {"sub": str(user.id), "purpose": purpose, "tv": int(user.token_version)},
        expires_minutes=minutes,
    )
    response.set_cookie(
        key=cookie_name,
        value=token,
        httponly=True,
        samesite="lax",
        secure=settings.COOKIE_SECURE,
        max_age=minutes * 60,
        path="/",
    )


def _get_scoped_user(request: Request, db: Session, cookie_name: str, purpose: str) -> Usuario | None:
    token = request.cookies.get(cookie_name)
    if not token:
        return None
    payload = decodificar_token_sessao(token)
    if not payload or payload.get("purpose") != purpose or "sub" not in payload:
        return None
    try:
        user_id = int(payload["sub"])
    except (TypeError, ValueError):
        return None
    user = db.get(Usuario, user_id)
    if not user or not user.ativo:
        return None
    if int(payload.get("tv", -1)) != int(user.token_version):
        return None
    return user


def _has_any_user(db: Session) -> bool:
    return (db.scalar(select(func.count(Usuario.id))) or 0) > 0


@router.get("/setup", response_class=HTMLResponse)
def setup_page(request: Request, db: Session = Depends(get_db)):
    if _has_any_user(db):
        return RedirectResponse(url="/login", status_code=status.HTTP_303_SEE_OTHER)
    csrf_token, _ = get_or_create_csrf_token(request)
    resp = templates.TemplateResponse(
        request=request,
        name="setup.html",
        context={"erro": None, "app_name": settings.APP_NAME, "csrf_token": csrf_token},
    )
    set_csrf_cookie(resp, csrf_token)
    return resp


@router.post("/setup", response_class=HTMLResponse)
def setup_submit(
    request: Request,
    nome: str = Form(...),
    login: str = Form(...),
    email: str = Form(""),
    senha: str = Form(...),
    confirmar_senha: str = Form(...),
    csrf_token: str = Form(""),
    db: Session = Depends(get_db),
):
    if _has_any_user(db):
        return RedirectResponse(url="/login", status_code=status.HTTP_303_SEE_OTHER)

    verify_csrf_form(request, csrf_token)

    nome_clean = nome.strip()
    login_clean = login.strip().lower()
    email_clean = email.strip().lower() or (login_clean if "@" in login_clean else None)

    erro = None
    if not nome_clean or not login_clean:
        erro = "Preencha nome completo e e-mail/usuário."
    elif senha != confirmar_senha:
        erro = "As senhas informadas não conferem."
    else:
        erro = validar_forca_senha(senha)

    if erro:
        resp = templates.TemplateResponse(
            request=request,
            name="setup.html",
            context={"erro": erro, "app_name": settings.APP_NAME, "csrf_token": csrf_token},
            status_code=status.HTTP_400_BAD_REQUEST,
        )
        set_csrf_cookie(resp, csrf_token)
        return resp

    admin = Usuario(
        nome=nome_clean,
        login=login_clean,
        email=email_clean,
        senha_hash=gerar_hash_senha(senha),
        perfil="admin",
        ativo=True,
        token_version=1,
    )
    db.add(admin)
    db.flush()
    registrar_auditoria(
        db,
        nome_clean,
        "Configuração inicial",
        f"Administrador '{login_clean}' criado.",
        ip_origem=get_client_ip(request),
        user_agent=_ua(request),
    )
    db.commit()

    resp = RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)
    _set_session_and_csrf_cookies(resp, admin)
    return resp


@router.get("/login", response_class=HTMLResponse)
def login_page(
    request: Request,
    current_user: Usuario | None = Depends(get_optional_user),
):
    if current_user:
        return RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)
    csrf_token, _ = get_or_create_csrf_token(request)
    resp = templates.TemplateResponse(
        request=request,
        name="login.html",
        context={"erro": None, "app_name": settings.APP_NAME, "csrf_token": csrf_token},
    )
    set_csrf_cookie(resp, csrf_token)
    return resp


@router.post("/login", response_class=HTMLResponse)
def login_submit(
    request: Request,
    usuario: str = Form(...),
    senha: str = Form(""),
    csrf_token: str = Form(""),
    db: Session = Depends(get_db),
):
    verify_csrf_form(request, csrf_token)

    ip = get_client_ip(request)
    ua = _ua(request)
    ident = usuario.strip().lower()

    allowed, retry_after = login_rate_limiter.check_allowed(ip, ident)
    if not allowed:
        logger.warning("Rate limit de login acionado para ip=%s ident=%s", ip, ident)
        resp = templates.TemplateResponse(
            request=request,
            name="login.html",
            context={
                "erro": f"Muitas tentativas inválidas. Aguarde {retry_after} segundos para tentar novamente.",
                "app_name": settings.APP_NAME,
                "csrf_token": csrf_token,
            },
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        )
        set_csrf_cookie(resp, csrf_token)
        return resp

    if not _has_any_user(db):
        resp = templates.TemplateResponse(
            request=request,
            name="login.html",
            context={
                "erro": "Nenhum usuário cadastrado. Execute criar_usuario.py ou acesse /setup para criar o administrador.",
                "app_name": settings.APP_NAME,
                "csrf_token": csrf_token,
            },
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
        set_csrf_cookie(resp, csrf_token)
        return resp

    user = db.scalar(
        select(Usuario).where(
            or_(func.lower(Usuario.email) == ident, func.lower(Usuario.login) == ident)
        )
    )

    if not user or not user.ativo:
        login_rate_limiter.record_failure(ip, ident)
        resp = templates.TemplateResponse(
            request=request,
            name="login.html",
            context={
                "erro": "E-mail institucional não autorizado ou senha inválida.",
                "app_name": settings.APP_NAME,
                "csrf_token": csrf_token,
            },
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
        set_csrf_cookie(resp, csrf_token)
        return resp

    # Se LDAP estiver ativo, tenta autenticar via AD/LDAP; caso contrário, usa fluxo local (1º acesso + Argon2)
    autenticado = False
    metodo = "local"
    if settings.LDAP_ENABLED:
        if senha and autenticar_ldap(user.email or user.login, senha):
            autenticado = True
            metodo = "LDAP/AD"
        elif senha and verificar_senha(senha, user.senha_hash):
            autenticado = True
            metodo = "local-fallback"
    else:
        if not senha_definida(user.senha_hash):
            login_rate_limiter.record_success(ip, ident)
            resp = RedirectResponse(url="/primeiro-acesso", status_code=status.HTTP_303_SEE_OTHER)
            _set_scoped_cookie(resp, settings.FIRST_ACCESS_COOKIE_NAME, "definir_senha", user, minutes=10)
            set_csrf_cookie(resp, generate_csrf_token())
            return resp
        if senha and verificar_senha(senha, user.senha_hash):
            autenticado = True

    if not autenticado:
        login_rate_limiter.record_failure(ip, ident)
        erro_msg = "Informe sua senha para acessar o sistema." if not senha else "E-mail institucional não autorizado ou senha inválida."
        resp = templates.TemplateResponse(
            request=request,
            name="login.html",
            context={"erro": erro_msg, "app_name": settings.APP_NAME, "csrf_token": csrf_token},
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
        set_csrf_cookie(resp, csrf_token)
        return resp

    login_rate_limiter.record_success(ip, ident)

    # Se MFA (2FA TOTP) estiver habilitado na conta, exige 2º fator antes da sessão completa
    if user.mfa_habilitado and user.mfa_secret:
        resp = RedirectResponse(url="/mfa", status_code=status.HTTP_303_SEE_OTHER)
        _set_scoped_cookie(resp, settings.MFA_COOKIE_NAME, "mfa_verify", user, minutes=5)
        set_csrf_cookie(resp, generate_csrf_token())
        return resp

    registrar_auditoria(
        db,
        user.nome,
        "Acesso ao sistema",
        f"Login ({metodo}) realizado por '{user.email or user.login}'.",
        ip_origem=ip,
        user_agent=ua,
    )
    db.commit()

    resp = RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)
    _set_session_and_csrf_cookies(resp, user)
    return resp


@router.get("/mfa", response_class=HTMLResponse)
def mfa_page(request: Request, db: Session = Depends(get_db)):
    user = _get_scoped_user(request, db, settings.MFA_COOKIE_NAME, "mfa_verify")
    if not user or not user.mfa_habilitado:
        return RedirectResponse(url="/login", status_code=status.HTTP_303_SEE_OTHER)

    csrf_token, _ = get_or_create_csrf_token(request)
    resp = templates.TemplateResponse(
        request=request,
        name="mfa.html",
        context={
            "erro": None,
            "app_name": settings.APP_NAME,
            "csrf_token": csrf_token,
            "user_nome": user.nome,
            "user_email": user.email or user.login,
        },
    )
    set_csrf_cookie(resp, csrf_token)
    return resp


@router.post("/mfa", response_class=HTMLResponse)
def mfa_submit(
    request: Request,
    codigo: str = Form(...),
    csrf_token: str = Form(""),
    db: Session = Depends(get_db),
):
    verify_csrf_form(request, csrf_token)
    user = _get_scoped_user(request, db, settings.MFA_COOKIE_NAME, "mfa_verify")
    if not user or not user.mfa_habilitado or not user.mfa_secret:
        return RedirectResponse(url="/login", status_code=status.HTTP_303_SEE_OTHER)

    ip = get_client_ip(request)
    ident = user.email or user.login
    allowed, retry_after = mfa_rate_limiter.check_allowed(ip, ident)
    if not allowed:
        resp = templates.TemplateResponse(
            request=request,
            name="mfa.html",
            context={
                "erro": f"Muitas tentativas de 2FA inválidas. Aguarde {retry_after} segundos.",
                "app_name": settings.APP_NAME,
                "csrf_token": csrf_token,
                "user_nome": user.nome,
                "user_email": ident,
            },
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        )
        set_csrf_cookie(resp, csrf_token)
        return resp

    if not verificar_codigo_totp(user.mfa_secret, codigo):
        mfa_rate_limiter.record_failure(ip, ident)
        resp = templates.TemplateResponse(
            request=request,
            name="mfa.html",
            context={
                "erro": "Código 2FA inválido ou expirado. Verifique o autenticador.",
                "app_name": settings.APP_NAME,
                "csrf_token": csrf_token,
                "user_nome": user.nome,
                "user_email": ident,
            },
            status_code=status.HTTP_401_UNAUTHORIZED,
        )
        set_csrf_cookie(resp, csrf_token)
        return resp

    mfa_rate_limiter.record_success(ip, ident)
    registrar_auditoria(
        db,
        user.nome,
        "Acesso ao sistema (2FA)",
        f"Login com 2FA TOTP validado para '{ident}'.",
        ip_origem=ip,
        user_agent=_ua(request),
    )
    db.commit()

    resp = RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)
    resp.delete_cookie(key=settings.MFA_COOKIE_NAME, path="/")
    _set_session_and_csrf_cookies(resp, user)
    return resp


@router.get("/primeiro-acesso", response_class=HTMLResponse)
def primeiro_acesso_page(request: Request, db: Session = Depends(get_db)):
    user = _get_scoped_user(request, db, settings.FIRST_ACCESS_COOKIE_NAME, "definir_senha")
    if not user or senha_definida(user.senha_hash):
        return RedirectResponse(url="/login", status_code=status.HTTP_303_SEE_OTHER)

    csrf_token, _ = get_or_create_csrf_token(request)
    role = normalizar_perfil(user.perfil)
    resp = templates.TemplateResponse(
        request=request,
        name="primeiro_acesso.html",
        context={
            "erro": None,
            "app_name": settings.APP_NAME,
            "csrf_token": csrf_token,
            "user_nome": user.nome,
            "user_email": user.email or user.login,
            "user_perfil_label": PERFIL_LABELS.get(role, "Leitor"),
        },
    )
    set_csrf_cookie(resp, csrf_token)
    return resp


@router.post("/primeiro-acesso", response_class=HTMLResponse)
def primeiro_acesso_submit(
    request: Request,
    codigo_ativacao: str = Form(...),
    senha: str = Form(...),
    confirmar_senha: str = Form(...),
    csrf_token: str = Form(""),
    db: Session = Depends(get_db),
):
    verify_csrf_form(request, csrf_token)
    user = _get_scoped_user(request, db, settings.FIRST_ACCESS_COOKIE_NAME, "definir_senha")
    if not user or senha_definida(user.senha_hash):
        return RedirectResponse(url="/login", status_code=status.HTTP_303_SEE_OTHER)

    ip = get_client_ip(request)
    ident = user.email or user.login
    role = normalizar_perfil(user.perfil)

    allowed, retry_after = first_access_rate_limiter.check_allowed(ip, ident)
    if not allowed:
        resp = templates.TemplateResponse(
            request=request,
            name="primeiro_acesso.html",
            context={
                "erro": f"Muitas tentativas inválidas. Aguarde {retry_after} segundos.",
                "app_name": settings.APP_NAME,
                "csrf_token": csrf_token,
                "user_nome": user.nome,
                "user_email": ident,
                "user_perfil_label": PERFIL_LABELS.get(role, "Leitor"),
            },
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
        )
        set_csrf_cookie(resp, csrf_token)
        return resp

    erro = None
    now = now_utc()
    exp = user.codigo_ativacao_expira_em
    if exp and exp.tzinfo is None:
        exp = exp.replace(tzinfo=timezone.utc)

    if not user.codigo_ativacao_hash:
        erro = "Código de ativação não emitido. Solicite ao administrador um novo código de 1º acesso."
    elif exp and exp < now:
        erro = "Código de ativação expirado. Solicite um novo código ao administrador."
    elif not verificar_codigo_ativacao(codigo_ativacao, user.codigo_ativacao_hash):
        first_access_rate_limiter.record_failure(ip, ident)
        erro = "Código de ativação inválido."
    elif senha != confirmar_senha:
        erro = "As senhas informadas não conferem."
    else:
        erro = validar_forca_senha(senha)

    if erro:
        resp = templates.TemplateResponse(
            request=request,
            name="primeiro_acesso.html",
            context={
                "erro": erro,
                "app_name": settings.APP_NAME,
                "csrf_token": csrf_token,
                "user_nome": user.nome,
                "user_email": ident,
                "user_perfil_label": PERFIL_LABELS.get(role, "Leitor"),
            },
            status_code=status.HTTP_400_BAD_REQUEST,
        )
        set_csrf_cookie(resp, csrf_token)
        return resp

    first_access_rate_limiter.record_success(ip, ident)
    user.senha_hash = gerar_hash_senha(senha)
    user.codigo_ativacao_hash = ""
    user.codigo_ativacao_expira_em = None
    user.token_version = int(user.token_version) + 1
    registrar_auditoria(
        db,
        user.nome,
        "Primeiro acesso concluído",
        f"Senha cadastrada com PIN por '{ident}'.",
        ip_origem=ip,
        user_agent=_ua(request),
    )
    db.commit()

    resp = RedirectResponse(url="/", status_code=status.HTTP_303_SEE_OTHER)
    resp.delete_cookie(key=settings.FIRST_ACCESS_COOKIE_NAME, path="/")
    _set_session_and_csrf_cookies(resp, user)
    return resp


@router.post("/logout")
def logout(
    request: Request,
    csrf_token: str = Form(""),
    db: Session = Depends(get_db),
):
    verify_csrf_form(request, csrf_token)

    token = request.cookies.get(settings.SESSION_COOKIE_NAME)
    if token:
        payload = decodificar_token_sessao(token)
        if payload and payload.get("jti"):
            now = now_utc()
            exp_ts = payload.get("exp")
            exp_dt = datetime.fromtimestamp(exp_ts, tz=timezone.utc) if exp_ts else now
            exists = db.scalar(select(TokenRevogado.id).where(TokenRevogado.jti == payload["jti"]))
            if not exists:
                db.add(TokenRevogado(jti=payload["jti"], expira_em=exp_dt))
            db.execute(delete(TokenRevogado).where(TokenRevogado.expira_em < now))
            db.commit()

    resp = RedirectResponse(url="/login", status_code=status.HTTP_303_SEE_OTHER)
    resp.delete_cookie(key=settings.SESSION_COOKIE_NAME, path="/")
    resp.delete_cookie(key=settings.FIRST_ACCESS_COOKIE_NAME, path="/")
    resp.delete_cookie(key=settings.MFA_COOKIE_NAME, path="/")
    resp.delete_cookie(key=settings.CSRF_COOKIE_NAME, path="/")
    return resp


@router.get("/api/auth/me", response_model=UsuarioMe)
def get_me(user: Usuario = Depends(get_current_user)) -> UsuarioMe:
    role = normalizar_perfil(user.perfil)
    return UsuarioMe(
        id=user.id,
        nome=user.nome,
        login=user.login,
        email=user.email,
        perfil=role,
        perfil_label=PERFIL_LABELS.get(role, "Leitor"),
        mfa_habilitado=bool(user.mfa_habilitado),
    )


@router.post("/api/auth/mfa/iniciar", response_model=MfaSetupOut, dependencies=[Depends(require_csrf)])
def mfa_iniciar(
    db: Session = Depends(get_db),
    user: Usuario = Depends(get_current_user),
) -> MfaSetupOut:
    secret = gerar_segredo_totp()
    user.mfa_secret_pendente = secret
    db.commit()
    uri = gerar_uri_totp(secret, user.email or user.login)
    return MfaSetupOut(secret=secret, otpauth_uri=uri)


@router.post("/api/auth/mfa/ativar", dependencies=[Depends(require_csrf)])
def mfa_ativar(
    request: Request,
    payload: MfaAtivarPayload,
    db: Session = Depends(get_db),
    user: Usuario = Depends(get_current_user),
) -> dict[str, str]:
    if not user.mfa_secret_pendente:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Inicie a configuração do 2FA antes de validar o código.",
        )
    if not verificar_codigo_totp(user.mfa_secret_pendente, payload.codigo):
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Código de 6 dígitos inválido. Confira o aplicativo autenticador.",
        )
    user.mfa_secret = user.mfa_secret_pendente
    user.mfa_secret_pendente = ""
    user.mfa_habilitado = True
    registrar_auditoria(
        db,
        user.nome,
        "2FA ativado",
        f"Autenticação em dois fatores (TOTP) ativada por '{user.email or user.login}'.",
        ip_origem=get_client_ip(request),
        user_agent=_ua(request),
    )
    db.commit()
    return {"mensagem": "Autenticação em dois fatores (2FA) ativada com sucesso!"}


@router.post("/api/auth/mfa/desativar", dependencies=[Depends(require_csrf)])
def mfa_desativar(
    request: Request,
    payload: MfaDesativarPayload,
    db: Session = Depends(get_db),
    user: Usuario = Depends(get_current_user),
) -> dict[str, str]:
    if not user.mfa_habilitado:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="O 2FA já está desativado.")
    if not verificar_senha(payload.senha_atual, user.senha_hash):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Senha atual incorreta.")
    if not verificar_codigo_totp(user.mfa_secret, payload.codigo):
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Código 2FA inválido.")

    user.mfa_habilitado = False
    user.mfa_secret = ""
    user.mfa_secret_pendente = ""
    registrar_auditoria(
        db,
        user.nome,
        "2FA desativado",
        f"Autenticação em dois fatores desativada por '{user.email or user.login}'.",
        ip_origem=get_client_ip(request),
        user_agent=_ua(request),
    )
    db.commit()
    return {"mensagem": "Autenticação em dois fatores (2FA) desativada."}


@router.post("/api/auth/alterar-senha", dependencies=[Depends(require_csrf)])
def alterar_propria_senha(
    request: Request,
    payload: AlterarSenhaPayload,
    db: Session = Depends(get_db),
    user: Usuario = Depends(get_current_user),
) -> dict[str, str]:
    ip = get_client_ip(request)
    ident = user.email or user.login
    allowed, retry_after = password_change_rate_limiter.check_allowed(ip, ident)
    if not allowed:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=f"Muitas tentativas inválidas. Aguarde {retry_after} segundos.",
        )

    if not verificar_senha(payload.senha_atual, user.senha_hash):
        password_change_rate_limiter.record_failure(ip, ident)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="A senha atual informada está incorreta.",
        )

    erro_senha = validar_forca_senha(payload.nova_senha)
    if erro_senha:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=erro_senha)

    password_change_rate_limiter.record_success(ip, ident)
    user.senha_hash = gerar_hash_senha(payload.nova_senha)
    user.token_version = int(user.token_version) + 1
    registrar_auditoria(
        db,
        user.nome,
        "Senha alterada",
        f"Usuário '{ident}' alterou a própria senha.",
        ip_origem=ip,
        user_agent=_ua(request),
    )
    db.commit()
    return {"mensagem": "Senha alterada com sucesso. Faça login novamente com a nova senha."}
