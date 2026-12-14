# Local development and deployment

## Prerequisites

- Python 3.10+ and `uv`
- Node.js and npm
- PostgreSQL 16 (the supplied Compose file starts it locally)
- Optional: Ollama with a model downloaded for free-form natural-language order parsing

## PostgreSQL

Create a root `.env` for Docker Compose. The root `.gitignore` excludes it.

```dotenv
POSTGRES_DB=catalog_db
POSTGRES_USER=catalog_user
POSTGRES_PASSWORD=local-development-password
```

Then run `docker compose up -d postgres`. The service binds to localhost and stores data in the `postgres_data` named volume. `POSTGRES_PORT` can change the host port.

## Backend

In `backend/`, copy `.env.example` to `.env`. Set `DATABASE_URL` to match the Compose credentials and port, then generate a random `SECRET_KEY` at least 32 characters long. Apply migrations and start FastAPI:

```shell
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --reload
```

Interactive API documentation: <http://127.0.0.1:8000/docs>. OpenAPI JSON: <http://127.0.0.1:8000/openapi.json>.

### Backend configuration

All settings can be set in `backend/.env` or as process environment variables. Environment values override the `.env` file. Relative upload and Chroma paths resolve against the backend directory.

| Variable | Default / requirement | Notes |
| --- | --- | --- |
| `DATABASE_URL` | Required | SQLAlchemy PostgreSQL URL; URL-encode special password characters |
| `SECRET_KEY` | Required, 32+ characters | Secret configuration; do not commit the actual value |
| `ENVIRONMENT` | `development` | `development`, `testing`, or `production` |
| `LOG_LEVEL` | `INFO` | Standard logging level |
| `LLM_PROVIDER` | `ollama` | Only Ollama is configured in the current settings |
| `LLM_MODEL` | `llama3.2` | Must be available to the local Ollama server |
| `OLLAMA_BASE_URL` | `http://localhost:11434` | Ollama endpoint |
| `EMBEDDING_MODEL` | `sentence-transformers/all-MiniLM-L6-v2` | Sentence Transformers model identifier |
| `CHROMA_PERSIST_DIRECTORY` | `storage/chroma` | Local persistent vector store |
| `UPLOAD_DIRECTORY` | `storage/uploads` | Uploaded source PDF directory |
| `MAX_UPLOAD_MB` | `100` | Upload size limit |
| `CORS_ALLOWED_ORIGINS` | Empty list | Explicit browser origins; configure when not using a same-origin proxy |
| `RETRIEVAL_TOP_K` | `5` | Default semantic result count |
| `RETRIEVAL_SIMILARITY_THRESHOLD` | `0.7` | Default retrieval threshold |
| `DB_POOL_SIZE` | `5` | PostgreSQL connection pool settings |
| `DB_MAX_OVERFLOW` | `10` | Additional connections above pool size |
| `DB_POOL_RECYCLE_SECONDS` | `1800` | Connection recycling interval |
| `DB_CONNECT_TIMEOUT_SECONDS` | `10` | Connection timeout |
| `COMPANY_NAME`, `COMPANY_ADDRESS`, `COMPANY_GSTIN` | Empty | Seller details printed in quotations; GSTIN is validated when set |
| `DEFAULT_GST_RATE` | Unset | Optional fallback GST rate; unset requires a rate on each quote line |
| `QUOTATION_VALID_DAYS` | `15` | Default quote validity |
| `QUOTATION_TERMS` | Empty | Default quotation terms |

Structured order formats can be parsed without Ollama. Free-form prose needs the Ollama service and configured model. Semantic search needs the embedding model available locally; model downloads and caches are not repository assets.

### Database migrations

Apply migrations with `uv run alembic upgrade head` from `backend/`. Create a new revision with `uv run alembic revision --autogenerate -m "describe change"`, inspect the generated migration, and apply it locally before sharing the change. Autogeneration is a draft and requires review.

## Frontend

In `frontend/`:

```shell
npm install
npm run dev
```

Vite defaults to <http://localhost:5173> and proxies `/api` to `http://127.0.0.1:8000`, stripping the prefix. Set `VITE_API_PROXY_TARGET` for another development backend. `VITE_API_BASE` controls the browser's API base path and defaults to `/api`.

For production, run `npm run build`, serve `frontend/dist/`, and forward `/api/` to FastAPI with `/api` stripped. Increase reverse-proxy request limits as needed for PDF uploads. Configure FastAPI `CORS_ALLOWED_ORIGINS` when browser and API origins differ.

## Tests and checks

Backend: `uv run pytest -q` from `backend/`. Integration tests use a dedicated database URL via `TEST_DATABASE_URL`; it must use a database name ending in `_test`. Keep test database credentials in local environment configuration.

The catalog-specific regression file and source catalog fixtures are intentionally absent from the repository because they contain proprietary product data. The rest of the checked-in suite does not require those files. If you maintain that importer, run its regression checks against fixtures you are authorized to store locally.

Frontend commands from `frontend/`:

| Command | Result |
| --- | --- |
| `npm run typecheck` | TypeScript validation |
| `npm test` | Vitest unit and API-contract tests |
| `npm run build` | Type check and Vite production build |

`frontend/src/test/openapi.json` is an API contract fixture generated from the backend app. Review fixture changes with API changes.

## Local data and reset

Database rows are in the Compose named volume; PDFs and Chroma files are under `backend/storage/` by default. These are local runtime data and are excluded from Git. Back them up or remove them deliberately using the relevant database, file, and Chroma tools; removing runtime state can delete imported catalogs and search indexes.
