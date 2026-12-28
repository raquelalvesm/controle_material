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
# PatrimônioOS — Controle de Material Permanente (Ver_002)

Versão endurecida, escalável e completa do sistema de inventário e inspeção patrimonial da **JFPI**, preservando a tela de login institucional original e o layout do painel **PatrimônioOS** (sem dados de exemplo).

## Melhorias Aplicadas na Ver_002

### Segurança
- **Proteção CSRF explícita (Double-Submit Cookie + validação `Origin`/`Referer`)** em todos os formulários HTML e chamadas REST de escrita.
- **Rate limiting contra força bruta** em `POST /login` (sliding window por IP e por usuário, retornando `429`).
- **Revogação real de JWT no servidor** via tabela `tokens_revogados` no logout e `token_version` ao alterar senha/perfil/desativar usuário.
- **Proteção contra CSV / Excel Formula Injection** na geração de `.xlsx` e `.csv`.
- **Content-Security-Policy (CSP)** e cabeçalhos de segurança HTTP completos.
- **OpenAPI (`/docs`) desabilitado por padrão** (`ENABLE_DOCS=false` no `.env`).
- **Política de senha forte** (mínimo 8 caracteres com letras e números) e remoção de scripts com senha em texto puro.
- **Limite de tamanho de backup JSON** (`MAX_BACKUP_MB=10`) e logs de erro sem vazamento de stack trace para o cliente.

### Estabilidade e Escalabilidade
- **Paginação e filtros no servidor (SQL)** para bens, locais físicos e auditoria, além de **agregação SQL** para KPIs.
- **Tratamento de `IntegrityError`** em cadastros/edições concorrentes (retornando `409 Conflict`).
- **`Numeric(14, 2)` (`Decimal`)** para valor contábil e **`DateTime(timezone=True)`** para `data_conferencia`.
- **SQLite com `PRAGMA busy_timeout=5000` + WAL + `foreign_keys=ON`**, e suporte pronto a **PostgreSQL**.
- **Alembic** configurado (`alembic.ini` + `migrations/env.py`) para migrações versionadas.
- **Importação de backup transparente** com contagem de registros importados, ignorados e lista de avisos.
- **Logging rotacionado** em `data/app.log`, cache em memória da chave secreta (`@lru_cache`) e suíte de testes em `tests/test_api.py`.

### Usabilidade
- **Pré-cadastro por e-mail institucional + 1º acesso simplificado**: o administrador pré-cadastra pessoas (individualmente ou importando lista CSV/TXT) com nome, e-mail institucional e perfil. Ao digitar o e-mail no login sem senha, o sistema reconhece a conta e direciona para `/primeiro-acesso` (exibindo nome, e-mail e nível de acesso) para o usuário cadastrar apenas a própria senha.
- **Listagem pesquisável e paginada de bens** na aba Conferência, com **edição** (`PUT /api/bens/{id}`) e **exclusão** (`DELETE /api/bens/{id}`) na interface.
- **Gestão de Usuários (RBAC)** na interface (perfil `admin`) e modal de **Alterar Senha** para qualquer usuário logado.
- **Aba de Auditoria** com busca e paginação.
- **Modal "Bens do Local" interativo** (clique em qualquer bem para ir direto à conferência).
- **Downloads via `fetch` + `Blob`** com tratamento real de erros, proteção contra duplo clique em todos os formulários, fechamento de modais com `Esc` e foco automático.

## Como Executar

1. Crie o primeiro administrador (pelo terminal, sem deixar senha em arquivo):
   ```powershell
   cd "E:\Arquivos\DESENVOLVIMENTO\GESTÃO_PATRIMÔNIO\Ver_002"
   E:\DevApps\python_core\python.exe criar_usuario.py
   ```
   *(Ou acesse `http://127.0.0.1:8003/setup` antes de existir qualquer usuário.)*
2. Dê duplo clique em `iniciar_gerenciador.bat`.
3. Acesse **`http://127.0.0.1:8003`** no navegador.

## Como Rodar os Testes Automatizados

```powershell
cd "E:\Arquivos\DESENVOLVIMENTO\GESTÃO_PATRIMÔNIO\Ver_002"
E:\DevApps\python_core\python.exe -m pytest -v
```
