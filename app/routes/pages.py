from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, Depends, Request, status
from fastapi.responses import HTMLResponse, RedirectResponse
from fastapi.templating import Jinja2Templates

from app.core.config import settings
from app.core.csrf import get_or_create_csrf_token, set_csrf_cookie
from app.core.dependencies import get_optional_user, normalizar_perfil
from app.models.usuario import Usuario

router = APIRouter(tags=["Páginas"])

TEMPLATES_DIR = Path(__file__).resolve().parent.parent / "templates"
templates = Jinja2Templates(directory=str(TEMPLATES_DIR))

PERFIL_LABELS = {
    "admin": "Administrador (Acesso Total)",
    "operador": "Operador (Vistoria e Edição)",
    "leitor": "Leitor (Somente Consulta)",
}


@router.get("/", response_class=HTMLResponse)
def painel_principal(
    request: Request,
    user: Usuario | None = Depends(get_optional_user),
):
    if not user:
        return RedirectResponse(url="/login", status_code=status.HTTP_303_SEE_OTHER)

    role = normalizar_perfil(user.perfil)
    csrf_token, needs_cookie = get_or_create_csrf_token(request)
    resp = templates.TemplateResponse(
        request=request,
        name="painel.html",
        context={
            "app_name": settings.APP_NAME,
            "user_id": user.id,
            "user_nome": user.nome,
            "user_login": user.login,
            "user_perfil": role,
            "user_perfil_label": PERFIL_LABELS.get(role, "Leitor (Somente Consulta)"),
            "user_mfa": "true" if user.mfa_habilitado else "false",
            "csrf_token": csrf_token,
            "is_sqlite": settings.is_sqlite,
        },
    )
    if needs_cookie:
        set_csrf_cookie(resp, csrf_token)
    return resp
