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
