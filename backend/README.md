# Backend

FastAPI service for catalog ingestion and review, product search and matching, and quotation management. The root [README](../README.md) describes the complete application and includes architecture diagrams.

## Local setup

Use Python 3.10+, `uv`, and PostgreSQL 16. Start PostgreSQL from the repository root with `docker compose up -d postgres`, then configure this service:

```powershell
Copy-Item .env.example .env
```

Set `DATABASE_URL` to the local database credentials and replace `SECRET_KEY` with a random value of at least 32 characters. The `.env` file is ignored by Git.

```powershell
uv sync
uv run alembic upgrade head
uv run uvicorn app.main:app --reload
```

API docs: <http://127.0.0.1:8000/docs>.

## Catalog imports

Upload catalog PDFs from the frontend. The backend saves PDFs under `storage/uploads/` by default and extracts candidate rows for review. Local uploaded files and generated catalog data are intentionally excluded from the repository. Import your own catalog data in a local development environment; see [data handling](../docs/data-and-security.md).

Catalog processing runs as a FastAPI in-process background task. Review extracted records before verifying them. Indexing is a separate operation and only verified products are added to the semantic product index.

## Order parsing

Structured order lists can be parsed directly. Free-form prose uses the configured Ollama model; the backend validates the parsed item spans and extracted fields before matching. Ollama is optional for structured lists. Matching uses verified catalog products and leaves ambiguous or incomplete lines for user review.

## Tests

```powershell
uv run pytest -q
```

Integration tests require a dedicated PostgreSQL database via `TEST_DATABASE_URL`; its database name must end with `_test`. See the [development guide](../docs/development.md#tests-and-checks).
