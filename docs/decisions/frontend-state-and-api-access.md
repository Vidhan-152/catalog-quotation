# ADR: Frontend state and API access

- **Status:** Accepted (current implementation)
- **Decision owners:** Frontend maintainers
- **Scope:** HTTP access, server-state caching, workflow state, and browser persistence

## Context

The interface spans catalog processing, product review, search, order parsing, and quotation editing. Server-owned records need cache invalidation after edits, while sensitive temporary workflow data should not be persisted accidentally. The API runs separately from the static frontend during development and may be behind a reverse proxy in deployment.

## Decision

Use one typed API client in `frontend/src/api/client.ts` and one endpoint map in `endpoints.ts`. Set the browser API base to `/api` by default. Vite forwards that path to FastAPI in development and strips the prefix; production should serve the browser and proxy the API under the same path. FastAPI CORS is configurable for deployments that choose a cross-origin setup.

Use TanStack React Query for remote server state, with stable query keys, request cancellation on reads, status-based catalog polling, and explicit invalidation after mutations. Retry reads at most once for non-4xx failures; do not automatically retry mutations because a timeout can leave their result unknown. Preserve typed backend error details in `ApiError` so screens can distinguish safe corrective action from uncertain completion.

Keep the quote basket and order-to-quote working session in React memory. Persist only selected preferences and recent IDs/searches under versioned `cq:v1:*` local-storage keys. Validate values when reading them, cap history lengths, and make remembered searches user-configurable. Do not put customer details, GSTINs, raw order text, upload contents, or full match payloads in local storage.

## Alternatives and tradeoffs

- **Component-owned fetch/state everywhere:** Fewer abstractions initially, but duplicates error handling and makes cache coherence difficult across screens.
- **Persist all drafts locally:** Easier recovery after reload, but creates a second source of truth and retains customer/price/order data in the browser without an explicit server-side draft design.
- **Same-origin `/api` proxy:** Requires proxy configuration, but avoids browser CORS complexity and supports one origin in normal use.
- **Automatic mutation retry:** Can make transient issues less visible, but may duplicate or obscure writes when the client does not know whether the server committed.

## Consequences and limits

- Query cache is a client-side view, not authoritative storage; mutations must invalidate affected catalog, product, search, and quotation queries.
- In-memory basket/order state is lost on reload or tab close.
- `localStorage` is accessible to scripts running on the same origin and is not encrypted. Even remembered search terms can contain business-sensitive text; disabling the option and clearing preferences matters.
- Server data remains available after reload by refetching from the API; failed fetches do not imply that a preceding mutation failed.
- The checked-in OpenAPI JSON is a client-contract fixture and must be kept aligned when routes or schemas change.

## Implementation references

- `frontend/src/api/client.ts`, `endpoints.ts`, `types.ts`, and `queries.ts` — transport, contracts, caching, retries, invalidation.
- `frontend/src/app/context.tsx` — memory-only quote basket and order session.
- `frontend/src/lib/storage.ts` — versioned preference/search persistence and validation.
- `frontend/src/test/openapi.json` and `contract.test.ts` — client/OpenAPI contract fixture.
- `frontend/vite.config.ts` — development proxy.
- `backend/app/main.py` — configurable CORS middleware.

## Revisit when

The UI needs persistent drafts, multiple browser tabs must coordinate edits, authentication introduces token handling, or the API is deployed cross-origin. Define data retention, conflict handling, and security behavior before expanding browser persistence.
