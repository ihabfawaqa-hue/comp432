"""Core data models for ledgerlite."""

from __future__ import annotations

from dataclasses import dataclass
from decimal import Decimal

VALID_KINDS = frozenset({"payment", "refund", "expense"})
VALID_STATUSES = frozenset({"settled", "pending", "voided"})


@dataclass(frozen=True)
class Transaction:
    """Represents a single financial transaction entry."""

    tx_id: str
    date: str
    invoice_id: str
    amount: Decimal
    currency: str
    category: str
    kind: str
    status: str

    def __post_init__(self) -> None:
        if not self.tx_id or not self.tx_id.strip():
            raise ValueError("tx_id must be non-empty")
        if self.kind not in VALID_KINDS:
            raise ValueError(f"Unsupported transaction kind: {self.kind}")
        if self.status not in VALID_STATUSES:
            raise ValueError(f"Unsupported transaction status: {self.status}")
        if not isinstance(self.amount, Decimal):
            raise TypeError("amount must be a Decimal")
        object.__setattr__(self, "currency", self.currency.strip().upper())
        if len(self.currency) != 3 or not self.currency.isalpha():
            raise ValueError(f"Invalid currency code: {self.currency}")


@dataclass(frozen=True)
class Invoice:
    """Represents a customer invoice expected to be settled by payments."""

    invoice_id: str
    customer: str
    issue_date: str
    due_date: str
    total_amount: Decimal
    currency: str

    def __post_init__(self) -> None:
        if not self.invoice_id or not self.invoice_id.strip():
            raise ValueError("invoice_id must be non-empty")
        if not self.customer or not self.customer.strip():
            raise ValueError("customer must be non-empty")
        if not isinstance(self.total_amount, Decimal):
            raise TypeError("total_amount must be a Decimal")
        if self.total_amount < Decimal("0.00"):
            raise ValueError("total_amount must be non-negative")
        object.__setattr__(self, "currency", self.currency.strip().upper())
        if len(self.currency) != 3 or not self.currency.isalpha():
            raise ValueError(f"Invalid currency code: {self.currency}")
