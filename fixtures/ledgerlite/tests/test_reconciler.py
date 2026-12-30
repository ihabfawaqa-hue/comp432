import unittest
from decimal import Decimal

from ledgerlite.models import Invoice, Transaction
from ledgerlite.reconciler import (
    calculate_invoice_balance,
    reconcile_invoices,
    summarize_expenses_by_category,
)


class TestReconciler(unittest.TestCase):
    def setUp(self) -> None:
        self.inv = Invoice(
            invoice_id="INV-100",
            customer="Northwind",
            issue_date="2026-01-01",
            due_date="2026-01-31",
            total_amount=Decimal("200.00"),
            currency="USD",
        )

    def test_full_settlement_single_payment(self) -> None:
        txs = [
            Transaction("T1", "2026-01-10", "INV-100", Decimal("200.00"), "USD", "sales", "payment", "settled")
        ]
        result = calculate_invoice_balance(self.inv, txs)
        self.assertEqual(result["paid_amount"], Decimal("200.00"))
        self.assertEqual(result["remaining_amount"], Decimal("0.00"))
        self.assertEqual(result["status"], "paid")

    def test_partial_payment(self) -> None:
        txs = [
            Transaction("T1", "2026-01-10", "INV-100", Decimal("75.00"), "USD", "sales", "payment", "settled")
        ]
        result = calculate_invoice_balance(self.inv, txs)
        self.assertEqual(result["paid_amount"], Decimal("75.00"))
        self.assertEqual(result["remaining_amount"], Decimal("125.00"))
        self.assertEqual(result["status"], "partial")

    def test_unpaid_ignores_other_currency_and_invoice(self) -> None:
        txs = [
            Transaction("T1", "2026-01-10", "INV-999", Decimal("200.00"), "USD", "sales", "payment", "settled"),
            Transaction("T2", "2026-01-11", "INV-100", Decimal("200.00"), "EUR", "sales", "payment", "settled"),
        ]
        result = calculate_invoice_balance(self.inv, txs)
        self.assertEqual(result["paid_amount"], Decimal("0.00"))
        self.assertEqual(result["remaining_amount"], Decimal("200.00"))
        self.assertEqual(result["status"], "unpaid")

    def test_overpayment(self) -> None:
        txs = [
            Transaction("T1", "2026-01-10", "INV-100", Decimal("250.00"), "USD", "sales", "payment", "settled")
        ]
        result = calculate_invoice_balance(self.inv, txs)
        self.assertEqual(result["remaining_amount"], Decimal("-50.00"))
        self.assertEqual(result["status"], "overpaid")

    def test_reconcile_invoices_batch(self) -> None:
        inv2 = Invoice("INV-101", "Contoso", "2026-01-02", "2026-02-01", Decimal("50.00"), "EUR")
        txs = [
            Transaction("T1", "2026-01-10", "INV-100", Decimal("200.00"), "USD", "sales", "payment", "settled")
        ]
        rows = reconcile_invoices([self.inv, inv2], txs)
        self.assertEqual(len(rows), 2)
        self.assertEqual(rows[0]["status"], "paid")
        self.assertEqual(rows[1]["status"], "unpaid")

    def test_summarize_expenses_by_category(self) -> None:
        txs = [
            Transaction("T1", "2026-01-10", "INV-100", Decimal("120.00"), "USD", "cloud", "expense", "settled"),
            Transaction("T2", "2026-01-11", "INV-100", Decimal("30.00"), "USD", "cloud", "expense", "settled"),
            Transaction("T3", "2026-01-12", "INV-100", Decimal("99.00"), "USD", "cloud", "expense", "voided"),
            Transaction("T4", "2026-01-12", "INV-100", Decimal("50.00"), "USD", "office", "expense", "pending"),
            Transaction("T5", "2026-01-12", "INV-101", Decimal("40.00"), "EUR", "travel", "expense", "settled"),
        ]
        summary = summarize_expenses_by_category(txs)
        self.assertEqual(summary, {"USD": {"cloud": Decimal("150.00")}, "EUR": {"travel": Decimal("40.00")}})


if __name__ == "__main__":
    unittest.main()
