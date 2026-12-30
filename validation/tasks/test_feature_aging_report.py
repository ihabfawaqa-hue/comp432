"""Held-out automated validation suite for feature_implementation task."""

import contextlib
from decimal import Decimal
import io
import json
from pathlib import Path
import tempfile
import unittest

from ledgerlite.cli import main as cli_main
from ledgerlite.models import Invoice, Transaction


class TestHeldOutFeatureAgingReport(unittest.TestCase):
    def _import_fn(self):
        from ledgerlite.reconciler import generate_aging_report

        return generate_aging_report

    def test_bucket_boundaries_and_exclusions(self) -> None:
        generate_aging_report = self._import_fn()
        as_of = "2026-04-01"
        invoices = [
            Invoice("INV-CUR", "C0", "2026-03-01", "2026-04-01", Decimal("10.00"), "USD"),   # 0
            Invoice("INV-001", "C1", "2026-03-01", "2026-03-31", Decimal("20.00"), "USD"),   # 1
            Invoice("INV-030", "C2", "2026-02-01", "2026-03-02", Decimal("30.00"), "USD"),   # 30
            Invoice("INV-031", "C3", "2026-02-01", "2026-03-01", Decimal("40.00"), "USD"),   # 31
            Invoice("INV-060", "C4", "2026-01-01", "2026-01-31", Decimal("50.00"), "USD"),   # 60
            Invoice("INV-061", "C5", "2026-01-01", "2026-01-30", Decimal("60.00"), "USD"),   # 61
            Invoice("INV-090", "C6", "2025-12-01", "2026-01-01", Decimal("70.00"), "USD"),   # 90
            Invoice("INV-091", "C7", "2025-12-01", "2025-12-31", Decimal("80.00"), "USD"),   # 91
            Invoice("INV-PAID", "C8", "2025-12-01", "2025-12-31", Decimal("90.00"), "USD"),  # paid
            Invoice("INV-EUR", "C9", "2026-03-01", "2026-03-20", Decimal("100.00"), "EUR"),  # 12
        ]
        txs = [
            Transaction("T1", "2026-01-10", "INV-PAID", Decimal("90.00"), "USD", "s", "payment", "settled"),
            Transaction("T2", "2026-03-25", "INV-030", Decimal("10.00"), "USD", "s", "payment", "settled"),
            Transaction("T3", "2026-03-26", "INV-030", Decimal("-5.00"), "USD", "s", "refund", "settled"),
            Transaction("T4", "2026-03-27", "INV-030", Decimal("25.00"), "USD", "s", "payment", "voided"),
            Transaction("T5", "2026-03-21", "INV-EUR", Decimal("40.00"), "EUR", "s", "payment", "settled"),
        ]
        report = generate_aging_report(invoices, txs, as_of)
        self.assertEqual(report["as_of_date"], as_of)
        self.assertEqual([e["invoice_id"] for e in report["buckets"]["current"]], ["INV-CUR"])
        self.assertEqual([e["invoice_id"] for e in report["buckets"]["1_30"]], ["INV-001", "INV-030", "INV-EUR"])
        self.assertEqual([e["invoice_id"] for e in report["buckets"]["31_60"]], ["INV-031", "INV-060"])
        self.assertEqual([e["invoice_id"] for e in report["buckets"]["61_90"]], ["INV-061", "INV-090"])
        self.assertEqual([e["invoice_id"] for e in report["buckets"]["90_plus"]], ["INV-091"])

        inv030 = [e for e in report["buckets"]["1_30"] if e["invoice_id"] == "INV-030"][0]
        self.assertEqual(inv030["remaining_balance"], "25.00")
        self.assertEqual(inv030["days_overdue"], 30)

        self.assertEqual(
            report["totals_by_currency"]["USD"],
            {
                "current": "10.00",
                "1_30": "45.00",
                "31_60": "90.00",
                "61_90": "130.00",
                "90_plus": "80.00",
                "total": "355.00",
            },
        )
        self.assertEqual(
            report["totals_by_currency"]["EUR"],
            {
                "current": "0.00",
                "1_30": "60.00",
                "31_60": "0.00",
                "61_90": "0.00",
                "90_plus": "0.00",
                "total": "60.00",
            },
        )

    def test_invalid_as_of_raises(self) -> None:
        generate_aging_report = self._import_fn()
        with self.assertRaises(ValueError):
            generate_aging_report([], [], "not-a-date")

    def test_cli_aging_json_text_and_invalid_date(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            inv_path = Path(tmp) / "invoices.json"
            tx_path = Path(tmp) / "tx.csv"
            inv_path.write_text(
                json.dumps([
                    {
                        "invoice_id": "INV-1",
                        "customer": "Acme",
                        "issue_date": "2026-01-01",
                        "due_date": "2026-01-15",
                        "total_amount": "150.00",
                        "currency": "USD",
                    }
                ]),
                encoding="utf-8",
            )
            tx_path.write_text(
                "tx_id,date,invoice_id,amount,currency,category,kind,status\n"
                "T1,2026-01-10,INV-1,50.00,USD,sales,payment,settled\n",
                encoding="utf-8",
            )
            out_json = io.StringIO()
            with contextlib.redirect_stdout(out_json):
                rc = cli_main([
                    "aging",
                    "--invoices", str(inv_path),
                    "--transactions", str(tx_path),
                    "--as-of", "2026-01-30",
                ])
            self.assertEqual(rc, 0)
            payload = json.loads(out_json.getvalue())
            self.assertEqual(payload["buckets"]["1_30"][0]["remaining_balance"], "100.00")

            out_text = io.StringIO()
            with contextlib.redirect_stdout(out_text):
                rc_text = cli_main([
                    "aging",
                    "--invoices", str(inv_path),
                    "--transactions", str(tx_path),
                    "--as-of", "2026-01-30",
                    "--format", "text",
                ])
            self.assertEqual(rc_text, 0)
            self.assertIn("INV-1", out_text.getvalue())

            err_buf = io.StringIO()
            with contextlib.redirect_stderr(err_buf):
                rc_bad = cli_main([
                    "aging",
                    "--invoices", str(inv_path),
                    "--transactions", str(tx_path),
                    "--as-of", "2026-99-99",
                ])
            self.assertNotEqual(rc_bad, 0)
            self.assertTrue(err_buf.getvalue().strip())


if __name__ == "__main__":
    unittest.main()
