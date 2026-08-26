"""Incremental, evidence-linked ingestion without sending document bodies to a model."""

from __future__ import annotations

import csv
import hashlib
import json
import re
import zipfile
from datetime import date, datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from xml.etree import ElementTree


INDEX_FIELDS = [
    "source_file_id", "relative_path", "sha256", "size_bytes", "modified_at", "indexed_at",
    "document_type", "period", "duplicate_of", "extraction_status", "extracted_text_path",
    "metadata_path", "topics", "provider", "reconciliation_status",
]

DOCUMENT_TYPES = {
    "employment_contract": ("employment contract", "contract of employment", "employment agreement", "offer of employment", "offer letter", "employment terms"),
    "payslip": ("payslip", "pay slip", "salary advice", "remuneration advice"),
    "tax_certificate": ("irp5", "it3", "tax certificate", "income tax certificate", "tax assessment", "ita34"),
    "bank_statement": ("bank statement", "transaction history", "transaction export", "account statement", "posted_date"),
    "retirement_statement": ("retirement annuity", "pension fund", "provident fund", "preservation fund", "retirement statement"),
    "medical_aid": ("medical aid", "medical scheme", "gap cover", "medical benefit"),
    "insurance_policy": ("insurance policy", "policy schedule", "life cover", "disability cover", "income protection"),
    "investment_statement": ("investment statement", "portfolio statement", "brokerage statement", "tax free savings", "tfsa", "unit trust"),
    "debt_statement": ("loan statement", "credit card statement", "vehicle finance", "home loan", "bond statement"),
    "property_document": ("lease agreement", "rental agreement", "title deed", "rates and taxes", "levy statement"),
}

TOPIC_TERMS = {
    "employment": ("employment", "employer", "salary", "remuneration", "payslip"),
    "employer_benefits": ("employer contribution", "company contribution", "group life", "group risk", "share scheme", "subsidy", "matching contribution", "disability"),
    "retirement": ("retirement", "pension", "provident", "preservation", "annuity", "two-pot"),
    "medical": ("medical aid", "medical scheme", "gap cover", "hospital plan"),
    "tax": ("tax", "paye", "irp5", "it3", "deduction", "sars", "taxable"),
    "investments": ("investment", "portfolio", "fund", "etf", "tfsa", "tax free", "offshore"),
    "debt": ("debt", "loan", "bond", "credit", "arrears", "instalment", "interest rate"),
    "insurance": ("insurance", "cover", "policy", "beneficiary", "disability", "income protection"),
    "property": ("property", "rent", "rental", "lease", "levies", "municipal", "accommodation"),
    "cash_flow": ("transaction", "bank statement", "account balance", "opening balance", "closing balance", "income", "expense"),
}

BENEFIT_TERMS = {
    "retirement_contribution": ("employer contribution", "company contribution", "pension", "provident", "retirement fund", "matching contribution"),
    "medical_subsidy": ("medical aid", "medical scheme", "medical subsidy"),
    "life_cover": ("group life", "life cover", "death benefit"),
    "disability_cover": ("disability", "income protection", "group risk"),
    "share_or_incentive": ("share scheme", "share option", "bonus", "incentive"),
}


def now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def digest_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def relative(root: Path, path: Path) -> str:
    return path.resolve().relative_to(root.resolve()).as_posix()


def check_scope(root: Path, scope: Path) -> None:
    permitted = [(root / "records" / "inbox").resolve(), (root / "records" / "originals").resolve()]
    if not any(scope == candidate or candidate in scope.parents for candidate in permitted):
        raise ValueError("Document scope must remain inside records/inbox or records/originals")


def load_index(root: Path) -> dict[str, dict[str, str]]:
    path = root / "records" / "document-index.csv"
    if not path.exists():
        return {}
    with path.open(newline="", encoding="utf-8-sig") as stream:
        return {row["relative_path"]: row for row in csv.DictReader(stream)}


