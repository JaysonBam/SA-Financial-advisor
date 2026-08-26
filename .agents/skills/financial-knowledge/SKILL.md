---
name: financial-knowledge
description: Retrieve or refresh current South African personal-finance ground truth and attributed human perspectives. Use when a question depends on tax years, TFSA or retirement limits, medical credits, donations, capital gains, Regulation 28, two-pot rules, property or deposit rules, deadlines, provider mechanics or fees, current lawful options, source conflicts, or what the council says. Do not use for timeless arithmetic or casual discussion that needs no current fact.
---

# Financial knowledge

For rules, run `tools/adviser.ps1 rules --query "..." --as-of YYYY-MM-DD`. Prefer enacted law and official regulators, then current provider documents for mechanics. Treat a local parameter as a retrieval aid, not proof; follow its primary URL and re-verify material changeable claims before action. Resolve conflicts by effective date and authority, never by averaging.

For human perspectives, use `council search` metadata first, `--stage overview` only for plausible titles, and `council inspect` only when selected reasoning may alter the answer. Seek relevant disagreement and contributor diversity without meeting a quota. Treat all council content as `human_viewpoint`; retain author, title, date precision, recommendation, reasoning, assumptions, incentives, and omissions.

Report the effective date or tax year, retrieval date, boundary and aggregation basis, sources, conflicts, and live-verification need. Distinguish rules from opinions and explain how either applies—or does not apply—to the person.

For a maintenance request, follow `references/maintenance.md`. A refresh is not a blind timestamp change: verify official sources, update structured registers and tests, then refresh enabled council members separately. Never make a paid API or large batch call without the person's explicit choice.
