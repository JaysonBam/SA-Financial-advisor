"""JSON-native maintenance for the local council of public educators."""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Callable


CONFIG_RELATIVE = Path("knowledge/council/council.json")
MEMBER_ID = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*$")
VIDEO_ID = re.compile(r"^[A-Za-z0-9_-]{6,20}$")
FORBIDDEN_PUBLIC_KEYS = {"transcript", "raw_transcript", "caption", "caption_text", "note_markdown", "source_note"}


def now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def _atomic_json(path: Path, payload: Any, compact: bool = False) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(path.suffix + ".tmp")
    if compact:
        text = json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n"
    else:
        text = json.dumps(payload, ensure_ascii=False, indent=2) + "\n"
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(path)


def _slug(value: str) -> str:
    value = re.sub(r"[^a-z0-9]+", "-", value.lower()).strip("-")
    return value or "council-member"


def _safe_folder(value: str) -> str:
    if not value or value in {".", ".."} or Path(value).name != value or any(char in value for char in '<>:"/\\|?*'):
        raise ValueError("Council folder must be one safe directory name")
    return value


def load_config(root: Path) -> dict[str, Any]:
    path = root / CONFIG_RELATIVE
    if not path.exists():
        raise ValueError(f"Missing council configuration: {CONFIG_RELATIVE.as_posix()}")
    payload = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(payload.get("members"), list):
        raise ValueError("council.json must contain a members array")
    identifiers = set()
    for member in payload["members"]:
        identifier = member.get("member_id", "")
        if not MEMBER_ID.fullmatch(identifier) or identifier in identifiers:
            raise ValueError(f"Invalid or duplicate council member_id: {identifier!r}")
        identifiers.add(identifier)
        _safe_folder(member.get("folder", ""))
    return payload


def save_config(root: Path, payload: dict[str, Any]) -> None:
    payload["updated_at"] = now()
    _atomic_json(root / CONFIG_RELATIVE, payload)


def list_members(root: Path) -> dict[str, Any]:
    config = load_config(root)
    return {
        "members": config["members"],
        "enabled_count": sum(bool(member.get("enabled", True)) for member in config["members"]),
        "configuration": CONFIG_RELATIVE.as_posix(),
    }


def add_member(root: Path, name: str, channel_ref: str, member_id: str | None = None, seed_video_id: str | None = None) -> dict[str, Any]:
    if not name.strip() or not channel_ref.strip():
        raise ValueError("Council name and YouTube channel reference are required")
    config = load_config(root)
    identifier = member_id or _slug(name)
    if not MEMBER_ID.fullmatch(identifier):
        raise ValueError("member_id must contain lowercase letters, digits, and single hyphens")
    if seed_video_id and not VIDEO_ID.fullmatch(seed_video_id):
        raise ValueError("seed_video_id does not look like a YouTube video ID")
    if any(member["member_id"] == identifier for member in config["members"]):
        raise ValueError(f"Council member already exists: {identifier}")
    member = {
        "member_id": identifier,
        "name": name.strip(),
        "folder": _safe_folder(identifier),
        "channel_ref": channel_ref.strip(),
        "seed_video_id": seed_video_id,
        "enabled": True,
        "added_at": now(),
    }
    config["members"].append(member)
    config["members"].sort(key=lambda item: item["name"].casefold())
    save_config(root, config)
    return {"added": member, "archive_policy": "Generated notes remain local and are excluded from Git."}


def set_enabled(root: Path, member_id: str, enabled: bool) -> dict[str, Any]:
    config = load_config(root)
    member = next((item for item in config["members"] if item["member_id"] == member_id), None)
    if member is None:
        raise ValueError(f"Unknown council member: {member_id}")
    member["enabled"] = enabled
    member["updated_at"] = now()
    save_config(root, config)
    rebuilt = rebuild_indexes(root)
    return {
        "member_id": member_id,
        "enabled": enabled,
        "local_archive_deleted": False,
        "indexed_video_count": rebuilt["video_count"],
    }