def write_index(root: Path, rows: dict[str, dict[str, str]]) -> None:
    path = root / "records" / "document-index.csv"
    path.parent.mkdir(parents=True, exist_ok=True)
    ordered = [rows[key] for key in sorted(rows)]
    seen_hashes = {}
    for row in ordered:
        row["duplicate_of"] = seen_hashes.get(row["sha256"], "")
        seen_hashes.setdefault(row["sha256"], row["source_file_id"])
    extras = sorted({key for row in ordered for key in row if key not in INDEX_FIELDS})
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=INDEX_FIELDS + extras)
        writer.writeheader()
        writer.writerows(ordered)


def archive_inbox_file(root: Path, path: Path, period: str | None = None) -> Path:
    inbox = (root / "records" / "inbox").resolve()
    resolved = path.resolve()
    if inbox not in resolved.parents:
        raise ValueError("Only files under records/inbox may be archived")
    digest_before = digest_file(resolved)
    archive_period = period or date.today().strftime("%Y-%m")
    if not re.fullmatch(r"\d{4}-\d{2}", archive_period):
        raise ValueError("Archive period must be YYYY-MM")
    destination = (root / "records" / "originals" / archive_period / f"{digest_before[:12]}-{resolved.name}").resolve()
    originals = (root / "records" / "originals").resolve()
    if originals not in destination.parents:
        raise ValueError("Refusing to archive a file outside records/originals")
    destination.parent.mkdir(parents=True, exist_ok=True)
    if destination.exists():
        if digest_file(destination) != digest_before:
            raise ValueError(f"Archive destination has different content: {destination.name}")
        resolved.unlink()
    else:
        resolved.replace(destination)
    if digest_file(destination) != digest_before:
        raise ValueError("Original document changed during archival")
    return destination


def extract_text(path: Path) -> tuple[str, str]:
    suffix = path.suffix.lower()
    if suffix in {".txt", ".md", ".csv", ".json", ".yml", ".yaml"}:
        return path.read_text(encoding="utf-8-sig", errors="replace"), "plain_text"
    if suffix == ".pdf":
        from pypdf import PdfReader

        reader = PdfReader(str(path))
        if reader.is_encrypted:
            raise ValueError("PDF is encrypted and cannot be read without credentials")
        pages = [page.extract_text() or "" for page in reader.pages[:100]]
        text = "\n\n".join(pages)
        if not text.strip():
            raise ValueError("PDF has no extractable text; reviewed OCR is required")
        return text, "pdf_text"
    if suffix == ".docx":
        with zipfile.ZipFile(path) as archive:
            document = archive.getinfo("word/document.xml")
            if document.file_size > 10_000_000:
                raise ValueError("Word document XML exceeds the safe extraction limit")
            xml = ElementTree.fromstring(archive.read(document))
        return "\n".join(" ".join(node.itertext()) for node in xml.iter() if node.tag.endswith("}p")), "docx_xml"
    if suffix in {".xlsx", ".xlsm"}:
        from openpyxl import load_workbook

        book = load_workbook(path, read_only=True, data_only=True)
        lines = []
        for sheet in book.worksheets[:10]:
            lines.append(f"Sheet: {sheet.title}")
            for row in sheet.iter_rows(max_row=2000, max_col=30, values_only=True):
                lines.append(" | ".join("" if value is None else str(value) for value in row))
        book.close()
        return "\n".join(lines), "spreadsheet_cells"
    raise ValueError(f"Unsupported document format: {suffix or '(no extension)'}")


def classify(path: Path, text: str) -> tuple[str, list[str]]:
    searchable = f"{path.stem.replace('_', ' ').replace('-', ' ')}\n{text[:30000]}".lower()
    best_type = "unclassified"
    best_score = 0
    for document_type, terms in DOCUMENT_TYPES.items():
        score = sum(2 if term in path.stem.lower().replace("_", " ").replace("-", " ") else 1 for term in terms if term in searchable)
        if score > best_score:
            best_type, best_score = document_type, score
    topics = sorted(topic for topic, terms in TOPIC_TERMS.items() if any(term in searchable for term in terms))
    return best_type, topics


