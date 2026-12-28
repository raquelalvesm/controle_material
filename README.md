# Controle de Material Permanente – JFPI

Sistema de gestão e controle de bens permanentes da Justiça Federal no Piauí.

## 1. Pré-requisitos

Cada desenvolvedor deverá possuir:

- Python 3.12 ou superior;
- Git;
- Visual Studio Code;
- Acesso de rede ao servidor PostgreSQL de desenvolvimento.

**Não é necessário instalar PostgreSQL ou Docker na máquina local.** O banco de dados já está hospedado no servidor compartilhado da equipe.

## 2. Baixar o projeto

Abra o terminal e escolha uma pasta para armazenar o projeto:

```powershell
cd C:\Users\SEU_USUARIO\Documents
```

Clone o repositório:

```powershell
git clone https://github.com/raquelalvesm/controle_material.git
```

Entre na pasta:

```powershell
cd Controle_material_permanente
```

## 3. Criar o ambiente virtual

```powershell
python -m venv venv
```

Ative o ambiente:

```powershell
.\venv\Scripts\Activate.ps1
```

Se o PowerShell bloquear a execução:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

Depois, ative novamente:

```powershell
.\venv\Scripts\Activate.ps1
```

O terminal deverá apresentar `(venv)`.

## 4. Instalar as dependências

```powershell
python -m pip install --upgrade pip
```

```powershell
python -m pip install -r requirements.txt
```

## 5. Configurar o acesso ao PostgreSQL

O projeto utiliza um PostgreSQL hospedado no servidor de desenvolvimento compartilhado.

Não é necessário criar banco de dados local.

Na raiz do projeto, copie o arquivo `.env.example` e renomeie a cópia para `.env`.

Configure os dados fornecidos pela equipe:

```env
APP_NAME=Controle de Material Permanente - JFPI

DATABASE_URL=postgresql+psycopg://USUARIO:SENHA@SERVIDOR:5432/controle_material_permanente

ORACLE_USER=
ORACLE_PASSWORD=
ORACLE_DSN=
```

Cada desenvolvedor deverá utilizar as credenciais autorizadas para acessar o servidor.

**Segurança:**
- Nunca enviar o arquivo `.env` ao GitHub.
- Não compartilhar senhas em arquivos ou mensagens públicas.
- Não alterar configurações do banco compartilhado sem autorização.

## 6. Migrações do banco

O banco `controle_material_permanente` já existe no servidor de desenvolvimento.

As migrações são controladas pelo Alembic.

**Importante:** somente o responsável técnico autorizado deverá executar:

```powershell
alembic upgrade head
```

Os demais desenvolvedores não devem executar migrações no banco compartilhado sem autorização.

## 7. Criar usuário administrador

O cadastro inicial é realizado pelo script:

```powershell
python criar_usuario.py
```

Esse procedimento deverá ser executado pelo responsável autorizado, evitando cadastros duplicados no ambiente compartilhado.

## 8. Executar o sistema
- Atualize o requirements.txt:
python -m pip freeze > requirements.txt

Com o ambiente virtual ativado e o `.env` configurado:

```powershell
python -m uvicorn app.main:app --reload --port 8001
```

Acesse:

- Sistema: http://127.0.0.1:8001
- Documentação API: http://127.0.0.1:8001/docs

Para encerrar:

```text
CTRL + C
```

## 9. Atualizar o código pelo Git

Antes de iniciar uma atividade:

```powershell
git pull origin main
```

Verifique as alterações:

```powershell
git status
```

Adicione os arquivos modificados:

```powershell
git add .
```

Crie um commit:

```powershell
git commit -m "Descrição das alterações"
```

Envie para o GitHub:

```powershell
git push origin main
```

Respeite o fluxo de branches e revisão definido pela equipe.

## 10. Tecnologias utilizadas

| Tecnologia | Finalidade |
|---|---|
| Python | Linguagem de programação |
| FastAPI | Framework da aplicação |
| SQLAlchemy | ORM |
| Alembic | Migrações do banco |
| PostgreSQL | Banco da aplicação |
| Oracle | Fonte institucional de dados patrimoniais |
| Jinja2 | Templates HTML |
| Argon2 | Proteção de senhas |
| Uvicorn | Servidor da aplicação |
| Git/GitHub | Versionamento |

## 11. Estrutura do projeto

```text
Controle_material_permanente/
├── app/
│   ├── core/
│   ├── database/
│   ├── models/
│   ├── routes/
│   ├── schemas/
│   ├── services/
│   ├── templates/
│   ├── static/
│   └── main.py
├── migrations/
├── .env.example
├── .gitignore
├── alembic.ini
├── criar_usuario.py
├── requirements.txt
└── README.md
```

## 12. Recomendações

- Não versionar arquivos `.env`.
- Não armazenar senhas em texto puro.
- Não alterar diretamente os dados de origem do Oracle.
- Não executar migrações no banco compartilhado sem autorização.
- Atualizar o `requirements.txt` sempre que instalar novas dependências.
- Manter o código atualizado com o repositório GitHub.

---

**Controle de Material Permanente – JFPI**

Projeto de desenvolvimento interno da Justiça Federal no Piauí.