# ADR: Quotation snapshots and calculation

- **Status:** Accepted (current implementation)
- **Decision owners:** Backend maintainers and quotation reviewers
- **Scope:** Quote line data, edits/confirmation, tax rules, rounding, and Excel export

## Context

Catalog prices and product descriptions can change after a quote is created. A historical quotation must continue to represent the selection and price used when the quote was prepared. The application returns totals in the UI and exports a workbook that customers may edit; those two calculations must agree. Binary floating-point arithmetic is unsuitable for currency rounding.

## Decision

When a line is added from an eligible verified product in an active catalog, copy the selected reference, description, manufacturer, catalog/version source, source page, unit, unit price, and GST rate into the quotation line. Keep `product_id` as an optional link; deleting a product can null the reference without deleting the historical snapshot. Do not refresh snapshot prices when the source product changes.

Quotation records have `draft` and `confirmed` states. Drafts can be edited. Confirmation is a service-level state transition that requires company name and GSTIN settings, at least one line, and a GST rate on every line. Confirmed quotes reject further service writes. Draft and confirmed quotes can be downloaded; a draft export is visibly marked as a draft.

Use Python `Decimal` with half-up rounding for API totals. Round line amounts and discounts to cents, allocate bill-level item discount per line, calculate GST on each line's taxable amount, add separately taxed additional charges, split intra-state tax into CGST/SGST or inter-state tax into IGST, then round the grand total to a whole rupee and expose round-off. The Excel workbook includes editable input cells and formulas implementing these same rules; keep formula logic aligned with `calculator.py`.

GST supply type is inferred from the state-code prefixes when both seller and customer GSTINs are format-valid. If it cannot be inferred, the caller-supplied supply type is retained. Format validation does not verify government registration. GST is copied from a product if present, otherwise from the configured default; without either, the draft has a warning and confirmation is blocked until a rate is supplied.

## Alternatives and tradeoffs

- **Live product joins for every quote read:** Reflects catalog corrections, but silently rewrites a quote's commercial history.
- **Store only a rendered PDF/XLSX:** Preserves appearance, but makes edits, structured history, and recalculation difficult.
- **Use floats for all arithmetic:** Convenient but can create binary rounding errors around currency boundaries.
- **One snapshot calculation and static workbook:** Strong consistency but customers cannot adjust allowed workbook inputs and see formula totals.
- **Always derive tax type from GSTIN:** Misclassifies when GSTIN is absent/invalid; current flow allows an explicit supply type in that case.

## Consequences and limits

- Snapshots preserve quote values even if product data changes; they are not a complete audit record of every user edit.
- Confirmed immutability is enforced in the quotation service, not by a database trigger. Direct database writes can bypass it.
- Excel formulas recalculate in spreadsheet software; openpyxl does not evaluate formulas. Keep formulas, number formats, validation, and Python totals aligned.
- Tax rules encode the application's current quotation policy and are not a general tax-compliance engine. Changes require domain review.
- Customer/seller details and prices are persisted in PostgreSQL and generated files; protect backups and exports.

## Implementation references

- `backend/app/models/quotation.py` — quote status, line snapshots, constraints, and line ordering.
- `backend/app/services/quotation_service.py` — snapshot creation, draft-only writes, confirmation, and Excel data.
- `backend/app/quotations/calculator.py` — Decimal totals and rounding policy.
- `backend/app/quotations/excel.py` — editable workbook and formula implementation.
- `backend/app/quotations/rules.py` — GSTIN format/state inference and printed description.
- `frontend/src/features/quotations/` — draft editing, confirmation, totals, and download workflow.

## Revisit when

Tax rules change, quotations need legally immutable signatures/version history, multiple currencies are introduced, prices need effective-date tracking, or exports must be generated server-side with recalculated cached formula values. Preserve quote snapshots and parity guarantees through those changes.
