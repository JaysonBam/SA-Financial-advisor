# South African Personal Finance Adviser

A private, local-first workspace that helps a person or household understand their finances, make better decisions, and stay on track. It is designed for Codex: you talk naturally, while the agent decides which evidence, South African rules, human perspectives, and calculators it needs.

The adviser does more than fit your life into a generic budget. It learns what matters to you, checks the numbers, searches for overlooked opportunities, compares a strong alternative, and tells you when your preferred plan is not the best-supported one.

> This is educational decision support and record-keeping software. It is not a licensed financial adviser, tax practitioner, attorney, broker, debt counsellor, or medical-scheme adviser, and it cannot transact or file on your behalf.

## What it can do

- Build a reusable profile of your household, mission, values, constraints, protected spending, risk attitude, and planning style.
- Keep goals and an approved financial plan separate from your profile, so either can change without rewriting the other.
- Archive uploaded documents unchanged, extract reusable facts, detect duplicates, and search the evidence before asking you for information you already supplied.
- Work with bank exports, SARS/eFiling spreadsheets, employment contracts, payslips, tax certificates, investment and retirement statements, insurance documents, property records, PDFs, Word files, CSVs, and Excel workbooks. Unfamiliar formats are preserved and flagged for review rather than silently discarded.
- Retrieve dated South African tax, TFSA, retirement, medical-credit, donation, capital-gains, property, and other rules from a source-linked knowledge register.
- Consult a configurable “council” of financial educators as attributed opinion, while keeping official rules separate from interpretation.
- Analyse debt, cash flow, employee benefits, tax wrappers, investments, retirement, property, insurance, medical aid, estate readiness, earning capacity, and major purchases.
- Run consistent calculators for debt payoff, goal funding, retirement deductions, financial independence, forecasts, statutory thresholds, and rent-versus-buy scenarios.
- Compare actual monthly results with your goals and approved plan, and recommend changing the plan when reality shows a better route.

## Start here

1. Clone or download the repository and open its folder as a Codex project.
2. Send this as your first message:

   > Set up this financial workspace for me and start onboarding. Explain the privacy boundary, then ask one useful question at a time. Check uploaded documents before asking me for facts, and do not save goals or a plan until I explicitly approve them.

Codex will run the safe initializer, create the private files that Git intentionally excludes, read the framework instructions, and begin a natural conversation. You never need to name a skill or run a workflow yourself.

If you prefer to initialise it manually:

```powershell
./tools/adviser.ps1 init
```

```bash
./tools/adviser.sh init
```

The initializer is idempotent: rerunning it creates missing structure and does not overwrite existing personal data.

## How to use it

Talk to it as you would talk to a thoughtful adviser. These are useful starting prompts:

- “Help me build my financial profile. I want flexibility and security, but I do not want my life to revolve around maximising money.”
- “I uploaded my employment contract and latest payslips. Check them before asking questions, then tell me whether I am missing any valuable employee benefits.”
- “I have credit-card debt, a vehicle loan, and some savings. Give me a payoff plan, but test whether using all my cash would leave me too exposed.”
- “Challenge my current savings plan. What is the strongest alternative, and what facts would make you change your recommendation?”
- “How much can I contribute to an RA and deduct this tax year? Separate the legal rule, the calculation, and whether maximising it fits my goals.”
- “I downloaded spreadsheets from eFiling. Archive and analyse them, tell me what was understood automatically, and list anything that still needs review.”
- “Compare renting with buying this flat. Include all owner costs, liquidity, concentration, tax, and a downside case.”
- “Review August. Am I on track, what changed, and should the approved budget itself be revised?”
- “Refresh the official South African rules that could affect me, show what changed, and do not update dates unless you verified the primary source.”
- “Add this YouTube channel to my council and fetch its newest two videos using Codex mode.”

Simple questions remain simple. A one-off calculation or explanation does not force a full review. Material advice draws only the relevant profile fields, evidence excerpts, dated rules, council notes, and calculations into context.

## What gets saved

Conversation is exploratory. It does **not** silently change your authoritative state.

- Your profile describes who you are and how you want advice framed.
- Goals describe outcomes you are pursuing.
- The active plan records only the budget and actions you explicitly approved.
- Decision history records approved changes.
- Originals remain unchanged; extracted text, normalized rows, snapshots, and reports are derived and traceable.

The adviser can disagree with an approved plan. It should explain why, compare the alternative, and ask before saving a revised version.

## Privacy

Personal state, uploaded documents, extracted evidence, ledgers, reports, pending transcripts, generated council notes, and API keys are excluded from Git. Keep one copy of the workspace per person or household. Do not store passwords, OTPs, CVVs, recovery codes, full card numbers, or unnecessary identity documents.

Before publishing a fork, run `git status` and confirm no personal material has been force-added. See [SECURITY.md](SECURITY.md) for the reporting and data-handling policy.

## Keeping it current

Ask Codex to refresh official rules or the council in natural language. Official-rule refreshes require current primary-source research; the local dates are never treated as proof of freshness. Council updates are incremental and can use either Codex or an optional OpenAI API key.

The repository ships a ready-to-search council of 644 curated video notes across five South African educators. These are attributed paraphrases rather than transcripts, so a fresh clone can consult the council immediately. Owners can disable members, add their own, or fetch newer videos later.

See [CONFIGURATION.md](CONFIGURATION.md) to add, remove, or update council members and choose between Codex and API note generation.

## For maintainers

- [TECHNICAL.md](TECHNICAL.md) explains routing, context control, data precedence, the folder structure, tools, and tests.
- [CONFIGURATION.md](CONFIGURATION.md) covers document adapters, knowledge refreshes, council configuration, and API mode.
- [CONTRIBUTING.md](CONTRIBUTING.md) explains safe contribution boundaries.

Released under the [MIT License](LICENSE). Financial content and third-party source material retain their own attribution and legal status; see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
