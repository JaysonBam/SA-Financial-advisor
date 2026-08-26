# Evidence and knowledge controls

`rules/` contains dated official sources, the source register, thresholds, and machine-readable tax parameters. `council/` contains attributed South African human viewpoints, not ground truth. `playbooks/` contains durable methods, standards, preferences, and reference notes. Never copy a legal limit into a skill; local PDFs are snapshots, not automatically current law.

Before a material recommendation, tax calculation, filing, product comparison, or property decision:

1. Check the parameter's effective tax year/date.
2. Open the official source URL and verify it is still current.
3. Prefer enacted law or current regulator guidance over Budget proposals or old FAQs.
4. Record the report's `as_of`, sources, assumptions, and any conflict.
5. Escalate if authority is ambiguous or facts are complex.

## Bounded retrieval

- Use `tools/adviser.ps1 rules --query "..." --as-of YYYY-MM-DD` for dated local ground truth. The result carries effective dates, source IDs, primary URLs, freshness, and an explicit live-verification flag.
- Use `tools/adviser.ps1 council search --query "..."` to shortlist titles from the lightweight index. Open shortlisted overviews with `--stage overview`; use `council inspect` only for selected items whose reasoning may alter the decision.
- Council material is always `human_viewpoint`. A source count or apparent consensus is never a vote for suitability, and all consequential claims still require current primary evidence.
