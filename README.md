
# Controle de Material Permanente – JFPI

Sistema de gestão, consulta e controle de bens permanentes da Justiça Federal no Piauí.

O projeto tem como objetivo apoiar as atividades de controle patrimonial e conferência de inventário, utilizando dados institucionais do Oracle e armazenamento das informações operacionais no PostgreSQL.

---

## 1. Tecnologias utilizadas

| Tecnologia | Finalidade |
|---|---|
| Python 3.12+ | Linguagem de programação |
| FastAPI | Framework da aplicação |
| SQLAlchemy | Mapeamento objeto-relacional (ORM) |
| Alembic | Controle de migrações |
| PostgreSQL | Banco de dados da aplicação |
| Oracle | Fonte institucional de dados patrimoniais |
| Jinja2 | Renderização de páginas HTML |
| Argon2 | Hash e verificação de senhas |
| Uvicorn | Servidor da aplicação |
| Git/GitHub | Versionamento e colaboração |

## 2. Pré-requisitos

Cada desenvolvedor deverá possuir:

- Python 3.12 ou superior;
- Git;
- Visual Studio Code;
- Acesso de rede ao servidor PostgreSQL de desenvolvimento;
- Credenciais autorizadas para acessar o banco de dados.

**Importante:** não é necessário instalar PostgreSQL ou Docker na máquina local. O banco `controle_material_permanente` já está hospedado no servidor compartilhado da equipe.

## 3. Baixar o projeto

Abra o PowerShell e escolha uma pasta para armazenar o projeto:

```powershell
cd C:\Users\SEU_USUARIO\Documents
```

Clone o repositório:

```powershell
git clone https://github.com/raquelalvesm/controle_material.git
```

Entre na pasta criada pelo Git:

```powershell
cd controle_material
```

## 4. Criar o ambiente virtual

Crie o ambiente virtual:

```powershell
python -m venv venv
```

Ative o ambiente:

```powershell
.\venv\Scripts\Activate.ps1
```

Caso o PowerShell bloqueie a execução de scripts, execute:

```powershell
Set-ExecutionPolicy -Scope Process -ExecutionPolicy Bypass
```

Depois, ative novamente:

```powershell
.\venv\Scripts\Activate.ps1
```

O terminal deverá apresentar `(venv)` antes do caminho da pasta.

## 5. Instalar as dependências

Atualize o instalador de pacotes:

```powershell
python -m pip install --upgrade pip
```

Instale as dependências do projeto:

```powershell
python -m pip install -r requirements.txt
```

O arquivo `requirements.txt` contém as bibliotecas necessárias para executar a aplicação.

## 6. Configurar as variáveis de ambiente

Na raiz do projeto, faça uma cópia do arquivo `.env.example` e renomeie a cópia para `.env`.

Exemplo:

```env
APP_NAME=Controle de Material Permanente - JFPI

DATABASE_URL=postgresql+psycopg://USUARIO:SENHA@SERVIDOR:5432/controle_material_permanente

ORACLE_USER=
ORACLE_PASSWORD=
ORACLE_DSN=

SECRET_KEY=COLOQUE_UMA_CHAVE_SECRETA_FORTE
```

Substitua os valores de exemplo pelas informações fornecidas pela equipe responsável.

Para gerar uma chave secreta, utilize:

```powershell
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

**Segurança:**

- Nunca envie o arquivo `.env` ao GitHub.
- Não compartilhe senhas ou chaves secretas.
- Utilize somente credenciais autorizadas.
- Não altere configurações do banco compartilhado sem autorização.

## 7. Banco de dados PostgreSQL

O banco `controle_material_permanente` já existe no servidor PostgreSQL de desenvolvimento.

Cada desenvolvedor deverá configurar sua conexão no arquivo `.env`.

Não é necessário criar um banco local.

### Migrações com Alembic

O projeto utiliza Alembic para controlar as alterações na estrutura do banco.

O comando para aplicar as migrações é:

```powershell
alembic upgrade head
```

**Atenção:** por se tratar de um banco compartilhado, somente o responsável técnico autorizado deverá executar migrações. Os demais desenvolvedores deverão solicitar autorização antes de qualquer alteração estrutural.

## 8. Cadastro do administrador

O cadastro inicial do administrador é realizado pelo script:

```powershell
python criar_usuario.py
```

Esse procedimento deverá ser executado somente pelo responsável autorizado, evitando cadastros duplicados no ambiente compartilhado.

As senhas são armazenadas utilizando hash, não em texto puro.

## 9. Executar o sistema

Com o ambiente virtual ativado e o arquivo `.env` configurado, execute:

```powershell
python -m uvicorn app.main:app --reload --port 8001
```

Acesse pelo navegador:

- **Sistema:** http://127.0.0.1:8001
- **Documentação da API:** http://127.0.0.1:8001/docs

Para encerrar o servidor, utilize:

```text
CTRL + C
```

## 10. Atualização das dependências

Sempre que uma nova biblioteca for instalada, atualize o arquivo `requirements.txt`:

```powershell
python -m pip freeze > requirements.txt
```

Depois, verifique as alterações e envie o arquivo atualizado ao repositório, conforme o fluxo de trabalho da equipe.

## 11. Fluxo de trabalho com Git

Antes de iniciar uma atividade, atualize o código:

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

Crie um commit com uma descrição objetiva:

```powershell
git commit -m "Descrição das alterações"
```

Envie as alterações:

```powershell
git push origin main
```

Respeite o fluxo de branches, revisão e aprovação definido pela equipe.

## 12. Estrutura do projeto

```text
controle_material/
│
├── app/
│   ├── core/
│   │   └── security.py
│   │
│   ├── database/
│   │   ├── base.py
│   │   ├── connection.py
│   │   └── oracle_connection.py
│   │
│   ├── models/
│   │   ├── __init__.py
│   │   └── Usuario.py
│   │
│   ├── routes/
│   │   └── auth.py
│   │
│   ├── schemas/
│   ├── services/
│   │
│   ├── templates/
│   │   ├── login.html
│   │   └── painel.html
│   │
│   ├── static/
│   │   └── css/
│   │       └── style.css
│   │
│   └── main.py
│
├── migrations/
├── .env
├── .env.example
├── .gitignore
├── alembic.ini
├── criar_usuario.py
├── requirements.txt
└── README.md
```

*Estrutura de referência, sujeita à evolução do projeto.*

## 13. Recomendações de segurança e desenvolvimento

- Não versionar arquivos `.env`.
- Não armazenar senhas em texto puro.
- Não compartilhar credenciais de acesso.
- Não alterar diretamente os dados de origem do Oracle.
- Não executar migrações no banco compartilhado sem autorização.
- Atualizar o `requirements.txt` após instalar novas dependências.
- Manter o código atualizado com o repositório GitHub.
- Testar as alterações localmente antes de enviá-las ao repositório.

---

**Controle de Material Permanente – JFPI**

Projeto de desenvolvimento interno da Justiça Federal no Piauí.