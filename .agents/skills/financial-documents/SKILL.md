---
name: financial-documents
description: Handle newly uploaded or existing personal financial evidence: archive and hash originals, extract supported local files, classify and index them, detect duplicates, create normalization candidates, reconcile safe rows, find facts such as employment benefits, and build shared snapshots. Use when files were added, evidence coverage is questioned, or an answer should first check uploaded records. Do not use for a purely hypothetical question with no relevant personal evidence.
---

# Financial documents

Start with `records/document-index.csv`; never scan every original. For new files run `tools/adviser.ps1 ingest`. Preserve archive hashes and report unreadable, encrypted, unsupported, duplicate, or ambiguous items.

For a question, run `evidence search --query "..."`; inspect only shortlisted source IDs with a bounded, question-specific query. Search before asking the person for a contract, statement, benefit, balance, contribution, or policy they may already have uploaded.

Treat extracted clauses and normalized rows as candidates until their ownership, dates, units, signs, and totals reconcile. Never infer TFSA contribution room from balance or employment benefits from a filename. Use `snapshot --as-of YYYY-MM-DD` before material analysis and return its snapshot and evidence IDs.
