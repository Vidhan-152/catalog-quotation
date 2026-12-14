# Catalog Quotation — frontend

React + TypeScript (Vite) UI for the FastAPI backend in `../backend`.
Workflow: **upload a PDF → review products → verify → index → search or match an order → create a quotation → confirm → download Excel.**

## Setup

```bash
cd frontend
npm install
cp .env.example .env     # optional
npm run dev              # http://localhost:5173
```

Start the backend separately (`uvicorn app.main:app --port 8000` from `backend/`, with Postgres running; Ollama is needed only for Order to Quote).

| Command | Purpose |
| --- | --- |
| `npm run dev` | Dev server with API proxy |
| `npm run build` | Type check, then production build to `dist/` |
| `npm run typecheck` | `tsc --noEmit` |
| `npm test` | Unit and API-contract tests |

## API configuration

The browser uses the same-origin `/api` path by default. In development Vite proxies it to FastAPI. FastAPI also supports configured CORS origins for deployments that use separate browser and API origins.

- Browser requests go to `VITE_API_BASE` (default `/api`).
- In development, Vite forwards `/api/*` to `VITE_API_PROXY_TARGET` (default `http://127.0.0.1:8000`) and strips `/api`.
- In production, serve `dist/` and forward `/api/` to FastAPI with the prefix stripped, for example in nginx: `location /api/ { proxy_pass http://127.0.0.1:8000/; client_max_body_size 100m; }`.
- Company name/GSTIN, upload limit, terms and validity are configured on the server, not here.

## Layout

`src/api` typed client, endpoints, query hooks · `src/app` shell, routes, in-memory contexts · `src/components` UI primitives · `src/features/{catalogs,products,search,orders,quotations}` · `src/lib` formatting, validation, storage.

## Exercising the workflows

1. **Catalogs** → *Upload PDF*. Re-upload the same file to see the duplicate conflict and *Open existing catalog*. Status polls every 3 s while uploaded/processing/extracting and stops at Ready for review, Indexed or Failed.
2. **Catalog detail** → filter Needs review / Verified (Any omits the parameter, No sends `false`), page through products, *Review* a product, edit (this clears verified), *Verify product* or *Save and verify*, then *Verify clean products* (whole catalog) and *Build/Rebuild search index*.
3. **Search** → Products tab (code or description) and Catalog passages tab. Scope and sort are remembered per tab; Advanced holds `top_k` and `min_score`. *Add to quote* fills the Quote basket (top bar).
4. **Order to Quote** → *Use example*, *Preview parsed items*, *Find matching products*. Resolve every item (pick, search manually, or leave out), enter missing quantities, *Create draft quotation*.
5. **Quotations** → History with search/status/date filters. Open a draft: edit customer and terms, add/edit/remove lines, watch server totals, *Download Excel*, *Confirm quotation* (read-only afterwards, still downloadable).

## What is stored in the browser

Versioned `localStorage` keys (`cq:v1:*`): page size, density, last folder, last-used filters/sorts, recent catalog and quotation IDs, per-tab search scope, and recent search text (only while *Remember searches* is on). Customer details, GSTINs, raw order text, uploaded PDFs and match results are never persisted; the order session and quote basket live in memory only. *Reset saved preferences* is in the sidebar.

## Testing notes

`src/test/openapi.json` is the schema generated from the supplied backend app (a dev-only fixture). `contract.test.ts` checks that every client call matches a real operation and only uses declared query parameters.

See the root [README](../README.md) for the end-to-end architecture and [development guide](../docs/development.md) for complete setup and deployment notes.
