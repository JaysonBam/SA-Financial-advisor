"""Bounded, metadata-first lookup of the person's already uploaded evidence."""

from __future__ import annotations

import csv
import json
import re
from pathlib import Path


SYNONYMS = {
    "benefits": {"benefit", "employer", "employment", "pension", "provident", "subsidy", "medical", "disability", "group life", "matching"},
    "retirement": {"pension", "provident", "annuity", "preservation", "retirement", "two pot"},
    "tax": {"sars", "paye", "irp5", "it3", "deduction", "tax", "medical credit"},
    "medical": {"medical", "health", "scheme", "gap cover", "subsidy"},
    "property": {"housing", "property", "rent", "rental", "lease", "bond", "accommodation", "flat"},
    "investments": {"investment", "portfolio", "tfsa", "tax free", "etf", "unit trust", "offshore"},
    "debt": {"debt", "loan", "credit", "bond", "instalment", "arrears", "interest"},
    "cash": {"cash", "transaction", "statement", "salary", "income", "expenses", "bank"},
}


def terms_for(query: str) -> set[str]:
    words = set(re.findall(r"[a-z0-9]+", query.lower()))
    expanded = set(words)
    for label, values in SYNONYMS.items():
        if label in words or values.intersection(words):
            expanded.update(values)
    return {value for value in expanded if len(value) > 2}


def excerpts(text: str, terms: set[str], max_chars: int, max_excerpts: int = 3) -> list[str]:
    budget = max(120, min(max_chars, 4000))
    candidates = []
    for paragraph in re.split(r"\n+|(?<=[.!?])\s+", text):
        compact = " ".join(paragraph.split())
        if not compact:
            continue
        lowered = compact.lower()
        score = sum(1 for term in terms if term in lowered)
        if score:
            candidates.append((score, compact[: min(360, budget)]))
    selected = []
    used = 0
    for _, excerpt in sorted(candidates, key=lambda item: -item[0]):
        if len(selected) >= max_excerpts or used >= budget:
            break
        excerpt = excerpt[: budget - used]
        if excerpt and excerpt not in selected:
            selected.append(excerpt)
            used += len(excerpt)
    return selected


def search(root: Path, query: str, document_type: str | None = None, limit: int = 5, max_chars: int = 800) -> dict:
    if not query.strip():
        raise ValueError("Evidence search requires a non-empty question or topic")
    if not 1 <= limit <= 20:
        raise ValueError("Evidence result limit must be between 1 and 20")
    path = root / "records" / "document-index.csv"
    if not path.exists():
        return {"query": query, "matches": [], "indexed_documents": 0, "next_step": "No evidence has been indexed; check records/inbox before asking the person."}
    with path.open(newline="", encoding="utf-8-sig") as stream:
        rows = list(csv.DictReader(stream))
    terms = terms_for(query)
    ranked = []
    for row in rows:
        if document_type and row.get("document_type") != document_type:
            continue
        searchable = " ".join([row.get("document_type", ""), row.get("topics", ""), row.get("provider", ""), Path(row.get("relative_path", "")).name]).lower().replace("_", " ").replace("|", " ")
        score = sum(2 if term in row.get("document_type", "").lower() else 1 for term in terms if term in searchable)
        if score:
            ranked.append((score, row))
    results = []
    for score, row in sorted(ranked, key=lambda item: (-item[0], item[1].get("period", "")), reverse=False)[:limit]:
        metadata = {}
        if row.get("metadata_path"):
            metadata_path = (root / row["metadata_path"]).resolve()
            if (root / "records" / "extracted").resolve() in metadata_path.parents and metadata_path.exists():
                metadata = json.loads(metadata_path.read_text(encoding="utf-8-sig"))
        snippets = []
        if row.get("extracted_text_path"):
            text_path = (root / row["extracted_text_path"]).resolve()
            if (root / "records" / "extracted").resolve() in text_path.parents and text_path.exists():
                snippets = excerpts(text_path.read_text(encoding="utf-8"), terms, max_chars)
        results.append({
            "source_file_id": row["source_file_id"],
            "document_type": row.get("document_type"),
            "period": row.get("period") or None,
            "topics": row.get("topics", "").split("|") if row.get("topics") else [],
            "relevance": score,
            "excerpts": snippets,
            "benefit_candidates": metadata.get("benefit_candidates", [])[:5],
            "evidence_status": "extracted; user/provider confirmation may still be required",
        })
    return {"query": query, "indexed_documents": len(rows), "matches": results, "context_budget_chars_per_document": max_chars}


def inspect(root: Path, source_id: str, query: str, max_chars: int = 1500) -> dict:
    if not re.fullmatch(r"DOC-[A-F0-9]{12}", source_id):
        raise ValueError("Evidence ID must have the form DOC- followed by 12 hexadecimal characters")
    metadata_path = root / "records" / "extracted" / f"{source_id}.json"
    if not metadata_path.exists():
        raise ValueError(f"No extracted evidence is available for {source_id}")
    metadata = json.loads(metadata_path.read_text(encoding="utf-8-sig"))
    text_path = root / metadata["text_path"]
    return {"source_file_id": source_id, "metadata": {key: value for key, value in metadata.items() if key not in {"text_path", "benefit_candidates"}}, "benefit_candidates": metadata.get("benefit_candidates", []), "excerpts": excerpts(text_path.read_text(encoding="utf-8"), terms_for(query), max_chars, max_excerpts=5)}
