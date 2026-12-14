# ADR: Source control and private data boundary

- **Status:** Accepted
- **Decision owners:** Repository maintainers
- **Scope:** Files that may be committed and pushed to the public source repository

## Context

The working directory contains application source plus credentials, local runtime state, uploaded catalog documents, product master data, and derived extraction/search artifacts. Some of those materials are useful for the local installation but are not needed to understand or build the application. Catalog data may be copyrighted or commercially sensitive; customer/order/quote data is business-sensitive.

## Decision

Commit source code, migrations, tests that do not expose private catalog rows, safe configuration templates, dependency locks, and explanatory documentation. Do not commit real environment files, uploaded PDFs, proprietary workbooks, extracted product/review exports, vector databases, runtime databases, local virtual environments, node modules, build output, or tool runtime state. The root `.gitignore` encodes the current exclusions, and `docs/data-and-security.md` documents their reason.

Environment templates may contain placeholder values and local-only URLs. Treat templates as public and never place a functioning credential in one. Catalog-derived examples and tests must use synthetic references/specifications or remain in an authorized private fixture set.

## Alternatives and tradeoffs

- **Commit all working-directory files:** Makes one clone resemble the original workstation, but leaks credentials/business data, creates large binary history, and captures generated or machine-specific state.
- **Commit no sample or test material:** Minimizes data exposure, but reduces reproducibility and developer confidence. Keep generic tests and synthetic examples where they are useful.
- **Put catalog assets in a public release:** Simplifies a particular demo, but redistributes source material. This requires an explicit right to redistribute and a separate asset/version policy.
- **Use Git LFS for private binaries:** Reduces ordinary Git object size, but does not make private data access-controlled when the repository is public.

## Consequences and limits

- `.gitignore` prevents accidental additions in normal workflows; it cannot remove files already tracked or scan for secrets.
- Always inspect the staged file list and review for credentials/private data before committing. Review history too if private content was previously committed.
- If an actual secret enters Git history, rotate it; a later deletion does not revoke it. History rewriting may be needed depending on exposure and repository policy.
- Runtime Chroma indexes and uploaded PDFs are excluded because they can reveal the source catalog. Catalog vector data is not anonymous merely because it is binary.
- The current edition-specific importer expects a local curated workbook. The source code may describe that path, while the workbook itself remains excluded.
- The catalog-specific regression suite contains product details and is excluded. Authorized local data holders can run checks with private fixtures.
- Public code does not imply public data rights. Verify any future fixtures, screenshots, and generated documents separately.

## Implementation references

- `.gitignore` — repository-level exclusions.
- `backend/.gitignore` and `frontend/.gitignore` — component-local ignore rules.
- `backend/.env.example` and `frontend/.env.example` — safe configuration templates.
- `docs/data-and-security.md` — runtime data, operational security, and current excluded paths.
- `backend/tests/unit/test_livia_order.py` — intentionally excluded catalog-specific regression file.

## Revisit when

The repository becomes private, redistribution rights change, CI needs approved fixture assets, or a managed data package is introduced. Reassess access controls and Git history; a private repository still requires appropriate data handling.
