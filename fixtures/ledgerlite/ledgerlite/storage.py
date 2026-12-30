"""Atomic JSON ledger persistence."""

from __future__ import annotations

from decimal import Decimal
import json
import os
from pathlib import Path
import tempfile

from .models import Invoice, Transaction
from .parser import parse_invoices_json, parse_iso_date


class LedgerStore:
    """Stores invoices and transactions in a single JSON file atomically."""

    def __init__(self, path: str | Path) -> None:
        self.path = Path(path)

    def save(self, invoices: list[Invoice], transactions: list[Transaction]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        payload = {
            "invoices": [
                {
                    "invoice_id": inv.invoice_id,
                    "customer": inv.customer,
                    "issue_date": inv.issue_date,
                    "due_date": inv.due_date,
                    "total_amount": str(inv.total_amount),
                    "currency": inv.currency,
                }
                for inv in invoices
            ],
            "transactions": [
                {
                    "tx_id": tx.tx_id,
                    "date": tx.date,
                    "invoice_id": tx.invoice_id,
                    "amount": str(tx.amount),
                    "currency": tx.currency,
                    "category": tx.category,
                    "kind": tx.kind,
                    "status": tx.status,
                }
                for tx in transactions
            ],
        }
        fd, tmp_name = tempfile.mkstemp(
            prefix=".ledgerlite-",
            suffix=".tmp",
            dir=str(self.path.parent),
        )
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as handle:
                json.dump(payload, handle, indent=2, sort_keys=True)
                handle.write("\n")
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_name, self.path)
        except Exception:
            if os.path.exists(tmp_name):
                os.unlink(tmp_name)
            raise

    def load(self) -> tuple[list[Invoice], list[Transaction]]:
        data = json.loads(self.path.read_text(encoding="utf-8"))
        invoices = parse_invoices_json(json.dumps(data.get("invoices", [])))
        transactions: list[Transaction] = []
        for item in data.get("transactions", []):
            tx_date = parse_iso_date(item["date"], field_name="date").isoformat()
            transactions.append(
                Transaction(
                    tx_id=item["tx_id"],
                    date=tx_date,
                    invoice_id=item["invoice_id"],
                    amount=Decimal(str(item["amount"])),
                    currency=item["currency"],
                    category=item["category"],
                    kind=item["kind"],
                    status=item["status"],
                )
            )
        return invoices, transactions
