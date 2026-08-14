# URL Monitor

API pequena em FastAPI para registrar endpoints HTTP(S), executar verificações de
disponibilidade sob demanda e manter um histórico com status HTTP e latência.

## Problema resolvido

O URL Monitor oferece uma forma simples e persistente de verificar manualmente se
um endpoint está respondendo, sem exigir scheduler, workers ou infraestrutura
distribuída. SQLite é uma escolha deliberada e proporcional ao porte do projeto.

## Principais capacidades

- criação, listagem, consulta e exclusão de monitors;
- checks HTTP(S) manuais com resultado `UP` ou `DOWN`;
- registro de status code, latência e falhas operacionais;
- histórico persistido em ordem cronológica decrescente;
- remoção em cascata do histórico ao excluir um monitor;
- validação de URLs e mitigação de destinos não globais.

## Stack

- Python 3.14.7 e uv 0.12.4;
- FastAPI 0.141.1, Pydantic 2.13.4 e Uvicorn 0.52.3;
- SQLAlchemy 2.0.52 síncrono, Alembic 1.19.1 e SQLite;
- HTTPX 0.28.1 síncrono;
- pytest 9.1.1, Ruff 0.16.3 e GitHub Actions.

## Requisitos e instalação

Instale o [uv](https://docs.astral.sh/uv/) 0.12.4. A partir da raiz do
repositório:

```bash
uv python install 3.14.7
uv sync --locked --all-groups
```

O lockfile fixa a resolução usada pelo projeto. Não é necessário ativar o ambiente
virtual manualmente para executar os comandos abaixo.

## Migrations

Crie ou atualize o banco local antes de iniciar a API:

```bash
uv run alembic upgrade head
uv run alembic current
uv run alembic check
```

Por padrão, o banco é `./url_monitor.db`. Para usar outro arquivo SQLite, defina
`URL_MONITOR_DATABASE_URL`, por exemplo:

```bash
export URL_MONITOR_DATABASE_URL=sqlite:///./local.sqlite
uv run alembic upgrade head
```

## Execução local

```bash
uv run uvicorn url_monitor.main:app --app-dir src --reload
```

A API estará disponível em `http://127.0.0.1:8000`; a documentação OpenAPI fica
em `/docs`.

## Endpoints

| Método | Endpoint | Resultado |
| --- | --- | --- |
| `GET` | `/health` | Saúde do processo |
| `POST` | `/api/v1/monitors` | Cria monitor (`201`) |
| `GET` | `/api/v1/monitors` | Lista monitors |
| `GET` | `/api/v1/monitors/{monitor_id}` | Consulta monitor ou `404` |
| `DELETE` | `/api/v1/monitors/{monitor_id}` | Exclui monitor e histórico (`204`) |
| `POST` | `/api/v1/monitors/{monitor_id}/checks` | Executa e persiste check (`201`) |
| `GET` | `/api/v1/monitors/{monitor_id}/checks` | Retorna histórico mais recente primeiro |

Um destino bloqueado pela política de segurança retorna `422` e não gera registro
de check.

## Semântica dos checks

| Resultado | Classificação |
| --- | --- |
| HTTP `2xx` ou `3xx` | `UP` |
| HTTP `4xx` ou `5xx` | `DOWN` |
| Timeout | `DOWN / TIMEOUT` |
| Falha de conexão | `DOWN / CONNECTION_ERROR` |
| Falha DNS | `DOWN / DNS_ERROR` |
| Falha TLS/certificado | `DOWN / TLS_ERROR` |
| Outra falha de rede | `DOWN / NETWORK_ERROR` |

Quando nenhuma resposta HTTP é recebida, `status_code` é `null`. Redirects não são
seguidos: uma resposta `3xx` recebida diretamente é classificada como `UP`.

## Exemplos com curl

Os exemplos assumem a API local e um banco inicialmente vazio. Use o `id` retornado
na criação se ele não for `1`.

```bash
export API_URL=http://127.0.0.1:8000
```

Criar um monitor:

```bash
curl --request POST "$API_URL/api/v1/monitors" \
  --header 'Content-Type: application/json' \
  --data '{"name":"Example","url":"https://example.com"}'
```

Listar monitors:

```bash
curl "$API_URL/api/v1/monitors"
```

Executar um check manual:

```bash
curl --request POST "$API_URL/api/v1/monitors/1/checks"
```

Consultar o histórico:

```bash
curl "$API_URL/api/v1/monitors/1/checks"
```

Excluir o monitor e seu histórico:

```bash
curl --request DELETE "$API_URL/api/v1/monitors/1"
```

## Testes e qualidade

```bash
uv lock --check
uv pip check
uv run ruff check .
uv run ruff format --check .
uv run pytest
```

Os testes de rede usam transporte e DNS controlados localmente; a suíte não depende
de internet ou DNS público.

## Segurança de URLs

- somente URLs `http` e `https` são aceitas;
- credenciais na URL, `localhost` e IPs literais não globais são rejeitados;
- o cadastro de hostnames não realiza resolução DNS;
- antes de cada check, todos os IPv4/IPv6 resolvidos precisam ser globalmente
  roteáveis; uma resposta DNS mista é bloqueada integralmente;
- falha de resolução é tratada como resultado operacional `DNS_ERROR`, enquanto um
  endereço não global retorna `422` sem persistência;
- o cliente usa `GET`, timeout de 5 segundos, verificação TLS, zero retries,
  `trust_env=False` e `follow_redirects=False`;
- a resposta é aberta em streaming para obter o status sem carregar ou persistir o
  body integral.

Essas medidas reduzem a exposição a SSRF, mas não tornam a aplicação apropriada,
por si só, para um ambiente público hostil ou multi-tenant.

## Limitações da v1.0.0

- checks são exclusivamente manuais; não há scheduler nem retries;
- DNS rebinding/TOCTOU permanece como risco residual entre a pré-resolução e a
  conexão HTTP;
- a resolução DNS separada não possui deadline global absoluto de ponta a ponta;
- o histórico não possui paginação;
- SQLite atende deliberadamente ao porte pequeno e ao uso local deste projeto;
- autenticação, usuários, frontend, alertas, notificações, métricas agregadas,
  PostgreSQL, Redis, Celery e observabilidade avançada estão fora do escopo.
