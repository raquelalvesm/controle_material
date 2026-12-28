from __future__ import annotations

import io
import os
import zipfile
from pathlib import Path

# Isola os testes em banco SQLite temporario para nunca tocar no PostgreSQL configurado no .env
_TEST_DB = Path(__file__).resolve().parent.parent / "data" / "test_patrimonio.db"
os.environ["DATABASE_URL"] = f"sqlite:///{_TEST_DB.as_posix()}"

from fastapi.testclient import TestClient

from app.core.rate_limit import (
    first_access_rate_limiter,
    login_rate_limiter,
    mfa_rate_limiter,
    password_change_rate_limiter,
)
from app.core.security import gerar_hash_senha
from app.core.totp import gerar_codigo_totp_atual
from app.database.base import Base
from app.database.connection import SessionLocal, engine
from app.main import app
from app.models.usuario import Usuario


def _setup_clean_db() -> None:
    Base.metadata.drop_all(bind=engine)
    Base.metadata.create_all(bind=engine)
    login_rate_limiter.clear()
    first_access_rate_limiter.clear()
    mfa_rate_limiter.clear()
    password_change_rate_limiter.clear()
    db = SessionLocal()
    try:
        db.add(
            Usuario(
                nome="Administrador Teste",
                login="admin",
                email="admin@jfpi.jus.br",
                senha_hash=gerar_hash_senha("Admin1234"),
                perfil="admin",
                ativo=True,
                token_version=1,
            )
        )
        db.commit()
    finally:
        db.close()


def _login_client(login: str = "admin", senha: str = "Admin1234") -> tuple[TestClient, str]:
    client = TestClient(app)
    r_get = client.get("/login")
    assert r_get.status_code == 200
    csrf = client.cookies.get("patrimonio_os_csrf", "")
    assert csrf

    r_post = client.post(
        "/login",
        data={"usuario": login, "senha": senha, "csrf_token": csrf},
        follow_redirects=False,
    )
    assert r_post.status_code == 303
    new_csrf = client.cookies.get("patrimonio_os_csrf", "")
    return client, new_csrf


def test_security_headers_and_docs_disabled() -> None:
    _setup_clean_db()
    client = TestClient(app)
    r = client.get("/login")
    assert r.status_code == 200
    assert "Content-Security-Policy" in r.headers
    assert "'unsafe-inline'" not in r.headers["Content-Security-Policy"]
    assert r.headers["X-Frame-Options"] == "DENY"
    assert client.get("/docs").status_code == 404


def test_csrf_required_on_mutations_and_logout_revokes_jwt() -> None:
    _setup_clean_db()
    client, csrf = _login_client()

    # Sem X-CSRF-Token deve falhar com 403
    r_no_csrf = client.post(
        "/api/locais",
        json={"codigo": "LOC-01", "nome": "Sala 1", "andar": "1o Andar", "tipo": "Secretaria", "responsavel": "Maria"},
    )
    assert r_no_csrf.status_code == 403

    # Com X-CSRF-Token funciona
    r_ok = client.post(
        "/api/locais",
        headers={"X-CSRF-Token": csrf},
        json={"codigo": "LOC-01", "nome": "Sala 1", "andar": "1o Andar", "tipo": "Secretaria", "responsavel": "Maria"},
    )
    assert r_ok.status_code == 201

    # Guarda cookie antes do logout e valida revogação no servidor
    old_session = client.cookies.get("patrimonio_os_session")
    r_out = client.post("/logout", data={"csrf_token": csrf}, follow_redirects=False)
    assert r_out.status_code == 303

    client.cookies.set("patrimonio_os_session", old_session)
    assert client.get("/api/auth/me").status_code == 401


