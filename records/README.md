# Normalized records

`inbox/` receives new uploads. `originals/` stores immutable, content-hashed evidence. `ledger/` holds normalized longitudinal CSV records linked back to that evidence by `source_file_id`; `extracted/` holds reusable document text and metadata. Corrections belong in `overrides.csv`; never edit original uploads. `snapshots/` preserves dated analytical state and reconciliations.

The workbook is regenerated from these records and approved person state. It is not authoritative input and must not be used to overwrite originals, approved decisions, or ledger rows.

## Document lifecycle

1. Put new files in `inbox/` and run `tools/adviser.ps1 ingest`.
2. The pipeline moves each file to a content-addressed path in `originals/`, verifies its hash, extracts reusable local text, and updates `document-index.csv` incrementally.
3. Search existing evidence with `tools/adviser.ps1 evidence search --query "employee benefits"`. The search ranks metadata first and returns only bounded excerpts from matching documents.
4. Ambiguous signs, ownership, formats, or reconciliation failures remain `needs_review`; they are not promoted into the ledger.
5. Build a shared read-only analysis input with `tools/adviser.ps1 snapshot --as-of YYYY-MM-DD`.
