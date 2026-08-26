"""Create the private workspace skeleton without overwriting personal data."""

from __future__ import annotations

import csv
from pathlib import Path
from typing import Iterable

import person_state


LEDGER_HEADERS: dict[str, list[str]] = {
    "accounts.csv": ["account_id", "institution", "account_type", "owner", "currency", "tax_wrapper", "liquidity_days", "notice_days", "withdrawal_penalty", "capital_guaranteed", "codi_eligible", "registered_bank", "interest_rate", "monthly_fee", "opened_date", "status", "source_file_id", "confidence"],
    "assets.csv": ["asset_id", "type", "owner", "ownership_share", "value", "valuation_date", "valuation_method", "currency", "fx_rate_to_zar", "value_zar", "liquidity_class", "access_days", "restricted", "include_in_net_worth", "parent_account_id", "income_generated", "cost_basis", "source_file_id", "confidence"],
    "balance-snapshots.csv": ["snapshot_id", "entity_type", "entity_id", "as_of", "balance", "currency", "fx_rate_to_zar", "value_zar", "valuation_method", "include_in_net_worth", "source_file_id", "confidence"],
    "budget-lines.csv": ["budget_line_id", "version", "effective_from", "effective_to", "category", "subcategory", "monthly_amount", "essentiality", "protected_spending", "owner", "approved_at", "source_file_id"],
    "employment-benefits.csv": ["benefit_id", "type", "provider", "employee_contribution", "employer_contribution", "cover_or_balance", "vesting", "beneficiary_status", "tax_treatment_as_of", "source_file_id", "confidence"],
    "goals.csv": ["goal_id", "title", "purpose", "priority", "target_amount_today", "target_date", "current_funding", "minimum_success", "flexible_date", "flexible_amount", "planning_mode", "source_file_id", "approved_at", "confidence"],
    "holdings.csv": ["holding_id", "account_id", "instrument_name", "ticker_or_isin", "domicile", "asset_class", "region", "sector", "currency", "quantity", "unit_price", "market_value", "cost_basis", "ter", "tic", "eac", "external_annual_fee", "benchmark", "mdd_date", "lookthrough_date", "tax_wrapper", "statement_date", "source_file_id", "confidence"],
    "insurance-policies.csv": ["policy_id", "type", "provider", "insured_person", "premium", "cover", "escalation", "waiting_period", "expiry", "beneficiaries_confirmed", "major_exclusions", "last_reviewed", "source_file_id", "confidence"],
    "liabilities.csv": ["liability_id", "type", "lender", "agreement_type", "balance", "rate", "rate_type", "reference_rate", "margin", "compounding_basis", "instalment", "fees", "credit_life_premium", "arrears_status", "legal_status", "credit_limit", "available_redraw", "remaining_term_months", "early_settlement_terms", "next_rate_review", "due_day", "maturity_date", "secured_asset_id", "balloon_amount", "settlement_quote_date", "source_file_id", "confidence"],
    "net-worth-snapshots.csv": ["snapshot_id", "as_of", "assets_zar", "liabilities_zar", "net_worth_zar", "liquid_net_worth_zar", "investable_assets_zar", "contributions", "withdrawals", "debt_principal", "new_borrowing", "market_movement", "revaluation", "fx_movement", "fees_tax", "manual_corrections", "unexplained_residual", "calculation_id", "source_snapshot_hash"],
    "properties.csv": ["property_id", "asset_id", "use", "owner", "ownership_share", "value", "valuation_date", "bond_id", "rental_income", "rates", "levies", "special_levies", "insurance", "maintenance", "utilities", "vacancy_assumption", "source_file_id", "confidence"],
    "tax-events.csv": ["event_id", "date", "tax_year", "type", "gross_amount", "tax_withheld", "deductible_amount", "source_file_id", "notes", "confidence"],
    "transactions.csv": ["transaction_id", "account_id", "posted_date", "amount", "currency", "description_original", "merchant_clean", "category", "subcategory", "essentiality", "recurring", "goal_id", "source_file_id", "confidence", "user_override"],
    "wrapper-contributions.csv": ["contribution_id", "owner", "wrapper_type", "provider", "account_id", "contribution_date", "tax_year", "event_type", "gross_amount", "eligible_contribution", "correction_reference", "source_file_id", "confidence"],
}

INDEX_HEADERS: dict[str, list[str]] = {
    "records/document-index.csv": ["source_file_id", "relative_path", "sha256", "size_bytes", "modified_at", "indexed_at", "document_type", "period", "duplicate_of", "extraction_status", "extracted_text_path", "metadata_path", "topics", "provider", "reconciliation_status"],
    "records/data-lineage.csv": ["record_id", "record_type", "source_file_id", "source_location", "extraction_method", "extracted_at", "confidence", "override_id", "notes"],
    "records/overrides.csv": ["override_id", "record_type", "record_id", "field", "original_value", "approved_value", "reason", "supporting_source_file_id", "approved_by", "approved_at", "status"],
}

PRIVATE_DIRECTORIES = (
    "records/inbox",
    "records/originals",
    "records/extracted",
    "records/audit",
    "records/ledger",
    "records/snapshots",
    "records/snapshots/reconciliations",
    "reports/history",
    "reports/qa-previews",
    "tools/.cache",
)


def _write_header_if_missing(path: Path, fields: Iterable[str]) -> bool:
    if path.exists():
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="", encoding="utf-8") as stream:
        csv.writer(stream).writerow(fields)
    return True


def initialize_workspace(root: Path) -> dict:
    """Create all required private files once and preserve anything already present."""
    root = root.resolve()
    created_directories = []
    for relative in PRIVATE_DIRECTORIES:
        path = root / relative
        if not path.exists():
            path.mkdir(parents=True, exist_ok=True)
            created_directories.append(relative)

    created_files = []
    for name, fields in LEDGER_HEADERS.items():
        relative = f"records/ledger/{name}"
        if _write_header_if_missing(root / relative, fields):
            created_files.append(relative)
    for relative, fields in INDEX_HEADERS.items():
        if _write_header_if_missing(root / relative, fields):
            created_files.append(relative)

    state = person_state.initialize_state(root)
    created_files.extend(state["created"])
    return {
        "initialized": True,
        "created_directories": created_directories,
        "created_files": created_files,
        "existing_files_preserved": len(LEDGER_HEADERS) + len(INDEX_HEADERS) + len(person_state.STATE_FILES) - len(created_files),
        "next_step": "Start natural profile onboarding; save authoritative changes only after explicit approval.",
    }
