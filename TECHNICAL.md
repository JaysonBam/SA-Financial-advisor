# Technical structure

This document describes how to extend the framework without making the agent load the repository indiscriminately.

## Runtime model

`AGENTS.md` is the small operating contract. Codex decides whether ordinary conversation is enough or whether one primary skill adds value. The six active skills live in `.agents/skills/`; specialist depth lives in conditionally loaded references and topic playbooks instead of more top-level skills.

The normal retrieval path is:

```mermaid
flowchart LR
    Q[Natural question] --> B[Compact adviser brief]
    B --> E{Personal evidence needed?}
    E -->|yes| I[Document-index search]
    I --> X[Selected bounded excerpts]
    E -->|no| K{Enough information?}
    X --> K
    K -->|no| F[State known baseline and ask one focused follow-up]
    K -->|yes| D{Dated fact needed?}
    D -->|yes| R[Relevant rules and primary URLs]
    D -->|no| C{Material advice?}
    R --> C
    C -->|yes| V[Progressive council retrieval]
    C -->|no| A[Answer or calculate]
    V --> S[One validated snapshot and synthesis]
    S --> A
```

The point is selective context, not minimum context at any cost. Evidence metadata is searched before bodies; council titles before overviews; overviews before selected context. Missing evidence remains unknown.

The clarification boundary sits after local retrieval and before deeper research or a recommendation. If a missing fact, preference, scope, or goal could materially change the analysis, the agent states the relevant known baseline and asks the smallest useful follow-up. It does not ask for information already present in the profile or evidence, and it proceeds with assumptions only when they are explicit, conditional, and still produce a useful reversible answer.

## Repository map

| Path | Role | Git policy |
|---|---|---|
| `AGENTS.md` | Global routing, advice, evidence, and safety contract | Tracked |
| `.agents/skills/` | Six automatically selected capabilities | Tracked |
| `person/` | Profile, goals, approved plan, decisions, compact brief | README tracked; state ignored |
| `records/` | Inbox, immutable originals, extraction, ledger, overrides, snapshots | README tracked; data ignored |
| `knowledge/rules/` | Dated rules, source register, parameters, primary-source snapshots | Tracked |
| `knowledge/council/` | Member configuration plus curated public-source research notes | Curated JSON tracked; transcripts and operational files ignored |
| `knowledge/playbooks/` | Shared reasoning standards and conditional topic depth | Tracked; migration archive ignored |
| `tools/` | Initializer, ingestion, retrieval, calculators, reports, schemas, tests | Tracked |
| `reports/` | Rebuildable current and historical views | README tracked; outputs ignored |

## State and precedence

`person/profile.yml`, `person/goals.yml`, and `person/active-plan.yml` are separate authoritative records. The brief is a compact derived entry point. Discussion can explore anything, but state changes require explicit approval and are written to decision history.

Data precedence is:

1. Immutable originals
2. Approved overrides
3. Evidence-linked ledger rows
4. Dated rules
5. Snapshot calculations
6. Narrative reports

A later report cannot silently overwrite evidence. A spreadsheet or report is a view, not source data.

## Initialization

`tools/workspace_init.py` contains the canonical private directory list and CSV headers. `adviser init` creates missing files and calls the person-state initializer. It never overwrites an existing file, so agents can safely run it when the compact brief is missing.

The core toolchain uses the Python standard library. Install `tools/requirements.txt` for PDF and Excel extraction. Council discovery and transcript fetching have separate optional dependencies in `tools/requirements-council.txt`.

PowerShell users can call `tools/adviser.ps1`; macOS and Linux users can call `tools/adviser.sh`; all platforms can call `python tools/adviser.py` directly.

## Document pipeline

`ingest` moves each inbox file into a content-addressed originals path and verifies the hash. Extraction supports text, Markdown, CSV, JSON, JSON-compatible YAML, PDF, DOCX, XLSX, and XLSM. It limits document size, PDF pages, worksheets, rows, and columns. Unsupported, encrypted, image-only, or ambiguous material is indexed as `needs_review`.

Classification is open-ended: an unfamiliar document is still archived and indexed even when no predefined type matches. Adding a document type improves routing; it is not required for preservation. Only reconciled, explicitly shaped transaction CSVs are promoted automatically. Other extracted facts remain evidence candidates until reviewed.

## Rules and council

Rules are structured retrieval aids linked to primary URLs. `knowledge-check` reports aging and effective-date issues; the `financial-knowledge` skill governs live verification and coordinated updates. A timestamp change without source verification is invalid maintenance.

The council is opinion, not consensus or ground truth. `council.json` tracks enabled members. The repository includes a curated JSON seed archive so a clone works immediately; raw captions, pending transcripts, scraper checkpoints, logs, and Markdown intermediates remain ignored. Search remains progressive:

1. `council search` returns lightweight metadata.
2. `--stage overview` opens only shortlisted summaries.
3. `council inspect` selects bounded passages from one full note.

Disabling a member excludes them from rebuilt indexes without deleting the local archive.

`council audit` verifies that distributable JSON contains no transcript or legacy source-note fields. It also enforces short, cross-platform paths: `videos/<video_id>.json` and `context/<video_id>.json`. Maintainers run `council audit --repair` before committing a refreshed archive.

## CLI surface

Run `python tools/adviser.py --help` for the complete surface. The main groups are:

| Command | Purpose |
|---|---|
| `init` | Create missing private state and record scaffolding |
| `ingest`, `evidence`, `snapshot` | Preserve, retrieve, and freeze personal evidence |
| `rules`, `knowledge-check` | Retrieve and audit dated official knowledge |
| `council ...` | Retrieve and maintain attributed viewpoints |
| `calculate`, `goal-plan`, `debt-plan`, `forecast`, `rent-vs-buy` | Reusable assumption-visible calculations |
| `opportunities` | Surface evidence-triggered alternatives without prescribing blindly |
| `state ...` | Read or explicitly approve profile, goal, and plan changes |
| `report`, `validate`, `metrics`, `score` | Review and derived reporting |

## Workbooks

The Markdown report is portable. The optional six-sheet workbook builder uses Codex's bundled artifact runtime and is best invoked by asking Codex to rebuild the workbook. It is a derived convenience view and is not required for advice, ingestion, calculations, or tests.

## Tests and release checks

The test suite uses temporary workspaces and no network:

```bash
python -m unittest discover -s tools/tests -v
python tools/validate_skills.py
python tools/adviser.py knowledge-check
```

CI runs initialization, ledger validation, skill validation, and all unit/integration tests. A release should also be cloned into a new temporary directory and initialized there to prove that ignored owner data is not an accidental dependency.
