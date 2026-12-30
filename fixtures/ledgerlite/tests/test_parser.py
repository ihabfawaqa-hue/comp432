import unittest
from decimal import Decimal

from ledgerlite.parser import parse_invoices_json, parse_iso_date, parse_transactions_csv


SAMPLE_CSV = """tx_id,date,invoice_id,amount,currency,category,kind,status
TX-1,2026-01-10,INV-1,100.50,usd,software,payment,settled
TX-2,2026-01-12,INV-2,49.95,eur,hosting,expense,pending
"""

SAMPLE_INVOICES = """[
  {
    "invoice_id": "INV-1",
    "customer": "Acme Corp",
    "issue_date": "2026-01-01",
    "due_date": "2026-01-31",
    "total_amount": "100.50",
    "currency": "usd"
  }
]"""


class TestParser(unittest.TestCase):
    def test_parse_iso_date_valid(self) -> None:
        parsed = parse_iso_date("2026-03-15")
        self.assertEqual(parsed.isoformat(), "2026-03-15")

    def test_parse_iso_date_invalid(self) -> None:
        with self.assertRaises(ValueError):
            parse_iso_date("2026-13-01")
        with self.assertRaises(ValueError):
            parse_iso_date("2026-3-5")

    def test_parse_transactions_csv_valid(self) -> None:
        txs = parse_transactions_csv(SAMPLE_CSV)
        self.assertEqual(len(txs), 2)
        self.assertEqual(txs[0].amount, Decimal("100.50"))
        self.assertEqual(txs[0].currency, "USD")
        self.assertEqual(txs[1].currency, "EUR")

    def test_parse_transactions_csv_missing_column(self) -> None:
        with self.assertRaises(ValueError):
            parse_transactions_csv("tx_id,date\nTX-1,2026-01-01\n")

    def test_parse_invoices_json_valid(self) -> None:
        invoices = parse_invoices_json(SAMPLE_INVOICES)
        self.assertEqual(len(invoices), 1)
        self.assertEqual(invoices[0].currency, "USD")
        self.assertEqual(invoices[0].total_amount, Decimal("100.50"))

    def test_parse_invoices_json_rejects_float(self) -> None:
        bad = """[
          {
            "invoice_id": "INV-1",
            "customer": "Acme",
            "issue_date": "2026-01-01",
            "due_date": "2026-01-31",
            "total_amount": 100.5,
            "currency": "USD"
          }
        ]"""
        with self.assertRaises(ValueError):
            parse_invoices_json(bad)


if __name__ == "__main__":
    unittest.main()