def identify_benefit_candidates(text: str, source_id: str) -> list[dict[str, object]]:
    candidates = []
    for line in re.split(r"[\n\r]+", text):
        clean = " ".join(line.split())
        if not clean:
            continue
        lowered = clean.lower()
        for benefit_type, terms in BENEFIT_TERMS.items():
            if any(term in lowered for term in terms):
                values = re.findall(r"(?:R\s?[\d, ]+(?:\.\d{1,2})?|\d+(?:\.\d+)?\s?%)", clean)
                candidates.append({
                    "kind": benefit_type,
                    "excerpt": clean[:280],
                    "mentioned_values": values[:4],
                    "source_file_id": source_id,
                    "status": "requires_confirmation",
                })
                break
        if len(candidates) >= 20:
            break
    return candidates


def infer_period(path: Path, text: str, requested: str | None) -> str:
    if requested:
        return requested
    candidate = re.search(r"\b(20\d{2})[-_/](0[1-9]|1[0-2])\b", f"{path.name} {text[:2000]}")
    return f"{candidate.group(1)}-{candidate.group(2)}" if candidate else ""


def write_extraction(root: Path, source_id: str, path: Path, text: str, method: str, period: str | None) -> dict[str, object]:
    extracted = root / "records" / "extracted"
    extracted.mkdir(parents=True, exist_ok=True)
    document_type, topics = classify(path, text)
    text_path = extracted / f"{source_id}.txt"
    metadata_path = extracted / f"{source_id}.json"
    text_path.write_text(text, encoding="utf-8")
    metadata = {
        "source_file_id": source_id,
        "document_type": document_type,
        "period": infer_period(path, text, period),
        "extraction_method": method,
        "extracted_at": now(),
        "character_count": len(text),
        "topics": topics,
        "benefit_candidates": identify_benefit_candidates(text, source_id) if "employment" in topics or "employer_benefits" in topics else [],
        "text_path": relative(root, text_path),
        "status": "extracted",
        "warnings": [],
    }
    metadata_path.write_text(json.dumps(metadata, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return {**metadata, "metadata_path": relative(root, metadata_path)}


def _decimal(value: str) -> Decimal:
    clean = str(value).strip().replace("R", "").replace(",", "").replace(" ", "")
    if not clean:
        raise InvalidOperation("empty amount")
    return Decimal(clean)


def normalize_csv(root: Path, path: Path, source_id: str) -> dict[str, object]:
    if path.suffix.lower() != ".csv":
        return {"status": "not_applicable", "promoted": 0}
    with path.open(newline="", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream)
        if not reader.fieldnames:
            return {"status": "needs_review", "reason": "CSV has no header", "promoted": 0}
        mapping = {field.strip().lower().replace(" ", "_"): field for field in reader.fieldnames}
        date_key = next((mapping[key] for key in ("posted_date", "transaction_date", "date") if key in mapping), None)
        account_key = next((mapping[key] for key in ("account_id", "account", "account_reference") if key in mapping), None)
        description_key = next((mapping[key] for key in ("description", "narrative", "details", "merchant", "description_original") if key in mapping), None)
        amount_key = mapping.get("amount")
        debit_key, credit_key = mapping.get("debit"), mapping.get("credit")
        balance_key = next((mapping[key] for key in ("balance", "running_balance") if key in mapping), None)
        opening_key, closing_key = mapping.get("opening_balance"), mapping.get("closing_balance")
        if not date_key or not account_key or not (amount_key or (debit_key and credit_key)):
            return {"status": "needs_review", "reason": "Requires an explicit date, account reference, and signed amount or debit/credit columns", "promoted": 0}
        rows = list(reader)

    normalized = []
    running_balances: list[Decimal | None] = []
    source_total = Decimal("0")
    try:
        for line_number, row in enumerate(rows, 2):
            account_id = str(row.get(account_key, "")).strip()
            if not account_id:
                raise ValueError(f"line {line_number}: account reference is missing")
            posted = date.fromisoformat(str(row[date_key]).strip()).isoformat()
            if amount_key:
                amount = _decimal(row[amount_key])
            else:
                debit = _decimal(row[debit_key]) if str(row.get(debit_key, "")).strip() else Decimal("0")
                credit = _decimal(row[credit_key]) if str(row.get(credit_key, "")).strip() else Decimal("0")
                if debit and credit:
                    raise ValueError(f"line {line_number}: debit and credit are both populated")
                amount = credit - debit
            description = str(row.get(description_key, "")).strip() if description_key else ""
            row_identity = f"{source_id}|{line_number}|{account_id}|{posted}|{amount}|{description}"
            normalized.append({
                "transaction_id": "TX-" + hashlib.sha256(row_identity.encode()).hexdigest()[:16].upper(),
                "account_id": account_id,
                "posted_date": posted,
                "amount": str(amount.quantize(Decimal("0.01"))),
                "currency": str(row.get(mapping.get("currency", ""), "ZAR") or "ZAR"),
                "description_original": description,
                "merchant_clean": "",
                "category": "",
                "subcategory": "",
                "essentiality": "unknown",
                "recurring": "",
                "goal_id": "",
                "source_file_id": source_id,
                "confidence": "0.90" if balance_key or (opening_key and closing_key) else "0.75",
                "user_override": "",
            })
            source_total += amount
            running_balances.append(_decimal(row[balance_key]) if balance_key and str(row.get(balance_key, "")).strip() else None)
    except (ValueError, InvalidOperation, KeyError) as exc:
        return {"status": "needs_review", "reason": str(exc), "promoted": 0}

    if source_total.quantize(Decimal("0.01")) != sum((Decimal(row["amount"]) for row in normalized), Decimal("0")):
        return {"status": "needs_review", "reason": "Normalized transaction total does not reconcile to source rows", "promoted": 0}

    candidate_path = root / "records" / "extracted" / f"{source_id}.normalized-transactions.csv"
    candidate_path.parent.mkdir(parents=True, exist_ok=True)
    candidate_fields = list(normalized[0]) if normalized else ["transaction_id", "account_id", "posted_date", "amount", "currency", "source_file_id"]
    with candidate_path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=candidate_fields)
        writer.writeheader()
        writer.writerows(normalized)

    reconciliation_method = None
    if balance_key and normalized and all(value is not None for value in running_balances):
        for index in range(1, len(normalized)):
            expected = running_balances[index - 1] + Decimal(normalized[index]["amount"])
            if abs(expected - running_balances[index]) > Decimal("0.01"):
                return {"status": "needs_review", "reason": f"Running balance fails at source row {index + 2}", "promoted": 0, "candidate_path": relative(root, candidate_path)}
        reconciliation_method = "running_balances_reconciled"
    elif opening_key and closing_key and rows:
        try:
            opening = _decimal(rows[0][opening_key])
            closing = _decimal(rows[0][closing_key])
        except (InvalidOperation, KeyError) as exc:
            return {"status": "needs_review", "reason": f"Opening/closing balance is invalid: {exc}", "promoted": 0, "candidate_path": relative(root, candidate_path)}
        if abs(opening + source_total - closing) > Decimal("0.01"):
            return {"status": "needs_review", "reason": "Opening balance plus transactions does not equal closing balance", "promoted": 0, "candidate_path": relative(root, candidate_path)}
        reconciliation_method = "opening_closing_reconciled"
    else:
        return {
            "status": "candidate_rows_only",
            "reason": "Rows were normalized safely but need a running balance or opening/closing totals before ledger promotion",
            "promoted": 0,
            "source_rows": len(rows),
            "source_total": str(source_total.quantize(Decimal("0.01"))),
            "candidate_path": relative(root, candidate_path),
        }

    ledger = root / "records" / "ledger" / "transactions.csv"
    if not ledger.exists():
        ledger.parent.mkdir(parents=True, exist_ok=True)
        fields = list(normalized[0]) if normalized else ["transaction_id", "account_id", "posted_date", "amount", "currency", "source_file_id"]
        with ledger.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=fields)
            writer.writeheader()
    with ledger.open(newline="", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream)
        fields = reader.fieldnames or []
        existing_ids = {row["transaction_id"] for row in reader}
    missing_fields = [field for field in normalized[0] if field not in fields] if normalized else []
    if missing_fields:
        return {"status": "needs_review", "reason": f"Ledger is missing required normalized columns: {missing_fields}", "promoted": 0}
    new_rows = [row for row in normalized if row["transaction_id"] not in existing_ids]
    with ledger.open("a", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writerows(new_rows)
    return {"status": reconciliation_method, "promoted": len(new_rows), "source_rows": len(rows), "source_total": str(source_total.quantize(Decimal("0.01"))), "candidate_path": relative(root, candidate_path)}


def append_lineage(root: Path, source_id: str, method: str, promoted: int) -> None:
    path = root / "records" / "data-lineage.csv"
    fields = ["record_id", "record_type", "source_file_id", "source_location", "extraction_method", "extracted_at", "confidence", "override_id", "notes"]
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open("w", newline="", encoding="utf-8") as stream:
            csv.DictWriter(stream, fieldnames=fields).writeheader()
    with path.open(newline="", encoding="utf-8-sig") as stream:
        if any(row.get("record_id") == source_id for row in csv.DictReader(stream)):
            return
    with path.open("a", newline="", encoding="utf-8") as stream:
        csv.DictWriter(stream, fieldnames=fields).writerow({
            "record_id": source_id,
            "record_type": "document_extraction",
            "source_file_id": source_id,
            "source_location": f"records/extracted/{source_id}.json",
            "extraction_method": method,
            "extracted_at": now(),
            "confidence": "0.85" if promoted else "0.70",
            "override_id": "",
            "notes": f"normalized transaction rows: {promoted}",
        })


def ingest(root: Path, scope: str = "records/inbox", period: str | None = None) -> dict[str, object]:
    scope_path = (root / scope).resolve()
    check_scope(root, scope_path)
    if not scope_path.exists():
        raise ValueError(f"Document scope does not exist: {scope}")
    existing = load_index(root)
    inbox_root = (root / "records" / "inbox").resolve()
    candidate_paths = sorted(path for path in scope_path.rglob("*") if path.is_file() and path.name != ".gitkeep")
    processed = unchanged = archived = promoted = 0
    warnings = []

    for candidate in candidate_paths:
        path = archive_inbox_file(root, candidate, period) if inbox_root in candidate.resolve().parents else candidate
        if path != candidate:
            archived += 1
        key = relative(root, path)
        digest = digest_file(path)
        previous = existing.get(key, {})
        if previous.get("sha256") == digest and previous.get("extraction_status") == "extracted":
            unchanged += 1
            continue
        source_id = previous.get("source_file_id") or f"DOC-{digest[:12].upper()}"
        base = {
            **previous,
            "source_file_id": source_id,
            "relative_path": key,
            "sha256": digest,
            "size_bytes": str(path.stat().st_size),
            "modified_at": datetime.fromtimestamp(path.stat().st_mtime, timezone.utc).replace(microsecond=0).isoformat(),
            "indexed_at": now(),
            "duplicate_of": "",
            "provider": previous.get("provider", ""),
        }
        try:
            text, method = extract_text(path)
            metadata = write_extraction(root, source_id, path, text, method, period)
            normalized = normalize_csv(root, path, source_id)
            promoted += int(normalized["promoted"])
            base.update({
                "document_type": previous.get("document_type") or metadata["document_type"],
                "period": previous.get("period") or metadata["period"],
                "extraction_status": "extracted",
                "extracted_text_path": metadata["text_path"],
                "metadata_path": metadata["metadata_path"],
                "topics": "|".join(metadata["topics"]),
                "reconciliation_status": normalized["status"],
            })
            if normalized.get("reason"):
                warnings.append({"source_file_id": source_id, "issue": normalized["reason"]})
            append_lineage(root, source_id, method, int(normalized["promoted"]))
            processed += 1
        except (OSError, ValueError, zipfile.BadZipFile) as exc:
            base.update({"document_type": previous.get("document_type", "unclassified"), "period": previous.get("period", period or ""), "extraction_status": "needs_review", "extracted_text_path": "", "metadata_path": "", "topics": "", "reconciliation_status": "needs_review"})
            warnings.append({"source_file_id": source_id, "issue": str(exc)})
        existing[key] = base

    write_index(root, existing)
    return {
        "scope": scope,
        "archived": archived,
        "processed": processed,
        "unchanged": unchanged,
        "indexed_total": len(existing),
        "promoted_transactions": promoted,
        "warnings": warnings,
    }
