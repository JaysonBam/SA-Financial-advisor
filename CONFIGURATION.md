# Configuration and maintenance

Most people can use the workspace entirely through natural conversation. This guide is for people who want to change sources, run maintenance manually, or use the optional API path.

## Initial setup

Ask Codex:

> Initialise this workspace, check that its dependencies and private folders are ready, then start profile onboarding.

Manual setup is also available:

```bash
python tools/adviser.py init
python -m pip install -r tools/requirements.txt
python tools/adviser.py validate
```

Initialization does not install packages or overwrite state. The document packages are needed only for PDF and Excel extraction.

## Documents

Place files in `records/inbox/` or attach them and ask Codex to ingest them. The built-in adapters support TXT, Markdown, CSV, JSON, YAML, PDF, DOCX, XLSX, and XLSM.

To add a document type, extend `DOCUMENT_TYPES` and, when useful, `TOPIC_TERMS` in `tools/ingestion/documents.py`. This improves classification but does not restrict archival: unknown formats and types remain indexed for review. Add a test fixture before enabling automatic normalization for a new spreadsheet shape.

## Official South African knowledge

The structured registers are under `knowledge/rules/`. Their dates state when this repository last checked a source; they do not guarantee that a rule is still current.

Useful prompts are:

- “Check which official sources are stale or outside their effective period.”
- “Refresh the South African personal-tax and retirement limits for the current tax year. Use current primary sources, show every change, and run the tests.”
- “Verify only the TFSA and retirement rules needed for this decision; do not refresh unrelated material.”

The local pre-check is:

```bash
python tools/adviser.py knowledge-check
```

A proper refresh verifies legislation, SARS, National Treasury, FSCA, or another responsible primary authority; updates the source register, threshold register, and dated tax JSON consistently; and changes tests for consequential numbers. It must not merely advance `retrieved_at`.

## Council members

The tracked member list is `knowledge/council/council.json`. The repository also ships curated JSON notes and search indexes for immediate use. Raw captions, pending transcripts, scraper checkpoints, CSVs, logs, and Markdown intermediates remain local and ignored by Git.

List or inspect the configuration:

```bash
python tools/adviser.py council members
python tools/adviser.py council status
```

Add a member with a channel URL, `@handle`, or channel name. A known seed video helps disambiguate a plain name:

```bash
python tools/adviser.py council add --name "Example Educator" --channel "@example" --member-id example-educator
python tools/adviser.py council add --name "Example Educator" --channel "Example Educator South Africa" --seed-video-id VIDEO_ID
```

“Remove” is intentionally reversible: it disables the member and rebuilds the index but leaves existing local notes untouched.

```bash
python tools/adviser.py council remove --member-id example-educator
python tools/adviser.py council enable --member-id example-educator
```

Delete an archive directory manually only if you genuinely want to destroy the local notes.

## Updating council videos with Codex

Install the optional discovery and transcript packages once:

```bash
python -m pip install -r tools/requirements-council.txt
```

Then ask:

> Update the newest three videos from every enabled council member using Codex mode. Process one pending transcript at a time, write attributed JSON notes, finalize them, and tell me which videos failed.

The underlying command is incremental:

```bash
python tools/adviser.py council update --member-id example-educator --mode codex --max-new 3
python tools/adviser.py council update --all --mode codex --max-new 3
```

It discovers unseen videos, retrieves available captions, and writes ignored pending JSON. Codex creates a separate note with exactly these fields:

```json
{
  "overview": "Short orientation to the source's argument.",
  "summary": "Faithful attributed explanation of the reasoning.",
  "detailed_takeaways": ["Material point, presented as the speaker's view."],
  "research_cautions": ["Claims, incentives, omissions, and facts requiring verification."]
}
```

Codex then runs `council finalize` for that pending/note pair. Finalization validates the shape, writes the video and context JSON, removes the temporary transcript, and rebuilds both indexes. Full transcripts are not retained as final notes.

Before publishing refreshed notes, run:

```bash
python tools/adviser.py council audit --repair
python tools/adviser.py council rebuild
python tools/adviser.py council audit
```

The final audit must report `public_archive_safe: true`.

## Updating council videos with the OpenAI API

API mode performs the same discovery and transcript work but sends each transcript to the OpenAI Responses API outside the Codex conversation. It consumes API billing rather than Codex usage. It is always opt-in and requires an explicit model available to your API project.

Set secrets only in the process environment—never in this repository:

```powershell
$env:OPENAI_API_KEY = "..."
$env:OPENAI_COUNCIL_MODEL = "your-model-id"
python tools/adviser.py council update --member-id example-educator --mode api --max-new 3
```

```bash
export OPENAI_API_KEY="..."
export OPENAI_COUNCIL_MODEL="your-model-id"
python tools/adviser.py council update --member-id example-educator --mode api --max-new 3
```

The request uses `store: false` and structured JSON output. Review your account's current model access, pricing, and data controls before using it. The implementation follows the official [Responses API](https://developers.openai.com/api/reference/resources/responses/methods/create) and [API quickstart](https://platform.openai.com/docs/quickstart/make-your-first-api-request).

Failed videos are reported individually, so a bad caption or API response does not discard successful notes. No API mode runs automatically, and no key or chosen model is committed.

## Changing the adviser

- Edit `knowledge/playbooks/adviser-personality.md` for tone and challenge style.
- Edit `knowledge/playbooks/config/advisor-defaults.yml` for planning defaults.
- Add specialist depth under `knowledge/playbooks/topics/` and link it conditionally from an existing skill.
- Add a new active skill only when it represents a genuinely distinct intent. Run `python tools/validate_skills.py`; the deliberate default is six discoverable skills.
- Change schemas under `tools/schemas/` and update initializer headers, ingestion logic, and tests together.

Keep `AGENTS.md` short. Put detailed procedures in references so ordinary questions do not pay their context cost.
