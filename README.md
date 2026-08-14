# URL Monitor

API pequena para cadastrar URLs públicas e acompanhar sua disponibilidade. Este
repositório contém a API funcional do URL Monitor v1.

## Escopo do v1

O v1 oferece criação, listagem, consulta e exclusão de monitors HTTP(S), execução
manual de checks e consulta do histórico persistido, além do endpoint de saúde.

## Stack

- Python 3.14.7 e uv 0.12.4
- FastAPI, Pydantic e Uvicorn
- SQLAlchemy síncrono, Alembic e SQLite
- HTTPX
- pytest e Ruff
- GitHub Actions

## Pré-requisitos e instalação

Instale o `uv` 0.12.4. O próprio `uv` pode obter a versão exigida do Python:

```bash
uv python install 3.14.7
uv sync --locked --all-groups
uv run alembic upgrade head
```

## Execução

```bash
uv run uvicorn url_monitor.main:app --app-dir src --reload
```

Por padrão, o SQLite usa `./url_monitor.db`. A variável
`URL_MONITOR_DATABASE_URL` permite definir outra URL de conexão.

## Health check

```bash
curl http://127.0.0.1:8000/health
```

Resposta esperada:

```json
{"status":"ok"}
```

## Migrations

```bash
uv run alembic revision --autogenerate -m "describe change"
uv run alembic upgrade head
uv run alembic current
uv run alembic check
```

## Testes e lint

```bash
uv run pytest
uv run ruff check .
uv run ruff format --check .
```

## Limites do v1

O v1 não inclui autenticação, frontend, scheduler distribuído, workers, Redis,
Celery, PostgreSQL ou observabilidade avançada. Checks aceitam somente HTTP(S)
público e validam todos os endereços resolvidos antes da conexão para mitigar SSRF.