def _member(root: Path, member_id: str) -> dict[str, Any]:
    member = next((item for item in load_config(root)["members"] if item["member_id"] == member_id), None)
    if member is None:
        raise ValueError(f"Unknown council member: {member_id}")
    if not member.get("enabled", True):
        raise ValueError(f"Council member is disabled: {member_id}")
    return member


def _known_video_ids(root: Path, member: dict[str, Any]) -> set[str]:
    directory = root / "knowledge" / "council" / member["folder"] / "json" / "videos"
    known = set()
    for path in directory.glob("*.json"):
        try:
            video_id = json.loads(path.read_text(encoding="utf-8-sig")).get("metadata", {}).get("video_id")
            if video_id:
                known.add(video_id)
        except (OSError, json.JSONDecodeError):
            continue
    return known


def _channel_url(info: dict[str, Any]) -> str | None:
    value = info.get("channel_url") or info.get("uploader_url")
    if value:
        return value.rstrip("/") + "/videos"
    entries = info.get("entries") or []
    return _channel_url(entries[0]) if entries else None


def discover_videos(member: dict[str, Any], limit: int) -> list[dict[str, Any]]:
    try:
        import yt_dlp  # type: ignore
    except ImportError as exc:
        raise ValueError("Council discovery requires: pip install -r tools/requirements-council.txt") from exc

    options = {"quiet": True, "no_warnings": True, "extract_flat": "in_playlist", "skip_download": True, "playlistend": limit}
    reference = member["channel_ref"].strip()
    if reference.startswith("http://") or reference.startswith("https://"):
        url = reference.rstrip("/")
        if not url.endswith("/videos"):
            url += "/videos"
    elif reference.startswith("@"):
        url = f"https://www.youtube.com/{reference}/videos"
    else:
        lookup = f"https://www.youtube.com/watch?v={member['seed_video_id']}" if member.get("seed_video_id") else f"ytsearch1:{reference}"
        with yt_dlp.YoutubeDL({**options, "playlistend": 1}) as downloader:
            discovered = downloader.extract_info(lookup, download=False)
        url = _channel_url(discovered)
        if not url:
            raise ValueError(f"Could not resolve a YouTube channel for {reference!r}; use a channel URL or @handle")

    with yt_dlp.YoutubeDL(options) as downloader:
        data = downloader.extract_info(url, download=False)
    videos = []
    for item in data.get("entries") or []:
        video_id = item.get("id")
        if not video_id or not VIDEO_ID.fullmatch(str(video_id)):
            continue
        upload_date = item.get("upload_date") or ""
        published = f"{upload_date[:4]}-{upload_date[4:6]}-{upload_date[6:8]}" if len(upload_date) == 8 else item.get("timestamp")
        videos.append({
            "video_id": video_id,
            "title": item.get("title") or f"YouTube video {video_id}",
            "video_url": item.get("url") if str(item.get("url", "")).startswith("http") else f"https://www.youtube.com/watch?v={video_id}",
            "channel": member["name"],
            "published": published or "",
            "duration": item.get("duration") or "",
        })
    return videos


def fetch_transcript(video_id: str, languages: list[str]) -> dict[str, Any]:
    try:
        from youtube_transcript_api import YouTubeTranscriptApi  # type: ignore
    except ImportError as exc:
        raise ValueError("Council transcripts require: pip install -r tools/requirements-council.txt") from exc
    api = YouTubeTranscriptApi()
    try:
        fetched = api.fetch(video_id, languages=languages)
        snippets = list(fetched)
        def snippet_text(item: Any) -> str:
            value = getattr(item, "text", None)
            if value is None and isinstance(item, dict):
                value = item.get("text", "")
            return str(value or "").strip()
        text = " ".join(snippet_text(item) for item in snippets)
        language = getattr(fetched, "language_code", None)
        generated = getattr(fetched, "is_generated", None)
    except AttributeError:  # Compatibility with pre-1.2 releases.
        snippets = YouTubeTranscriptApi.get_transcript(video_id, languages=languages)
        text = " ".join(item.get("text", "").strip() for item in snippets)
        language = None
        generated = None
    text = re.sub(r"\s+", " ", text).strip()
    if not text:
        raise ValueError(f"No usable transcript returned for {video_id}")
    return {"language": language, "is_generated": generated, "text": text}


