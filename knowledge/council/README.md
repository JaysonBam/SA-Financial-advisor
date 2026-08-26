# Council of financial educators

The council holds attributed interpretations and implementation ideas from public financial educators. It is useful for challenging a plan and seeing how different people reason, but it is never a vote, ground truth, or personalised professional advice.

`council.json` is the tracked member configuration. The repository includes lightweight video JSON, fuller context JSON, and global indexes for the curated seed council, allowing a fresh clone to retrieve viewpoints immediately. Notes are attributed paraphrases, not transcripts.

Raw captions, pending transcripts, Markdown intermediates, scraper checkpoints, logs, and operational CSVs are excluded from Git. Run `council audit` before publishing an updated archive.

Retrieval opens progressively: metadata, then selected overviews, then bounded context from a shortlisted item. Every consequential legal, tax, product, fee, performance, or provider claim still requires current primary verification.

Use `python tools/adviser.py council --help` for commands. [CONFIGURATION.md](../../CONFIGURATION.md) explains adding, disabling, re-enabling, and refreshing members with either Codex or the optional OpenAI API.