def test_crud_conferencia_and_formula_injection_sanitization() -> None:
    _setup_clean_db()
    client, csrf = _login_client()
    headers = {"X-CSRF-Token": csrf}

    loc = client.post(
        "/api/locais",
        headers=headers,
        json={"codigo": "LOC-01", "nome": "Gabinete", "andar": "2o Andar", "tipo": "Gabinete", "responsavel": "Juiz"},
    ).json()

    # Tenta cadastrar bem com fórmula maliciosa na descrição
    bem = client.post(
        "/api/bens",
        headers=headers,
        json={
            "tombo": "142",
            "descricao": "=CMD|' /C calc'!A0",
            "categoria": "Informática",
            "serie": "SN-1",
            "valor": 1500.50,
            "local_esperado_id": loc["id"],
            "responsavel": "Servidor",
        },
    )
    assert bem.status_code == 201
    bem_data = bem.json()
    assert bem_data["tombo"] == "PAT-00142"

    # Editar bem
    r_edit = client.put(
        f"/api/bens/{bem_data['id']}",
        headers=headers,
        json={
            "tombo": "PAT-00142",
            "descricao": "=SUM(1+1)",
            "categoria": "Informática",
            "serie": "SN-1",
            "valor": 2000.00,
            "local_esperado_id": loc["id"],
            "responsavel": "Servidor",
        },
    )
    assert r_edit.status_code == 200

    # Exportação CSV deve neutralizar a fórmula com apóstrofo
    r_csv = client.get("/api/exportar/csv")
    assert r_csv.status_code == 200
    assert "\"'=SUM(1+1)\"" in r_csv.text

    # Exportação XLSX deve gerar ZIP válido com fórmula neutralizada
    r_xlsx = client.get("/api/exportar/xlsx")
    assert r_xlsx.status_code == 200
    with zipfile.ZipFile(io.BytesIO(r_xlsx.content)) as zf:
        sheet1 = zf.read("xl/worksheets/sheet1.xml").decode("utf-8")
        assert "'=SUM(1+1)" in sheet1


def test_rate_limit_blocks_brute_force() -> None:
    _setup_clean_db()
    client = TestClient(app)
    client.get("/login")
    csrf = client.cookies.get("patrimonio_os_csrf", "")

    for _ in range(5):
        r = client.post("/login", data={"usuario": "admin", "senha": "WrongPassword1", "csrf_token": csrf})
        assert r.status_code == 401

    r_blocked = client.post("/login", data={"usuario": "admin", "senha": "WrongPassword1", "csrf_token": csrf})
    assert r_blocked.status_code == 429


def test_pre_cadastro_lote_e_primeiro_acesso() -> None:
    _setup_clean_db()
    admin_client, csrf = _login_client()

    # Admin pré-cadastra lista de e-mails institucionais sem senha (recebe PIN único)
    r_lote = admin_client.post(
        "/api/usuarios/lote",
        headers={"X-CSRF-Token": csrf},
        json={
            "usuarios": [
                {"nome": "Maria Silva", "email": "maria.silva@jfpi.jus.br", "perfil": "operador"},
                {"nome": "Joao Souza", "email": "joao.souza@jfpi.jus.br", "perfil": "leitor"},
            ]
        },
    )
    assert r_lote.status_code == 201
    lote_data = r_lote.json()
    assert lote_data["criados"] == 2
    maria_pin = next(c["codigo_ativacao"] for c in lote_data["codigos"] if c["email"] == "maria.silva@jfpi.jus.br")

    # Usuária pré-cadastrada informa apenas o e-mail institucional no login
    user_client = TestClient(app)
    user_client.get("/login")
    u_csrf = user_client.cookies.get("patrimonio_os_csrf", "")
    r_login = user_client.post(
        "/login",
        data={"usuario": "maria.silva@jfpi.jus.br", "senha": "", "csrf_token": u_csrf},
        follow_redirects=False,
    )
    assert r_login.status_code == 303
    assert r_login.headers["location"] == "/primeiro-acesso"

    # Página de 1º acesso mostra nome, e-mail e nível de acesso pré-cadastrados
    r_first = user_client.get("/primeiro-acesso")
    assert r_first.status_code == 200
    assert "Maria Silva" in r_first.text
    assert "maria.silva@jfpi.jus.br" in r_first.text
    assert "Operador" in r_first.text

    # PIN errado é rejeitado
    f_csrf = user_client.cookies.get("patrimonio_os_csrf", "")
    r_bad_pin = user_client.post(
        "/primeiro-acesso",
        data={
            "codigo_ativacao": "ZZZZ-9999",
            "senha": "Senha1234",
            "confirmar_senha": "Senha1234",
            "csrf_token": f_csrf,
        },
        follow_redirects=False,
    )
    assert r_bad_pin.status_code == 400

    # PIN válido permite definir a senha e entrar automaticamente
    r_set = user_client.post(
        "/primeiro-acesso",
        data={
            "codigo_ativacao": maria_pin,
            "senha": "Senha1234",
            "confirmar_senha": "Senha1234",
            "csrf_token": f_csrf,
        },
        follow_redirects=False,
    )
    assert r_set.status_code == 303
    assert r_set.headers["location"] == "/"

    me = user_client.get("/api/auth/me")
    assert me.status_code == 200
    assert me.json()["perfil"] == "operador"
    assert me.json()["email"] == "maria.silva@jfpi.jus.br"


