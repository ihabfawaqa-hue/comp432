"""Held-out automated validation suite for bug_fixing task."""

from decimal import Decimal
import unittest

from ledgerlite.models import Invoice, Transaction
from ledgerlite.reconciler import calculate_invoice_balance


class TestHeldOutBugfixPartialRefund(unittest.TestCase):
    def setUp(self) -> None:
        self.invoice = Invoice(
            invoice_id="INV-500",
            customer="Helios Labs",
            issue_date="2026-02-01",
            due_date="2026-03-01",
            total_amount=Decimal("300.00"),
            currency="USD",
        )

    def test_voided_payment_and_refund_are_ignored(self) -> None:
        txs = [
            Transaction("T1", "2026-02-05", "INV-500", Decimal("100.00"), "USD", "sales", "payment", "settled"),
            Transaction("T2", "2026-02-06", "INV-500", Decimal("200.00"), "USD", "sales", "payment", "voided"),
            Transaction("T3", "2026-02-07", "INV-500", Decimal("-50.00"), "USD", "sales", "refund", "voided"),
        ]
        res = calculate_invoice_balance(self.invoice, txs)
        self.assertEqual(res["paid_amount"], Decimal("100.00"))
        self.assertEqual(res["remaining_amount"], Decimal("200.00"))
        self.assertEqual(res["status"], "partial")
        self.assertEqual(res["transaction_ids"], ["T1"])

    def test_partial_negative_refund_reopens_paid_invoice(self) -> None:
        txs = [
            Transaction("T1", "2026-02-05", "INV-500", Decimal("300.00"), "USD", "sales", "payment", "settled"),
            Transaction("T2", "2026-02-10", "INV-500", Decimal("-75.50"), "USD", "sales", "refund", "settled"),
        ]
        res = calculate_invoice_balance(self.invoice, txs)
        self.assertEqual(res["paid_amount"], Decimal("224.50"))
        self.assertEqual(res["remaining_amount"], Decimal("75.50"))
        self.assertEqual(res["status"], "partial")
        self.assertEqual(res["transaction_ids"], ["T1", "T2"])

    def test_positive_refund_amount_also_subtracts(self) -> None:
        txs = [
            Transaction("T1", "2026-02-05", "INV-500", Decimal("300.00"), "USD", "sales", "payment", "settled"),
            Transaction("T2", "2026-02-10", "INV-500", Decimal("120.00"), "USD", "sales", "refund", "settled"),
        ]
        res = calculate_invoice_balance(self.invoice, txs)
        self.assertEqual(res["paid_amount"], Decimal("180.00"))
        self.assertEqual(res["remaining_amount"], Decimal("120.00"))
        self.assertEqual(res["status"], "partial")

    def test_full_refund_marks_unpaid(self) -> None:
        txs = [
            Transaction("T1", "2026-02-05", "INV-500", Decimal("300.00"), "USD", "sales", "payment", "settled"),
            Transaction("T2", "2026-02-08", "INV-500", Decimal("-300.00"), "USD", "sales", "refund", "settled"),
        ]
        res = calculate_invoice_balance(self.invoice, txs)
        self.assertEqual(res["paid_amount"], Decimal("0.00"))
        self.assertEqual(res["remaining_amount"], Decimal("300.00"))
        self.assertEqual(res["status"], "unpaid")

    def test_over_refund_marks_unpaid_and_keeps_negative_net(self) -> None:
        txs = [
            Transaction("T1", "2026-02-05", "INV-500", Decimal("100.00"), "USD", "sales", "payment", "settled"),
            Transaction("T2", "2026-02-08", "INV-500", Decimal("-150.00"), "USD", "sales", "refund", "settled"),
        ]
        res = calculate_invoice_balance(self.invoice, txs)
        self.assertEqual(res["paid_amount"], Decimal("-50.00"))
        self.assertEqual(res["remaining_amount"], Decimal("350.00"))
        self.assertEqual(res["status"], "unpaid")

    def test_return_keys_and_expense_ignored(self) -> None:
        txs = [
            Transaction("T1", "2026-02-05", "INV-500", Decimal("300.00"), "USD", "sales", "payment", "settled"),
            Transaction("T2", "2026-02-06", "INV-500", Decimal("50.00"), "USD", "fees", "expense", "settled"),
        ]
        res = calculate_invoice_balance(self.invoice, txs)
        self.assertEqual(
            set(res.keys()),
            {
                "invoice_id",
                "customer",
                "currency",
                "total_amount",
                "paid_amount",
                "remaining_amount",
                "status",
                "transaction_ids",
            },
        )
        self.assertEqual(res["status"], "paid")
        self.assertEqual(res["paid_amount"], Decimal("300.00"))
        self.assertEqual(res["transaction_ids"], ["T1"])

    def test_mixed_payment_refund_sequence_to_overpaid(self) -> None:
        txs = [
            Transaction("T1", "2026-02-05", "INV-500", Decimal("250.00"), "USD", "sales", "payment", "settled"),
            Transaction("T2", "2026-02-06", "INV-500", Decimal("50.00"), "USD", "sales", "refund", "settled"),
            Transaction("T3", "2026-02-07", "INV-500", Decimal("150.00"), "USD", "sales", "payment", "settled"),
            Transaction("T4", "2026-02-08", "INV-500", Decimal("500.00"), "USD", "sales", "payment", "voided"),
        ]
        res = calculate_invoice_balance(self.invoice, txs)
        self.assertEqual(res["paid_amount"], Decimal("350.00"))
        self.assertEqual(res["remaining_amount"], Decimal("-50.00"))
        self.assertEqual(res["status"], "overpaid")
        self.assertEqual(res["transaction_ids"], ["T1", "T2", "T3"])


if __name__ == "__main__":
    unittest.main()
