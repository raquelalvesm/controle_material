
from fastapi import APIRouter, Request, Form, Depends
from fastapi.responses import RedirectResponse, HTMLResponse
from sqlalchemy.orm import Session
from sqlalchemy import select

from app.database.connection import get_db
from app.models.usuario import Usuario
from app.core.security import verificar_senha

router = APIRouter()


@router.post("/login")
def login(
    request: Request,
    usuario: str = Form(...),
    senha: str = Form(...),
    db: Session = Depends(get_db)
):
    resultado = db.scalar(
        select(Usuario).where(
            Usuario.login == usuario,
            Usuario.ativo == True
        )
    )

    if not resultado or not verificar_senha(senha, resultado.senha_hash):
        return HTMLResponse(
            content="Usuário ou senha inválidos.",
            status_code=401
        )

    request.session["usuario_id"] = resultado.id

    return RedirectResponse(
        url="/painel",
        status_code=303
    )
