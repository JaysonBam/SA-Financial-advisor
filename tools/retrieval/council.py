"""Progressive council retrieval: metadata, then overview, then selected context."""

from __future__ import annotations

import json
import re
from datetime import datetime
from pathlib import Path


SYNONYMS = {
    "retirement": {"retirement", "retire", "fire", "financial independence", "annuity", "pension", "provident", "two pot"},
    "property": {"property", "house", "home", "flat", "rent", "rental", "buy", "bond", "accommodation"},
    "tax": {"tax", "sars", "deduction", "tfsa", "tax free", "retirement annuity", "donation"},
    "investing": {"invest", "investment", "portfolio", "etf", "shares", "offshore", "fees", "diversification"},
    "debt": {"debt", "loan", "credit", "bond", "pay off", "settle", "interest"},
    "budget": {"budget", "spending", "saving", "expenses", "cash flow", "lifestyle"},
    "estate": {"estate", "will", "trust", "beneficiary", "inheritance"},
    "medical": {"medical", "health", "medical aid", "gap cover"},
}


def expand(query: str) -> set[str]:
    normalized = query.lower()
    terms = set(re.findall(r"[a-z0-9]+", normalized))
    for label, related in SYNONYMS.items():
        if label in terms or any(item in normalized for item in related):
            terms.update(re.findall(r"[a-z0-9]+", " ".join(related)))
    return {term for term in terms if len(term) > 2}


def normalize_published(value: str, observed_at: str) -> dict[str, str | None]:
    value = str(value or "")
    observed = datetime.fromisoformat(observed_at).date()
    match = re.fullmatch(r"(\d+)\s+(hour|hours|day|days)\s+ago", value.strip().lower())
    if match:
        days = 0 if match.group(2).startswith("hour") else int(match.group(1))
        return {"published_display": value, "published_normalized": observed.fromordinal(observed.toordinal() - days).isoformat(), "published_precision": "day_approximation", "observed_at": observed.isoformat()}
    match = re.fullmatch(r"(\d+)\s+(month|months)\s+ago", value.strip().lower())
    if match:
        total_months = observed.year * 12 + observed.month - 1 - int(match.group(1))
        return {"published_display": value, "published_normalized": f"{total_months // 12:04d}-{total_months % 12 + 1:02d}", "published_precision": "month_approximation", "observed_at": observed.isoformat()}
    match = re.fullmatch(r"(\d+)\s+(year|years)\s+ago", value.strip().lower())
    if match:
        return {"published_display": value, "published_normalized": str(observed.year - int(match.group(1))), "published_precision": "year_approximation", "observed_at": observed.isoformat()}
    match = re.search(r"\b(20\d{2})[-/]([01]\d)[-/]([0-3]\d)\b", value)
    return {"published_display": value, "published_normalized": "-".join(match.groups()) if match else None, "published_precision": "exact" if match else "unresolved", "observed_at": observed.isoformat()}


def build_search_index(root: Path) -> dict:
    library = root / "knowledge" / "council" / "library-index.json"
    if library.exists():
        raw = json.loads(library.read_text(encoding="utf-8-sig"))
    else:
        raw = {"generated_at": datetime.now().astimezone().isoformat(), "videos": []}
    entries = []
    for item in raw.get("videos", []):
        entries.append({
            "channel": item.get("channel"),
            "title": item.get("title"),
            "video_id": item.get("video_id"),
            "video_url": item.get("video_url"),
            "caption_status": item.get("caption_status"),
            "video_json": item.get("video_json"),
            "full_context_json": item.get("full_context_json"),
            **normalize_published(item.get("published", ""), raw["generated_at"]),
        })
    payload = {"schema_version": "1.1", "source_generated_at": raw["generated_at"], "source_video_count": len(entries), "entries": entries}
    output = root / "knowledge" / "council" / "search-index.json"
    output.write_text(json.dumps(payload, ensure_ascii=False, separators=(",", ":")) + "\n", encoding="utf-8")
    return payload


def load_search_index(root: Path) -> dict:
    path = root / "knowledge" / "council" / "search-index.json"
    if not path.exists():
        return build_search_index(root)
    payload = json.loads(path.read_text(encoding="utf-8-sig"))
    if payload.get("schema_version") != "1.1" or payload.get("source_video_count") is None:
        return build_search_index(root)
    return payload


def rank(entries: list[dict], query: str) -> list[tuple[int, dict]]:
    query_terms = expand(query)
    ranked = []
    for entry in entries:
        title = entry.get("title", "").lower()
        title_terms = set(re.findall(r"[a-z0-9]+", title))
        score = 3 * len(query_terms.intersection(title_terms)) + sum(2 for phrase in SYNONYMS.values() for term in phrase if term in query.lower() and term in title)
        if score:
            ranked.append((score, entry))
    return sorted(ranked, key=lambda item: (-item[0], item[1]["channel"], item[1]["title"]))


