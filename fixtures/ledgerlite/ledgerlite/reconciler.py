"""Invoice reconciliation and expense summarization logic."""

from __future__ import annotations

from decimal import Decimal

from .models import Invoice, Transaction


def calculate_invoice_balance(
    invoice: Invoice,
    transactions: list[Transaction],
) -> dict[str, object]:
    """Calculate paid balance, remaining amount, and status for one invoice."""
    paid_amount = Decimal("0.00")
    matched_ids: list[str] = []

    for tx in transactions:
        if tx.invoice_id != invoice.invoice_id:
            continue
        if tx.currency != invoice.currency:
            continue
        if tx.kind not in {"payment", "refund"}:
            continue
        paid_amount += abs(tx.amount)
        matched_ids.append(tx.tx_id)

    remaining = invoice.total_amount - paid_amount
    if paid_amount == Decimal("0.00"):
        status = "unpaid"
    elif remaining > Decimal("0.00"):
        status = "partial"
    elif remaining == Decimal("0.00"):
        status = "paid"
    else:
        status = "overpaid"

    return {
        "invoice_id": invoice.invoice_id,
        "customer": invoice.customer,
        "currency": invoice.currency,
        "total_amount": invoice.total_amount,
        "paid_amount": paid_amount,
        "remaining_amount": remaining,
        "status": status,
        "transaction_ids": matched_ids,
    }


def reconcile_invoices(
    invoices: list[Invoice],
    transactions: list[Transaction],
) -> list[dict[str, object]]:
    """Reconcile all invoices against the supplied transactions."""
    return [calculate_invoice_balance(inv, transactions) for inv in invoices]


def summarize_expenses_by_category(
    transactions: list[Transaction],
) -> dict[str, dict[str, Decimal]]:
    """Aggregate settled non-voided transactions by currency and category."""
    totals: dict[str, dict[str, Decimal]] = {}
    for tx in transactions:
        if tx.status == "voided":
            continue
        if tx.status != "settled":
            continue
        currency_bucket = totals.setdefault(tx.currency, {})
        currency_bucket[tx.category] = currency_bucket.get(tx.category, Decimal("0.00")) + tx.amount
    return totals
