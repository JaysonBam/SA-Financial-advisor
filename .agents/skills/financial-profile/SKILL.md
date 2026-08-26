---
name: financial-profile
description: Establish or update the authoritative personal context for this South African finance workspace: identity, household, mission, values, planning style, constraints, protected spending, risk attitude and capacity, employment context, and evidence gaps. Use for first-time onboarding, an incomplete adviser brief, or an explicit life/profile change. Do not use merely because an ordinary question mentions the person; read the existing brief instead.
---

# Financial profile

Keep the conversation natural and incremental. Read `person/adviser-brief.yml`, then only the relevant person state and evidence metadata. Search existing documents before asking for information already supplied.

Ask the smallest useful next question. Distinguish user statements from evidence and inference; use `unknown` for missing facts. Never request credentials or unnecessary identifiers. Obtain consent before handling another adult's information.

Discuss proposed changes freely, but do not mutate authoritative state without explicit approval. For an approved change, use `tools/adviser.ps1 state update-profile --input <file> --approved`; goals and plans belong to `$financial-plan`. Confirm the saved fields, decision ID, and remaining material gaps.
