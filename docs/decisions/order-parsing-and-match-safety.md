# ADR: Order parsing and match safety

- **Status:** Accepted (current implementation)
- **Decision owners:** Backend maintainers and product reviewers
- **Scope:** Converting order text to items and finding eligible catalog products

## Context

Customers often submit a numbered list with shared headings, terse technical specifications, and quantities. Pure natural-language interpretation can confuse a pole/current/module rating with a requested count, invent a missing series, or turn technical text into a product code. Matching directly from model prose would make those mistakes commercially consequential.

## Decision

Separate interpretation from catalog lookup and pricing. `POST /orders/parse` returns parsed items without matching or prices. `POST /orders/match` runs the same parser, then applies catalog rules to current product data.

Use deterministic list rules first. Recognized list rows and shared series/manufacturer/breaker-curve headings are parsed locally. Lines that rules cannot read may use Ollama. For free-form text, the model returns schema-constrained evidence: source clause, description, quantity text, manufacturer, series, reference, and specs. Python grounds each extracted value in the original text, requires clauses to occur in order without overlap, checks counts separately from technical values, rejects unsupported model fields, and retries once with correction guidance. Remaining uncertainty is returned as warnings/questions.

Matching searches only active-catalog products that are verified, have a reference, and have a positive price. It checks exact references/base references, manufacturer/series/product type, typed technical attributes, and remaining specification text. Candidates carry reasons and missing/mismatched requirements. The result distinguishes `exact`, `single`, `choose`, `partial`, and `none`. A unique eligible candidate can be preselected when requirements are sufficiently specified. Configured business defaults can narrow candidates only in a named series; those assumptions are reported and surfaced as questions. Multiple candidates or incomplete matches remain for the user to resolve.

## Alternatives and tradeoffs

- **LLM-only parsing and matching:** Handles varied wording, but has weaker repeatability and may infer unsupported catalog facts.
- **Rules-only parsing:** Deterministic and local, but cannot cover every prose style.
- **Nearest-vector match as a final answer:** Fast, but semantic similarity does not prove current, poles, code, or product suitability.
- **Always require a human selection:** Safest but adds friction when one fully supported candidate is genuinely unique. Current preselection is limited to a unique qualified candidate; assumptions remain visible.

## Consequences and limits

- Ollama is optional for structured lists but required for prose that cannot be handled by list rules. It receives the order text at the configured `OLLAMA_BASE_URL`; deployments must treat that endpoint as a recipient of customer data.
- JSON-schema output is not trusted merely because it is well-formed. Source-grounding checks remain required.
- Parser warnings, questions, missing quantities, and candidate mismatch reasons are part of the workflow, not cosmetic text.
- A verified product can still have incomplete catalog specifications. Matching can only confirm facts present in the stored data.
- Business defaults are domain assumptions, not facts from the customer. If defaults change, update the question behavior and review what is allowed to auto-select.
- Do not relax matching by widening semantic thresholds; matching currently uses structured catalog attributes rather than vector score as proof.

## Implementation references

- `backend/app/llm/order_list.py` — local list parser and heading context.
- `backend/app/llm/order_parser.py` and `prompts/order.py` — Ollama schema, retry, and evidence grounding.
- `backend/app/matching/attributes.py`, `groups.py`, `specs.py`, and `matcher.py` — normalization, filtering, candidate statuses, and selection.
- `backend/app/matching/defaults.py` — explicit configurable assumptions.
- `backend/app/api/routers/orders.py` — parse/match endpoint separation.
- `frontend/src/features/orders/OrderPage.tsx` — user review and candidate resolution.

## Revisit when

Orders must be stored/audited, multiple model providers are added, customer text may leave a trusted network, or the app's auto-selection policy changes. Retain evidence grounding, candidate provenance, and explicit uncertainty in any replacement.
