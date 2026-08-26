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

   > Set up my financial workspace.

Codex will run the safe initializer, create the private files that Git intentionally excludes, read the framework instructions, and begin a natural conversation. You never need to name a skill or run a workflow yourself.

## How to use it

Talk to it as you would talk to a thoughtful adviser. You do not need special commands or financial knowledge.

Useful starting prompts can be as simple as:

- “Help me get set up.”
- “Am I getting everything I can from my employee benefits?”
- “What is the smartest way to handle my debt?”
- “Does my savings plan actually make sense?”
- “How much should I put into my RA?”
- “I added my eFiling spreadsheets. What do they show?”
- “Should I rent or buy this flat?”
- “How did I do in August?”
- “Please update the South African financial rules.”
- “Add this YouTube channel to my council.”

The adviser will use information you have already provided. If something important is missing, it will explain what it knows and ask a focused question instead of guessing. Simple questions remain simple.

## What gets saved

Conversation is exploratory. It does **not** silently change your authoritative state.

- Your profile describes who you are and how you want advice framed.
- Goals describe outcomes you are pursuing.
- The active plan records only the budget and actions you explicitly approved.
- Decision history records approved changes.
- Originals remain unchanged; extracted text, normalized rows, snapshots, and reports are derived and traceable.

The adviser can disagree with an approved plan. It should explain why, compare the alternative, and ask before saving a revised version.

## Privacy

Your personal profile, documents, financial records, and reports stay local and are excluded from Git. Keep one copy of the workspace per person or household. Do not store passwords, OTPs, CVVs, recovery codes, full card numbers, or unnecessary identity documents.

The included council contains curated notes, not raw transcripts. Before publishing your own version, ask Codex to check that no personal information has been included. See [SECURITY.md](SECURITY.md) for more detail.

## Keeping it current

Ask the adviser to update the South African rules or council whenever you want it refreshed.

The repository ships a ready-to-search council of 644 curated video notes across five South African educators. These are attributed paraphrases rather than transcripts, so a fresh clone can consult the council immediately. Owners can disable members, add their own, or fetch newer videos later.

Advanced users can see [CONFIGURATION.md](CONFIGURATION.md) to customise the council.

## For maintainers

- [TECHNICAL.md](TECHNICAL.md) explains routing, context control, data precedence, the folder structure, tools, and tests.
- [CONFIGURATION.md](CONFIGURATION.md) covers document adapters, knowledge refreshes, council configuration, and API mode.
- [CONTRIBUTING.md](CONTRIBUTING.md) explains safe contribution boundaries.

Released under the [MIT License](LICENSE). Financial content and third-party source material retain their own attribution and legal status; see [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
