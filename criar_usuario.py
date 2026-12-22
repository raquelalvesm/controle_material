from getpass import getpass

from app.database.connection import SessionLocal
from app.models.usuario import Usuario
from app.core.security import gerar_hash_senha


def criar_usuario():
    db = SessionLocal()

    try:
        nome = input("Nome: ").strip()
        login = input("Login: ").strip()
        email = input("E-mail: ").strip() or None
        senha = getpass("Senha: ")
        confirmar = getpass("Confirme a senha: ")

        if not nome or not login or not senha:
            print("Preencha nome, login e senha.")
            return

        if senha != confirmar:
            print("As senhas não conferem.")
            return

        if db.query(Usuario).filter_by(login=login).first():
            print("Esse login já está cadastrado.")
            return

        usuario = Usuario(
            nome=nome,
            login=login,
            email=email,
            senha_hash=gerar_hash_senha(senha),
            perfil="Administrador",
            ativo=True
        )

        db.add(usuario)
        db.commit()

        print("Administrador cadastrado com sucesso!")

    except Exception as erro:
        db.rollback()
        print(f"Erro ao cadastrar: {erro}")

    finally:
        db.close()


if __name__ == "__main__":
    criar_usuario()