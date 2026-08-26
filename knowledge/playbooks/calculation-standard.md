# Calculation and evidence standard

This standard applies to every financial skill, report, workbook, script, and sub-agent in this workspace. It is a control system for educational decision support, not a promise that a model is correct or a substitute for an authorised professional.

## One validated snapshot

- Parallel reviewers receive the same read-only, dated snapshot. They may not invent replacement totals.
- A synthesis stops when income, spending, assets, liabilities, contributions, or ownership do not reconcile within the stated tolerance.
- Missing evidence is `unknown`, never zero. Zero is valid only when a source confirms zero.
- Every derived row retains its `source_file_id`, approved override status, snapshot ID, calculation ID, and parameter or assumption-set ID.

## Classify every material claim

Label material content as one of: `confirmed_fact`, `user_statement`, `legal_rule`, `provider_fact`, `empirical_evidence`, `calculation`, `assumption`, `rule_of_thumb`, `project_inference`, or `unknown`.

1. South African legal and tax rules require current enacted law or an official regulator/administrator source. An official summary is a cross-check, not a replacement for enacted text when they conflict.
2. Provider rates, fees, eligibility, access, and mechanics require a current provider document. Provider marketing cannot establish suitability or safety.
3. Market, economic, and demographic statistics require the relevant official/statistical source or a documented regulator-grade dataset.
4. Blogs, videos, podcasts, and influencers may generate questions. They may not establish a legal limit, expected return, product recommendation, or safety claim.

Financial Advice Library items must be labelled `human_viewpoint`. For each material viewpoint, retain the contributor and source item, the publication or recording date when known, the recommendation and reasoning, the relevant assumptions, and any disclosed or apparent limitation. An old source is not automatically wrong: its underlying principle may remain sound, but its numbers, products, rules, and surrounding conditions may be obsolete. Preserve the principle as opinion evidence, flag its age, and re-verify every time-sensitive claim as of the report date. Corroboration by several contributors is still opinion evidence: independently verify consequential claims and derive suitability from the person's validated facts, not from a vote count.

## Numeric-rule checklist

For every limit, threshold, minimum, maximum, rate, deadline, or allowance record:

- jurisdiction, tax year or effective period, retrieval date, source ID, and whether live verification is required;
- inclusive or exclusive boundary, units, aggregation basis, owner, per-account versus per-person scope, and calendar versus tax-year scope;
- annual and lifetime interaction, carry-forward, withdrawal/re-contribution treatment, correction route, and consequence or penalty;
- current evidenced usage, remaining headroom, an optional user-approved safety buffer, and status: `unknown`, `below_minimum`, `within_range`, `near_limit`, or `over_limit`;
- tests at the boundary and immediately below and above it.

Never call a statutory cap a target. Never recommend using the final rand of contribution room when records are incomplete or pending contributions could post.

## Calculation ledger

Every material calculated result must publish or retain:

- `calculation_id`, method and version, `as_of`, input hash, source row IDs, parameter set, and assumption set;
- currency, units, time basis, cash-flow sign convention, contribution timing, compounding convention, rounding rule, and tolerance;
- exact formula or period-by-period method;
- confirmed inputs, assumptions, exclusions, warnings, and variables that can reverse the result;
- primary result plus an independent arithmetic or implementation check where practical.

Use decimal arithmetic and explicit cent-rounding for statutory currency and contractual debt schedules. Floating point is acceptable for scenario simulation, with tolerances stated.

## Forecast controls

- A forecast is a conditional model, not a prediction or promise.
- Keep nominal and real values separate. Convert using the exact Fisher relationship when both inflation and nominal return are supplied.
- Deterministic outputs use at least low/base/high scenarios for material uncertain inputs.
- A probability may appear only after an actual, reproducible simulation. Record seed, trial count, distribution or historical-data provenance, correlations, fees, tax, cash-flow timing, success definition, and limitations.
- Never manufacture percentiles or success rates from multipliers, score bands, or projected-value ratios.
- Do not increase assumed returns to make an infeasible plan appear feasible. Expose the gap and model controllable levers.

## Verification gates

Before presenting a material recommendation:

1. Reconcile raw evidence to canonical rows and canonical rows to the result.
2. Validate units, dates, ownership, aggregation scope, and signs.
3. Check statutory and contractual bounds.
4. Tie closed-form results to a period-by-period schedule or spreadsheet formula when their assumptions match.
5. Run edge cases: zero rate, negative return, insufficient payment, missing values, tax-year boundary, over-limit contribution, partial period, and early termination where relevant.
6. Show sensitivities and uncertainty; do not hide a default.
7. Identify professional-review triggers before an irreversible, product-specific, legal, tax-filing, debt-review, retirement-withdrawal, or large transaction decision.

## Open option universe

The user's examples are not the option set. First define the goal, constraints, eligibility, liquidity, risk capacity, tax position, job benefits, and decision horizon. Then research all materially relevant categories currently available in South Africa, plus international options that are lawful and practically accessible. Screen candidates on evidence, total cost, tax, liquidity, protection, counterparty/provider risk, concentration, reversibility, administration burden, and goal fit. A named product is a comparison candidate, never a popularity-based prescription.
