from __future__ import annotations

import argparse
import sys
from getpass import getpass
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
if sys.path[0] != str(BASE_DIR):
    sys.path.insert(0, str(BASE_DIR))

from datetime import timedelta

from sqlalchemy import func, select

from app.core.config import settings
from app.core.security import (
    gerar_codigo_ativacao,
    gerar_hash_senha,
    hash_codigo_ativacao,
    validar_forca_senha,
)
from app.core.timezone_utils import now_utc
from app.database.connection import SessionLocal, ensure_schema_compatibility
from app.models.usuario import Usuario

PERFIS_VALIDOS = {"admin", "operador", "leitor"}


def criar_ou_atualizar_usuario(
    nome: str,
    login: str,
    senha: str | None = None,
    perfil: str = "admin",
    email: str | None = None,
    atualizar: bool = False,
) -> None:
    ensure_schema_compatibility()
    db = SessionLocal()

    try:
        nome_clean = nome.strip()
        login_clean = login.strip().lower()
        perfil_clean = (perfil or "admin").strip().lower()
        email_clean = (email or (login_clean if "@" in login_clean else "")).strip().lower() or None

        if not nome_clean or not login_clean:
            print("Erro: preencha nome e e-mail/login.")
            return

        pin_gerado = None
        pin_hash = ""
        pin_exp = None
        if senha:
            erro_senha = validar_forca_senha(senha)
            if erro_senha:
                print(f"Erro: {erro_senha}")
                return
            senha_hash_val = gerar_hash_senha(senha)
        else:
            senha_hash_val = ""
            pin_gerado = gerar_codigo_ativacao()
            pin_hash = hash_codigo_ativacao(pin_gerado)
            pin_exp = now_utc() + timedelta(hours=settings.ACTIVATION_PIN_EXPIRE_HOURS)

        if perfil_clean not in PERFIS_VALIDOS:
            print("Erro: perfil invalido. Use admin, operador ou leitor.")
            return

        existente = db.scalar(select(Usuario).where(func.lower(Usuario.login) == login_clean))
        if existente:
            if not atualizar:
                print(f"Erro: o login '{login_clean}' ja esta cadastrado. Use --atualizar para redefinir.")
                return
            existente.nome = nome_clean
            existente.senha_hash = senha_hash_val
            existente.codigo_ativacao_hash = pin_hash
            existente.codigo_ativacao_expira_em = pin_exp
            existente.perfil = perfil_clean
            existente.ativo = True
            existente.token_version = int(existente.token_version) + 1
            if email_clean is not None:
                existente.email = email_clean
            db.commit()
            print(f"Usuario '{login_clean}' ({perfil_clean}) atualizado com sucesso!")
            if pin_gerado:
                print(f"Codigo de ativacao (PIN - valido por {settings.ACTIVATION_PIN_EXPIRE_HOURS}h): {pin_gerado}")
            return

        usuario = Usuario(
            nome=nome_clean,
            login=login_clean,
            email=email_clean,
            senha_hash=senha_hash_val,
            codigo_ativacao_hash=pin_hash,
            codigo_ativacao_expira_em=pin_exp,
            perfil=perfil_clean,
            ativo=True,
            token_version=1,
        )
        db.add(usuario)
        db.commit()
        status_txt = "pre-cadastrado (aguardando 1o acesso)" if not senha else "cadastrado"
        print(f"Usuario '{login_clean}' ({perfil_clean}) {status_txt} com sucesso!")
        if pin_gerado:
            print(f"Codigo de ativacao (PIN - valido por {settings.ACTIVATION_PIN_EXPIRE_HOURS}h): {pin_gerado}")
    except Exception as erro:
        db.rollback()
        print(f"Erro ao cadastrar usuario: {erro}")
    finally:
        db.close()


def main() -> None:
    parser = argparse.ArgumentParser(description="Cadastrar usuario no PatrimonioOS (Ver_002)")
    parser.add_argument("--nome", help="Nome completo do usuario")
    parser.add_argument("--login", help="Login de acesso")
    parser.add_argument("--senha", help="Senha (minimo 8 caracteres, letras e numeros)")
    parser.add_argument("--email", default=None, help="E-mail opcional")
    parser.add_argument("--perfil", default="admin", choices=["admin", "operador", "leitor"])
    parser.add_argument("--pre-cadastro", action="store_true", help="Pre-cadastra sem senha para 1o acesso")
    parser.add_argument("--atualizar", action="store_true", help="Atualiza senha/perfil se o login ja existir")
    args = parser.parse_args()

    if args.login and (args.senha or args.pre_cadastro):
        criar_ou_atualizar_usuario(
            nome=args.nome or args.login,
            login=args.login,
            senha=None if args.pre_cadastro else args.senha,
            perfil=args.perfil,
            email=args.email,
            atualizar=args.atualizar,
        )
        return

    nome = input("Nome completo: ").strip()
    login = input("Login: ").strip().lower()
    email = input("E-mail (opcional): ").strip().lower() or None
    perfil = input("Perfil [admin / operador / leitor] (padrao: admin): ").strip().lower() or "admin"
    senha = getpass("Senha (min. 8 caracteres, letras e numeros): ")
    confirmar = getpass("Confirme a senha: ")

    if senha != confirmar:
        print("Erro: as senhas nao conferem.")
        return

    criar_ou_atualizar_usuario(nome=nome, login=login, senha=senha, perfil=perfil, email=email)


if __name__ == "__main__":
    main()
