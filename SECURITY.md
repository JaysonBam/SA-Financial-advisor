# Security and privacy policy

## Report a vulnerability

Use the repository host's private security-reporting feature. Do not open a public issue containing personal financial data, credentials, exploitable details, or a sample drawn from a real household.

## Data boundary

This project is local-first. Git ignores authoritative personal state, uploads, originals, extracted evidence, ledgers, snapshots, reports, raw or pending council transcripts, and common secret files. The tracked council archive contains only attributed notes derived from public sources. Contributors should still inspect staged files because `git add -f` can bypass ignore rules.

Never request or store passwords, OTPs, CVVs, recovery codes, full card numbers, private keys, or unnecessary identity documents. Mask account, policy, tax, and identity numbers in screenshots or diagnostics. Obtain explicit consent before handling another adult's data and use one workspace copy per person or household.

## External services

Core initialization, calculation, retrieval, and tests do not require network access. Live source verification, YouTube discovery, transcript retrieval, and optional OpenAI API note generation contact external services and are subject to those services' terms and data controls.

API keys belong in environment variables. API mode uses `store: false`, but users must still decide whether sending a public transcript is acceptable and review current provider policies. Personal evidence must not be sent through the council-note path.

## Financial safety

The project does not transact, file returns, contact providers, replace authorised advice, or make irreversible decisions. Material outputs must show dates, sources, assumptions, unknowns, and conditions that could reverse the recommendation. Complex tax, legal, debt-review, trust, estate, insurance, cross-border, and product-replacement matters require the relevant authorised professional.
