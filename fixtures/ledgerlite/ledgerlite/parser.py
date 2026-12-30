"""CSV and JSON parsers with strict ISO date and Decimal validation."""

from __future__ import annotations

import csv
from datetime import date
from decimal import Decimal, InvalidOperation
import io
import json

from .models import Invoice, Transaction

REQUIRED_TX_FIELDS = (
    "tx_id",
    "date",
    "invoice_id",
    "amount",
    "currency",
    "category",
    "kind",
    "status",
)
REQUIRED_INVOICE_FIELDS = (
    "invoice_id",
    "customer",
    "issue_date",
    "due_date",
    "total_amount",
    "currency",
)


def parse_iso_date(value: str, field_name: str = "date") -> date:
    """Parse an ISO YYYY-MM-DD date string strictly."""
    if not isinstance(value, str):
        raise ValueError(f"Invalid {field_name}: expected YYYY-MM-DD string")
    raw = value.strip()
    try:
        parsed = date.fromisoformat(raw)
    except ValueError as exc:
        raise ValueError(f"Invalid {field_name} '{value}': expected YYYY-MM-DD") from exc
    if parsed.isoformat() != raw:
        raise ValueError(f"Invalid {field_name} '{value}': expected YYYY-MM-DD")
    return parsed


def _parse_decimal(value: object, field_name: str) -> Decimal:
    if isinstance(value, bool) or isinstance(value, float):
        raise ValueError(f"Invalid {field_name}: float/bool not allowed, pass string or integer")
    try:
        amount = Decimal(str(value).strip())
    except (InvalidOperation, ValueError) as exc:
        raise ValueError(f"Invalid decimal for {field_name}: {value!r}") from exc
    if not amount.is_finite():
        raise ValueError(f"Non-finite decimal for {field_name}: {value!r}")
    return amount


def parse_transactions_csv(text: str) -> list[Transaction]:
    """Parse transactions from CSV text."""
    reader = csv.DictReader(io.StringIO(text.strip()))
    if reader.fieldnames is None:
        raise ValueError("Transaction CSV is missing a header row")
    missing = [col for col in REQUIRED_TX_FIELDS if col not in reader.fieldnames]
    if missing:
        raise ValueError(f"Transaction CSV missing required columns: {', '.join(missing)}")

    transactions: list[Transaction] = []
    for row_num, row in enumerate(reader, start=2):
        try:
            tx_date = parse_iso_date(row["date"], field_name="date").isoformat()
            amount = _parse_decimal(row["amount"], field_name="amount")
            transactions.append(
                Transaction(
                    tx_id=row["tx_id"].strip(),
                    date=tx_date,
                    invoice_id=row["invoice_id"].strip(),
                    amount=amount,
                    currency=row["currency"].strip().upper(),
                    category=row["category"].strip(),
                    kind=row["kind"].strip().lower(),
                    status=row["status"].strip().lower(),
                )
            )
        except (ValueError, TypeError, KeyError) as exc:
            raise ValueError(f"Error on CSV row {row_num}: {exc}") from exc
    return transactions


def parse_invoices_json(text: str) -> list[Invoice]:
    """Parse a JSON list of invoices."""
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Invalid invoices JSON: {exc}") from exc
    if not isinstance(payload, list):
        raise ValueError("Invoices JSON must be a list of invoice objects")

    invoices: list[Invoice] = []
    for idx, item in enumerate(payload):
        if not isinstance(item, dict):
            raise ValueError(f"Invoice at index {idx} must be a JSON object")
        missing = [field for field in REQUIRED_INVOICE_FIELDS if field not in item]
        if missing:
            raise ValueError(f"Invoice at index {idx} missing fields: {', '.join(missing)}")
        issue_date = parse_iso_date(item["issue_date"], field_name="issue_date").isoformat()
        due_date = parse_iso_date(item["due_date"], field_name="due_date").isoformat()
        total_amount = _parse_decimal(item["total_amount"], field_name="total_amount")
        invoices.append(
            Invoice(
                invoice_id=str(item["invoice_id"]).strip(),
                customer=str(item["customer"]).strip(),
                issue_date=issue_date,
                due_date=due_date,
                total_amount=total_amount,
                currency=str(item["currency"]).strip().upper(),
            )
        )
    return invoices