def diverse_selection(ranked: list[tuple[int, dict]], limit: int, per_channel: int = 2) -> list[tuple[int, dict]]:
    selected = []
    used_ids = set()
    channels = []
    for _, entry in ranked:
        if entry["channel"] not in channels:
            channels.append(entry["channel"])
    for channel in channels:
        candidate = next(((score, entry) for score, entry in ranked if entry["channel"] == channel), None)
        if candidate and len(selected) < limit:
            selected.append(candidate)
            used_ids.add(candidate[1]["video_id"])
    counts = {channel: 1 for channel in channels if any(item[1]["channel"] == channel for item in selected)}
    for candidate in ranked:
        if len(selected) >= limit:
            break
        score, entry = candidate
        if entry["video_id"] not in used_ids and counts.get(entry["channel"], 0) < per_channel:
            selected.append(candidate)
            used_ids.add(entry["video_id"])
            counts[entry["channel"]] = counts.get(entry["channel"], 0) + 1
    return sorted(selected, key=lambda item: -item[0])


def bounded(value: str, max_chars: int) -> str:
    compact = "\n\n".join(paragraph.strip() for paragraph in value.split("\n\n") if paragraph.strip())
    return compact if len(compact) <= max_chars else compact[: max(0, max_chars - 1)].rstrip() + "…"


def search(root: Path, query: str, stage: str = "discover", limit: int = 8, max_chars: int = 1200) -> dict:
    if stage not in {"discover", "overview"}:
        raise ValueError("Council search stage must be discover or overview")
    if not 1 <= limit <= 15:
        raise ValueError("Council result limit must be between 1 and 15")
    index = load_search_index(root)
    if not index.get("entries"):
        return {
            "query": query,
            "stage": stage,
            "library_size": 0,
            "matches": [],
            "contributors_represented": [],
            "evidence_class": "human_viewpoint",
            "message": "The council is configured but has no local notes yet. Ask to update an enabled member.",
        }
    chosen = diverse_selection(rank(index["entries"], query), limit)
    results = []
    council_root = root / "knowledge" / "council"
    for score, entry in chosen:
        result = {key: entry.get(key) for key in ("channel", "title", "video_id", "video_url", "published_display", "published_normalized", "published_precision", "observed_at", "caption_status")}
        result["relevance"] = score
        if stage == "overview":
            video_path = (council_root / entry["video_json"]).resolve()
            if council_root.resolve() not in video_path.parents:
                raise ValueError("Council overview path leaves the council directory")
            video = json.loads(video_path.read_text(encoding="utf-8-sig"))
            result["overview"] = bounded(video.get("overview", {}).get("text", ""), max_chars)
            result["full_context_available"] = bool(entry.get("full_context_json"))
        results.append(result)
    return {
        "query": query,
        "stage": stage,
        "library_size": index["source_video_count"],
        "matches": results,
        "contributors_represented": sorted({item["channel"] for item in results}),
        "next_step": "Open overview only for plausible titles; inspect full context only when its reasoning could change the advice." if stage == "discover" else "Inspect full context only for selected items that materially challenge or inform the decision.",
    }


def inspect(root: Path, video_id: str, query: str, max_chars: int = 3500) -> dict:
    index = load_search_index(root)
    matches = [entry for entry in index["entries"] if entry["video_id"] == video_id]
    if len(matches) != 1:
        raise ValueError(f"Expected one council item for video_id {video_id}; found {len(matches)}")
    entry = matches[0]
    council_root = (root / "knowledge" / "council").resolve()
    path = (council_root / entry["full_context_json"]).resolve()
    if council_root not in path.parents:
        raise ValueError("Council context path leaves the council directory")
    context = json.loads(path.read_text(encoding="utf-8-sig"))
    query_terms = expand(query)
    sections = []
    for name in ("summary", "detailed_takeaways", "research_cautions"):
        value = context.get(name, {})
        text = value.get("text", "") if isinstance(value, dict) else str(value)
        paragraphs = [paragraph for paragraph in re.split(r"\n+|(?<=[.!?])\s+", text) if paragraph.strip()]
        paragraphs.sort(key=lambda paragraph: -sum(term in paragraph.lower() for term in query_terms))
        if paragraphs:
            sections.append({"section": name, "excerpt": bounded(" ".join(paragraphs[:4]), max_chars // 3)})
    return {
        "channel": entry["channel"],
        "title": entry["title"],
        "video_id": video_id,
        "video_url": entry["video_url"],
        "publication": {key: entry[key] for key in ("published_display", "published_normalized", "published_precision", "observed_at")},
        "query": query,
        "selected_context": sections,
        "evidence_class": "human_viewpoint",
        "verification_required": "Re-verify every factual, legal, tax, fee, performance, product, and provider claim against current primary evidence.",
    }