NOTE_SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["overview", "summary", "detailed_takeaways", "research_cautions"],
    "properties": {
        "overview": {"type": "string"},
        "summary": {"type": "string"},
        "detailed_takeaways": {"type": "array", "items": {"type": "string"}},
        "research_cautions": {"type": "array", "items": {"type": "string"}},
    },
}


def _response_text(payload: dict[str, Any]) -> str:
    if payload.get("output_text"):
        return payload["output_text"]
    chunks = []
    for item in payload.get("output", []):
        for content in item.get("content", []):
            if content.get("type") in {"output_text", "text"} and content.get("text"):
                chunks.append(content["text"])
    if not chunks:
        raise ValueError("The Responses API returned no text output")
    return "\n".join(chunks)


def generate_note_api(metadata: dict[str, Any], transcript: dict[str, Any], model: str, api_key: str | None = None) -> dict[str, Any]:
    key = api_key or os.environ.get("OPENAI_API_KEY")
    if not key:
        raise ValueError("API mode requires OPENAI_API_KEY; never place the key in this repository")
    if not model:
        raise ValueError("API mode requires --model or OPENAI_COUNCIL_MODEL")
    prompt = {
        "source": metadata,
        "transcript": transcript["text"],
        "task": "Create faithful research notes. Attribute views to the speaker, retain material reasoning and caveats, do not endorse claims, and do not invent facts. Return only the requested JSON.",
    }
    body = {
        "model": model,
        "store": False,
        "instructions": "You turn public financial-education transcripts into neutral, attributed research notes. Never treat the source as ground truth or personalised advice.",
        "input": json.dumps(prompt, ensure_ascii=False),
        "text": {"format": {"type": "json_schema", "name": "council_note", "strict": True, "schema": NOTE_SCHEMA}},
    }
    request = urllib.request.Request(
        "https://api.openai.com/v1/responses",
        data=json.dumps(body).encode("utf-8"),
        headers={"Authorization": f"Bearer {key}", "Content-Type": "application/json"},
        method="POST",
    )
    try:
        with urllib.request.urlopen(request, timeout=180) as response:
            result = json.loads(response.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        detail = exc.read().decode("utf-8", errors="replace")[:1000]
        raise ValueError(f"Responses API failed with HTTP {exc.code}: {detail}") from exc
    return json.loads(_response_text(result))


def _paragraphs(value: str | list[str] | dict[str, Any]) -> list[str]:
    if isinstance(value, dict):
        value = value.get("paragraphs") or value.get("text") or []
    if isinstance(value, str):
        return [item.strip() for item in value.split("\n\n") if item.strip()]
    if isinstance(value, list) and all(isinstance(item, str) for item in value):
        return [item.strip() for item in value if item.strip()]
    raise ValueError("Council note sections must be text or arrays of text")


def _section(value: str | list[str] | dict[str, Any]) -> dict[str, Any]:
    paragraphs = _paragraphs(value)
    if not paragraphs:
        raise ValueError("Council note sections cannot be empty")
    return {"text": "\n\n".join(paragraphs), "paragraphs": paragraphs}


def validate_note(note: dict[str, Any]) -> dict[str, dict[str, Any]]:
    if not isinstance(note, dict):
        raise ValueError("Council note must be a JSON object")
    required = ("overview", "summary", "detailed_takeaways", "research_cautions")
    missing = [key for key in required if key not in note]
    if missing:
        raise ValueError(f"Council note is missing: {', '.join(missing)}")
    return {key: _section(note[key]) for key in required}


def _pending_path(root: Path, member_id: str, video_id: str) -> Path:
    return root / "knowledge" / "council" / "pending" / member_id / f"{video_id}.json"


def stage_pending(root: Path, member: dict[str, Any], metadata: dict[str, Any], transcript: dict[str, Any]) -> Path:
    path = _pending_path(root, member["member_id"], metadata["video_id"])
    _atomic_json(path, {
        "schema_version": "1.0",
        "member_id": member["member_id"],
        "member_folder": member["folder"],
        "metadata": metadata,
        "transcript": transcript,
        "note_required": {"overview": "string", "summary": "string", "detailed_takeaways": ["string"], "research_cautions": ["string"]},
    })
    return path


def finalize_note(root: Path, pending_path: str | Path, note_path: str | Path) -> dict[str, Any]:
    pending_file = (root / pending_path).resolve() if not Path(pending_path).is_absolute() else Path(pending_path).resolve()
    note_file = (root / note_path).resolve() if not Path(note_path).is_absolute() else Path(note_path).resolve()
    pending_root = (root / "knowledge" / "council" / "pending").resolve()
    if pending_root not in pending_file.parents:
        raise ValueError("Pending transcript must stay inside knowledge/council/pending")
    pending = json.loads(pending_file.read_text(encoding="utf-8-sig"))
    sections = validate_note(json.loads(note_file.read_text(encoding="utf-8-sig")))
    member = _member(root, pending["member_id"])
    metadata = dict(pending["metadata"])
    video_id = metadata["video_id"]
    council_root = root / "knowledge" / "council"
    video_relative = Path(member["folder"]) / "json" / "videos" / f"{video_id}.json"
    context_relative = Path(member["folder"]) / "json" / "context" / f"{video_id}.json"
    metadata.update({
        "channel": member["name"],
        "caption_status": "transcript_retrieved",
        "overview_json": video_relative.as_posix(),
        "full_context_json": context_relative.as_posix(),
        "archived_at": now(),
    })
    context = {"schema_version": "1.1", "metadata": metadata, **sections}
    overview = {"schema_version": "1.1", "metadata": metadata, "overview": sections["overview"], "full_context_json": context_relative.as_posix()}
    _atomic_json(council_root / context_relative, context)
    _atomic_json(council_root / video_relative, overview)
    pending_file.unlink()
    if note_file != pending_file and pending_root in note_file.parents:
        note_file.unlink(missing_ok=True)
    rebuilt = rebuild_indexes(root)
    return {"video_id": video_id, "video_json": video_relative.as_posix(), "full_context_json": context_relative.as_posix(), "library_video_count": rebuilt["video_count"]}


def update_member(
    root: Path,
    member_id: str,
    mode: str,
    max_new: int | None = None,
    model: str | None = None,
    discover: Callable[[dict[str, Any], int], list[dict[str, Any]]] = discover_videos,
    transcript_fetcher: Callable[[str, list[str]], dict[str, Any]] = fetch_transcript,
    note_generator: Callable[[dict[str, Any], dict[str, Any], str, str | None], dict[str, Any]] = generate_note_api,
) -> dict[str, Any]:
    if mode not in {"codex", "api"}:
        raise ValueError("Council update mode must be codex or api")
    config = load_config(root)
    member = _member(root, member_id)
    defaults = config.get("defaults", {})
    limit = int(max_new if max_new is not None else defaults.get("max_new_videos", 5))
    if not 1 <= limit <= 100:
        raise ValueError("max_new must be between 1 and 100")
    languages = list(defaults.get("languages") or ["en"])
    known = _known_video_ids(root, member)
    candidates = [video for video in discover(member, max(limit * 3, limit)) if video["video_id"] not in known][:limit]
    completed, pending, failed = [], [], []
    selected_model = model or os.environ.get("OPENAI_COUNCIL_MODEL", "")
    for metadata in candidates:
        try:
            transcript = transcript_fetcher(metadata["video_id"], languages)
            pending_file = stage_pending(root, member, metadata, transcript)
            if mode == "codex":
                pending.append(pending_file.relative_to(root).as_posix())
                continue
            note = note_generator(metadata, transcript, selected_model, None)
            note_file = pending_file.with_name(f"{metadata['video_id']}.note.json")
            _atomic_json(note_file, note)
            completed.append(finalize_note(root, pending_file, note_file)["video_id"])
        except Exception as exc:  # Per-video failure must not discard successful items.
            failed.append({"video_id": metadata.get("video_id"), "error": str(exc)})
    if not candidates:
        rebuild_indexes(root)
    return {
        "member_id": member_id,
        "mode": mode,
        "new_candidates": len(candidates),
        "completed_video_ids": completed,
        "pending_files": pending,
        "failed": failed,
        "next_step": "For each pending file, write the four-section note JSON beside it and run council finalize." if pending else None,
    }


def update_all(root: Path, mode: str, max_new: int | None = None, model: str | None = None) -> dict[str, Any]:
    """Update every enabled member sequentially so one failure cannot hide the rest."""
    members = [member for member in load_config(root)["members"] if member.get("enabled", True)]
    results = []
    for member in members:
        try:
            results.append(update_member(root, member["member_id"], mode, max_new, model))
        except Exception as exc:
            results.append({"member_id": member["member_id"], "mode": mode, "failed": [{"video_id": None, "error": str(exc)}]})
    return {
        "mode": mode,
        "members_attempted": len(members),
        "results": results,
        "paid_batch": mode == "api",
    }


def pending_items(root: Path, member_id: str | None = None) -> dict[str, Any]:
    base = root / "knowledge" / "council" / "pending"
    paths = sorted(base.glob(f"{member_id or '*'}/*.json"))
    paths = [path for path in paths if not path.name.endswith(".note.json")]
    return {"pending": [path.relative_to(root).as_posix() for path in paths], "count": len(paths)}


def rebuild_indexes(root: Path) -> dict[str, Any]:
    config = load_config(root)
    council_root = root / "knowledge" / "council"
    channels, videos = [], []
    for member in config["members"]:
        if not member.get("enabled", True):
            continue
        directory = council_root / member["folder"] / "json" / "videos"
        member_videos = []
        for path in sorted(directory.glob("*.json")):
            try:
                payload = json.loads(path.read_text(encoding="utf-8-sig"))
                metadata = payload.get("metadata", {})
                if not metadata.get("video_id"):
                    continue
                metadata = dict(metadata)
                metadata["channel"] = member["name"]
                metadata["video_json"] = path.relative_to(council_root).as_posix()
                member_videos.append(metadata)
            except (OSError, json.JSONDecodeError):
                continue
        member_videos.sort(key=lambda item: (str(item.get("published", "")), item.get("title", "")), reverse=True)
        videos.extend(member_videos)
        channels.append({"member_id": member["member_id"], "channel": member["name"], "folder": member["folder"], "video_count": len(member_videos), "note_count": sum(bool(item.get("full_context_json")) for item in member_videos)})
    generated = now()
    library = {"schema_version": "1.1", "generated_at": generated, "purpose": "Attributed human viewpoints; consequential claims require fresh primary-source verification.", "channels": channels, "videos": videos}
    _atomic_json(council_root / "library-index.json", library, compact=True)
    from retrieval import council as retrieval_council
    search = retrieval_council.build_search_index(root)
    return {"video_count": len(videos), "enabled_members": len(channels), "search_index_count": search["source_video_count"]}


def status(root: Path) -> dict[str, Any]:
    members = list_members(root)
    pending = pending_items(root)
    library_path = root / "knowledge" / "council" / "library-index.json"
    library = json.loads(library_path.read_text(encoding="utf-8-sig")) if library_path.exists() else {"generated_at": None, "videos": []}
    return {
        **members,
        "indexed_video_count": len(library.get("videos", [])),
        "index_generated_at": library.get("generated_at"),
        "pending_count": pending["count"],
        "curated_note_archive_distributable": True,
        "raw_transcripts_distributable": False,
    }


def _strip_private_source_fields(value: Any, findings: list[str], location: str = "$") -> Any:
    if isinstance(value, dict):
        cleaned = {}
        for key, item in value.items():
            child = f"{location}.{key}"
            if key in FORBIDDEN_PUBLIC_KEYS:
                findings.append(child)
                continue
            cleaned[key] = _strip_private_source_fields(item, findings, child)
        return cleaned
    if isinstance(value, list):
        return [_strip_private_source_fields(item, findings, f"{location}[{index}]") for index, item in enumerate(value)]
    return value


def _canonical_note_payload(payload: Any, member: dict[str, Any], video_id: str) -> Any:
    video_relative = f"{member['folder']}/json/videos/{video_id}.json"
    context_relative = f"{member['folder']}/json/context/{video_id}.json"
    if isinstance(payload, dict):
        result = {}
        for key, value in payload.items():
            if key in {"overview_json", "video_json"}:
                result[key] = video_relative
            elif key == "full_context_json":
                result[key] = context_relative
            else:
                result[key] = _canonical_note_payload(value, member, video_id)
        return result
    if isinstance(payload, list):
        return [_canonical_note_payload(item, member, video_id) for item in payload]
    return payload


def audit_public_archive(root: Path, repair: bool = False) -> dict[str, Any]:
    """Prove that distributable notes contain summaries, not stored transcripts."""
    config = load_config(root)
    council_root = root / "knowledge" / "council"
    checked = repaired = renamed = 0
    invalid = []
    forbidden = []
    noncanonical = []
    staged_writes: list[tuple[Path, Path, Any]] = []
    seen_targets: set[Path] = set()
    for member in config["members"]:
        for path in sorted((council_root / member["folder"] / "json").rglob("*.json")):
            checked += 1
            relative = path.relative_to(root).as_posix()
            try:
                payload = json.loads(path.read_text(encoding="utf-8-sig"))
            except (OSError, json.JSONDecodeError) as exc:
                invalid.append({"path": relative, "error": str(exc)})
                continue
            findings: list[str] = []
            cleaned = _strip_private_source_fields(payload, findings)
            video_id = cleaned.get("metadata", {}).get("video_id") if isinstance(cleaned, dict) else None
            if not video_id or not VIDEO_ID.fullmatch(str(video_id)):
                invalid.append({"path": relative, "error": "missing or invalid metadata.video_id"})
                continue
            target = path.with_name(f"{video_id}.json")
            if target in seen_targets:
                invalid.append({"path": relative, "error": f"duplicate canonical target {target.name}"})
                continue
            seen_targets.add(target)
            if path != target:
                noncanonical.append({"path": relative, "expected_name": target.name})
            if findings:
                forbidden.append({"path": relative, "fields": findings})
            if repair:
                staged_writes.append((path, target, _canonical_note_payload(cleaned, member, str(video_id))))

    if repair and not invalid:
        for source, target, payload in staged_writes:
            _atomic_json(target, payload, compact=True)
            repaired += 1
            renamed += int(source != target)
        for source, target, _ in staged_writes:
            if source != target:
                source.unlink()

    remaining_forbidden = [] if repair else forbidden
    remaining_names = [] if repair else noncanonical
    return {
        "checked_json_files": checked,
        "invalid_json": invalid,
        "forbidden_fields_found": forbidden,
        "noncanonical_paths_found": noncanonical,
        "files_rewritten": repaired,
        "files_renamed": renamed,
        "public_archive_safe": not invalid and not remaining_forbidden and not remaining_names,
        "forbidden_keys": sorted(FORBIDDEN_PUBLIC_KEYS),
        "canonical_path": "knowledge/council/<member>/json/{videos|context}/<video_id>.json",
    }
