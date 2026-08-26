# Contributing

Contributions are welcome when they preserve privacy, evidence traceability, South African grounding, and selective context retrieval.

## Before opening a change

1. Do not include personal profiles, statements, extracted text, ledger rows, reports, pending or raw transcripts, credentials, or identifiers. Curated council JSON may be contributed only for public sources after `council audit` passes.
2. Use synthetic fixtures in tests. Never “anonymise” real financial records and commit them.
3. Prefer current primary authorities for legal and regulatory claims. Record jurisdiction, effective dates, retrieval date, boundary, source URL, and verification requirement.
4. Keep opinions attributed. Do not turn a council member's view into a rule.
5. Extend an existing skill or conditionally loaded reference before adding another active skill.
6. Preserve backward compatibility for approved state and immutable originals, or provide a verified migration.

Run:

```bash
python tools/adviser.py init
python tools/adviser.py validate
python tools/validate_skills.py
python -m unittest discover -s tools/tests -v
```

Changes to rules, schemas, calculations, normalization, or approval semantics need focused tests. Financial calculations must expose assumptions and should use decimal/cent rounding where cash schedules require it.

## Pull requests

Explain what changed, why it was necessary, how it was verified, and any migration or regulatory risk. A pull request must not depend on the maintainer's ignored local archive or private state.
