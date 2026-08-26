# Council of financial educators

The council holds attributed interpretations and implementation ideas from public financial educators. It is useful for challenging a plan and seeing how different people reason, but it is never a vote, ground truth, or personalised professional advice.

`council.json` is the only tracked member configuration. Each enabled member may have a local JSON archive with lightweight video notes and fuller context. Generated archives, indexes, captions, and pending transcripts are excluded from Git so a fork can choose its own council and avoid redistributing source material.

Retrieval opens progressively: metadata, then selected overviews, then bounded context from a shortlisted item. Every consequential legal, tax, product, fee, performance, or provider claim still requires current primary verification.

Use `python tools/adviser.py council --help` for commands. [CONFIGURATION.md](../../CONFIGURATION.md) explains adding, disabling, re-enabling, and refreshing members with either Codex or the optional OpenAI API.
