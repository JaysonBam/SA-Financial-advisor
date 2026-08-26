# Knowledge and council maintenance

Run `tools/adviser.ps1 knowledge-check` first. For every stale, expired, upcoming, or decision-critical entry, open the current primary source and verify the effective date, tax year, boundary, aggregation basis, and source URL. Update `source-register.csv`, `threshold-register.csv`, and the dated tax parameter JSON together; add or change tests for consequential values. Never infer current law from an old local PDF or merely replace `retrieved_at`.

Run `council status` before council work. `council update --member-id ID --mode codex` retrieves only unseen captions into ignored pending JSON; turn one pending transcript at a time into the required four-section note and finalize it. `--mode api --model MODEL` uses `OPENAI_API_KEY` outside Codex and must be an explicit choice. Add, disable, or re-enable members with `council add`, `remove`, or `enable`. Rebuild indexes after manual archive repair.

Council notes must paraphrase and attribute the source. Preserve reasoning, material figures as speaker claims, assumptions, incentives, omissions, and cautions. Do not reproduce full transcripts and never promote council claims into the rules register without primary verification.