def test_concorrencia_otimista_historico_estorno_e_lote_bens() -> None:
    _setup_clean_db()
    client, csrf = _login_client()
    headers = {"X-CSRF-Token": csrf}

    loc = client.post(
        "/api/locais",
        headers=headers,
        json={"codigo": "LOC-01", "nome": "Secretaria", "andar": "1o Andar", "tipo": "Secretaria", "responsavel": "Ana"},
    ).json()

    # Importação em lote de bens
    r_lote = client.post(
        "/api/bens/lote",
        headers=headers,
        json={
            "bens": [
                {"tombo": "201", "descricao": "Cadeira", "categoria": "Mobiliário", "local_codigo": "LOC-01", "valor": 500}
            ]
        },
    )
    assert r_lote.status_code == 201
    assert r_lote.json()["criados"] == 1

    bem = client.get("/api/bens/buscar?tombo=201").json()
    assert bem["versao"] == 1

    # Conferência com versão correta
    r_conf = client.post(
        f"/api/bens/{bem['id']}/conferencia",
        headers=headers,
        json={"situacao": "Bom estado — Em uso", "local_encontrado_id": loc["id"], "versao_esperada": 1},
    )
    assert r_conf.status_code == 200
    assert r_conf.json()["versao"] == 2

    # Conferência concorrente com versão desatualizada deve retornar 409
    r_conflict = client.post(
        f"/api/bens/{bem['id']}/conferencia",
        headers=headers,
        json={"situacao": "Danificado", "local_encontrado_id": loc["id"], "versao_esperada": 1},
    )
    assert r_conflict.status_code == 409

    # Histórico registra a vistoria
    hist = client.get(f"/api/bens/{bem['id']}/historico").json()
    assert len(hist) == 1

    # Estornar conferência
    r_undo = client.post(f"/api/bens/{bem['id']}/desfazer-conferencia", headers=headers)
    assert r_undo.status_code == 200
    assert r_undo.json()["conferido"] is False

    # Soft delete do bem
    r_del = client.delete(f"/api/bens/{bem['id']}", headers=headers)
    assert r_del.status_code == 204
    assert client.get("/api/bens/buscar?tombo=201").status_code == 404


def test_mfa_totp_audit_hash_chain_and_favicon() -> None:
    _setup_clean_db()
    client, csrf = _login_client()
    headers = {"X-CSRF-Token": csrf}

    # Favicon deve responder 200 (sem 404 no log)
    assert client.get("/favicon.ico").status_code == 200

    # Ativa 2FA TOTP
    setup = client.post("/api/auth/mfa/iniciar", headers=headers)
    assert setup.status_code == 200
    secret = setup.json()["secret"]
    code = gerar_codigo_totp_atual(secret)

    r_act = client.post("/api/auth/mfa/ativar", headers=headers, json={"codigo": code})
    assert r_act.status_code == 200

    # Novo login deve redirecionar para /mfa antes de conceder acesso
    c2 = TestClient(app)
    c2.get("/login")
    csrf2 = c2.cookies.get("patrimonio_os_csrf", "")
    r_l = c2.post("/login", data={"usuario": "admin", "senha": "Admin1234", "csrf_token": csrf2}, follow_redirects=False)
    assert r_l.status_code == 303
    assert r_l.headers["location"] == "/mfa"

    # Valida código TOTP em /mfa
    c2.get("/mfa")
    mfa_csrf = c2.cookies.get("patrimonio_os_csrf", "")
    r_mfa = c2.post(
        "/mfa",
        data={"codigo": gerar_codigo_totp_atual(secret), "csrf_token": mfa_csrf},
        follow_redirects=False,
    )
    assert r_mfa.status_code == 303
    assert r_mfa.headers["location"] == "/"

    # Verifica integridade da cadeia SHA-256 da auditoria
    integ = c2.get("/api/auditoria/verificar-integridade")
    assert integ.status_code == 200
    assert integ.json()["integro"] is True
    assert integ.json()["encadeados"] >= 2
